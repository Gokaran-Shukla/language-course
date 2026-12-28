"""Bloch: a small language for physics on top of Ember. It adds units that the compiler checks, complex numbers and matrices with ordinary operators,
A[i, j], imaginary numbers such as 2.0i, and plots. Everything new is translated into trees that Ember already knows. MIT License."""
from __future__ import annotations

import re
from pathlib import Path

from .. import checker as C
from .. import lexer, modules
from ..lexer import EmberError
from ..parser import Node, Parser

HERE = Path(__file__).resolve().parent
# Inside, a quantity is an ordinary number in the units nm, eV, fs, e and K: then the numbers of solid-state physics are neither huge nor tiny.
# A unit is (factor, exponents of length, energy, time, charge, temperature).
BASE = ("nm", "eV", "fs", "e", "K"); ONE = (0, 0, 0, 0, 0)
def _d(l=0, e=0, t=0, q=0, k=0): return (l, e, t, q, k)
_J = 1 / 1.602176634e-19
UNITS = {
    "nm": (1.0, _d(1)), "angstrom": (0.1, _d(1)), "Å": (0.1, _d(1)), "um": (1e3, _d(1)), "mm": (1e6, _d(1)), "cm": (1e7, _d(1)), "m": (1e9, _d(1)), "pm": (1e-3, _d(1)), "bohr": (0.0529177210544, _d(1)),
    "eV": (1.0, _d(0, 1)), "meV": (1e-3, _d(0, 1)), "ueV": (1e-6, _d(0, 1)), "keV": (1e3, _d(0, 1)), "J": (_J, _d(0, 1)), "Ry": (13.605693122990, _d(0, 1)), "Ha": (27.211386245981, _d(0, 1)),
    "fs": (1.0, _d(0, 0, 1)), "ps": (1e3, _d(0, 0, 1)), "ns": (1e6, _d(0, 0, 1)), "s": (1e15, _d(0, 0, 1)), "THz": (1e-3, _d(0, 0, -1)), "GHz": (1e-6, _d(0, 0, -1)), "Hz": (1e-15, _d(0, 0, -1)),
    "e": (1.0, _d(0, 0, 0, 1)), "C": (_J, _d(0, 0, 0, 1)), "K": (1.0, _d(0, 0, 0, 0, 1)), "mK": (1e-3, _d(0, 0, 0, 0, 1)),
    "V": (1.0, _d(0, 1, 0, -1)), "mV": (1e-3, _d(0, 1, 0, -1)), "A": (_J * 1e-15, _d(0, 0, -1, 1)), "mA": (_J * 1e-18, _d(0, 0, -1, 1)), "uA": (_J * 1e-21, _d(0, 0, -1, 1)),
    "ohm": (1e15 / _J, _d(0, 1, 1, -2)), "S": (_J * 1e-15, _d(0, 0, -1, 2)), "T": (1e-3, _d(-2, 1, 1, -1)), "kg": (_J * 1e12, _d(-2, 1, 2)), "g": (_J * 1e9, _d(-2, 1, 2)), "N": (_J * 1e-9, _d(-1, 1)), "Pa": (_J * 1e-27, _d(-3, 1)),
}
# the names of types, and the unit in which print shows them
NAMED = {"Length": "nm", "Energy": "eV", "Time": "fs", "Charge": "e", "Temperature": "K", "Frequency": "THz", "Voltage": "V", "Current": "A", "Resistance": "ohm", "Conductance": "S", "Field": "T", "Mass": "kg", "Force": "N", "Pressure": "Pa",
         "Speed": "m/s", "Action": "eV*fs", "Entropy": "eV/K", "Area": "nm^2", "Volume": "nm^3", "Wavenumber": "1/nm", "Acceleration": "m/s^2", "CurrentDensity": "A/m^2"}


def unit(text: str):
    """m/s^2 -> (factor, exponents)"""
    f, dims, sign, i = 1.0, [0] * 5, 1, 0
    for part in re.findall(r"[*/]|[^*/]+", text):
        if part in "*/": sign = 1 if part == "*" else -1; continue
        n, _, p = part.partition("^"); p = sign * int(p or 1)
        if n == "1": continue
        if n not in UNITS: raise KeyError(n)
        f *= UNITS[n][0] ** p; dims = [a + p * b for a, b in zip(dims, UNITS[n][1])]
    return f, tuple(dims)


def kind(d): return C.FLOAT if d == ONE else "#" + ",".join(map(str, d))           # the type of a quantity, as the checker sees it
def dims(t):
    t = C.prune(t); return ONE if t == C.FLOAT else tuple(map(int, t[1:].split(","))) if isinstance(t, str) and t[0] == "#" else None


NAMES = {unit(u)[1]: n for n, u in reversed(NAMED.items())}
def called(t):
    d = dims(t); return NAMES.get(d) or "[" + symbol(d)[1] + "]"


def symbol(d):
    """The unit in which a quantity is shown: (factor, text)"""
    if d in NAMES: u = NAMED[NAMES[d]]; return unit(u)[0], u
    up = "*".join(b + (f"^{p}" if p > 1 else "") for b, p in zip(BASE, d) if p > 0); down = "".join(f"/{b}" + (f"^{-p}" if p < -1 else "") for b, p in zip(BASE, d) if p < 0); return 1.0, (up or "1") + down


C.QUANTITY = called


def own(text): return re.sub(r"\bf3\b", "_", text) if "fn f3" in text else text                 # a program may have a function f3 of its own
LARGE = re.compile(r"\b(hoppings|sparse|lowest|closest|density|wannier|wannier_text|Sparse|Wannier|crystal|material|material_from|material_text|modern|modern_text|f3|hall_f3)\b")          # only programs with these names pay for compiling large.bloch
HALL = re.compile(r"\b(material|material_from|material_text|modern|modern_text|f3|hall_f3)\b"); MODERN = re.compile(r"\b(modern|modern_text|f3|hall_f3)\b")


class BlochParser(Parser):
    def __init__(self, src, keywords=None, line=1, col=1):
        lexer.IMAGINARY = True
        try: super().__init__(src, keywords, line, col)
        finally: lexer.IMAGINARY = False

    def unit(self):
        """A unit such as eV or m/s^2, written without spaces."""
        t = self.expect("NAME", "a unit such as eV or m/s"); text, end = t.text, t.col + len(t.text)
        while self.at("*", "/", "^") and self.t.line == t.line and self.t.col == end and self.toks[self.p + 1].kind in ("NAME", "INT"): a, b = self.next(), self.next(); text += a.text + b.text; end = b.col + len(b.text)
        try: f, d = unit(text)
        except ValueError: self.fail("after ^ a whole number must follow", "for example nm^2", t)
        except KeyError as e: self.fail(f"unknown unit '{e.args[0]}'", "known: " + ", ".join(UNITS), t)
        return f, d, text

    def atom(self):
        t = self.t
        if t.kind == "IMAG": self.next(); return Node("Call", t, f=Node("Name", t, name="Complex"), args=[Node("Float", t, value=0.0), Node("Float", t, value=float(t.val))])
        n = super().atom()
        if n.kind in ("Int", "Float") and t.kind in ("INT", "FLOAT") and self.at("NAME") and self.t.line == t.line and self.t.text != "as": f, d, _ = self.unit(); return Node("Float", t, value=float(n.value) * f, unit=kind(d))
        return n

    def expr(self, least=0):
        a = super().expr(least)
        while least == 0 and self.at("NAME") and self.t.text == "as": t = self.next(); f, d, text = self.unit(); a = Node("As", t, a=a, scale=f, dims=d, text=text)          # E as meV: the plain number of meV
        return a

    def index(self, t, a):
        """A[i, j] is entry(A, i, j)."""
        i = self.expr()
        if not self.take(","): self.expect("]"); return Node("Index", t, a=a, i=i)
        j = self.expr(); self.expect("]"); return Node("Call", t, f=Node("Name", t, name="entry"), args=[a, i, j], matrix=True)

    def assigned(self, e, op, v):
        """A[i, j] = z is set_entry(A, i, j, z)."""
        if not getattr(e, "matrix", False): return None
        if op.kind != "=": v = Node("Bin", op, op=op.kind[:-1], a=Node("Call", op, f=Node("Name", op, name="entry"), args=list(e.args)), b=v)
        return Node("Expr", op, value=Node("Call", op, f=Node("Name", op, name="set_entry"), args=[*e.args, v]))


class BlochChecker(C.Checker):
    def type(self, n, g=()):
        if n.name in NAMED and not n.args and n.name not in self.structs and n.name not in g: return kind(unit(NAMED[n.name])[1])
        return super().type(n, g)

    def x_Float(self, n, e, w): return getattr(n, "unit", C.FLOAT)

    def x_As(self, n, e, w):
        t = self.expr(n.a); d = dims(t)
        if d is None: self.fail(f"only a quantity can be written in {n.text}, found {C.show(t)}", n)
        if d != n.dims: self.fail(f"{'a plain number' if d == ONE else called(t)} can't be written in {n.text}: that's the unit of {'a plain number' if n.dims == ONE else called(kind(n.dims))}", n)
        return C.FLOAT

    def binop(self, op, a, b, n):
        x, y = dims(a), dims(b)
        if x is None or y is None or x == y == ONE: return super().binop(op, a, b, n)
        if op == "*": return kind(tuple(p + q for p, q in zip(x, y)))
        if op == "/": return kind(tuple(p - q for p, q in zip(x, y)))
        if x != y: self.fail(f"'{op}' needs the same kind of quantity on both sides, found {C.show(a)} and {C.show(b)}", n)
        if op in ("==", "!=", "<", "<=", ">", ">="): return C.BOOL
        if op in ("+", "-"): return C.prune(a)
        self.fail(f"'{op}' isn't defined for {C.show(a)}", n)

    def param(self, t, bound): return isinstance(C.prune(t), str) and C.prune(t)[0] == "#" or super().param(t, bound)

    def bound(self, ty, bound, node):
        t = C.prune(ty)
        if isinstance(t, str) and t[0] == "#" and (bound == "Ord" or getattr(node, "name", "") in ("abs", "sum")): return              # these only add and compare
        super().bound(ty, bound, node)

    def shown(self, a):
        """What print writes for a quantity: the number in its usual unit, and the unit."""
        t = C.prune(a.ty)
        if not (isinstance(t, str) and t[0] == "#"): return a
        f, s = symbol(dims(t)); n = Node("Interp", a, parts=[Node("As", a, a=a, scale=f, dims=dims(t), text=s), Node("Str", a, value=" " + s)]); super().expr(n); return n

    def special(self, n, name):
        t = super().special(n, name)
        if name in ("print", "str"): n.args = [self.shown(a) for a in n.args]
        return t

    def x_Interp(self, n, e, w): t = super().x_Interp(n, e, w); n.parts = [self.shown(p) for p in n.parts]; return t

    def x_Call(self, n, e, w):
        if n.f.kind == "Name" and n.f.name == "sqrt" and len(n.args) == 1 and "sqrt" not in self.fns:
            d = dims(self.expr(n.args[0]))
            if d and d != ONE:
                if any(p % 2 for p in d): self.fail(f"the square root of {called(n.args[0].ty)} is no quantity: an exponent is odd", n)
                n.builtin = "sqrt"; return kind(tuple(p // 2 for p in d))
        return super().x_Call(n, e, w)

    def convert(self, a, b):
        if isinstance(b, str) and b[0] == "#" and a == C.FLOAT: return f"make it a plain number: x as {symbol(dims(b))[1]}, or divide by a quantity of the same kind"
        if isinstance(a, str) and a[0] == "#" and b in (C.FLOAT, C.INT): return f"give the number a unit: 1.0 {symbol(dims(a))[1]}"
        return super().convert(a, b)


def check(src: str, folder=None, keywords=None):
    from .. import _HERE
    items = modules.load(src, keywords, folder, BlochParser)
    lib = modules.library(_HERE / "prelude.em") + modules.library(HERE / "prelude.bloch", BlochParser)
    if any(LARGE.search(own(text)) for text in [src] + [f[1] for f in lexer.FILES if f and f[0].endswith((".em", ".bloch"))]): lib += modules.library(HERE / "large.bloch", BlochParser)
    if any(HALL.search(own(text)) for text in [src] + [f[1] for f in lexer.FILES if f and f[0].endswith((".em", ".bloch")) and "library" not in f[0]]): lib += modules.library(HERE / "hall.bloch", BlochParser)
    if any(MODERN.search(own(text)) for text in [src] + [f[1] for f in lexer.FILES if f and f[0].endswith((".em", ".bloch")) and "library" not in f[0]]): lib += modules.library(HERE / "modern.bloch", BlochParser)
    return BlochChecker(items, lib)
