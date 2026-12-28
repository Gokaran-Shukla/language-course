"""Values and library functions shared by the two engines written in Python. MIT License."""
from __future__ import annotations

import math
import sys
import time

from .lexer import EmberError

LO, HI = -(1 << 63), (1 << 63) - 1


class Panic(EmberError): pass


def wrap(x: int) -> int:
    """Whole numbers have 64 bits and wrap around, as in the hardware."""
    return x if LO <= x <= HI else (x - LO & (1 << 64) - 1) + LO


def div(a, b, line=0):
    if b == 0: raise Panic("division by zero", line)
    q = abs(a) // abs(b)
    return wrap(q if (a < 0) == (b < 0) else -q)


def rem(a, b, line=0):
    if b == 0: raise Panic("division by zero", line)
    r = abs(a) % abs(b)
    return -r if a < 0 else r


def fdiv(a, b):
    if b: return a / b
    return math.nan if a == 0 or a != a else math.copysign(math.inf, a) * math.copysign(1.0, b)


def f2i(x):
    """Cuts off the fraction; what doesn't fit becomes the nearest number that does, and nan becomes 0."""
    return 0 if x != x else HI if x >= 9.223372036854775807e18 else LO if x <= -9.223372036854775808e18 else int(x)


def atan2(a, b): import math; return math.atan2(a, b)


CUSTOM: dict = {}                                                         # type -> function that shows it, set by the interpreter


class Data:
    """A struct or a variant of an enum."""
    __slots__ = ("name", "tag", "vals")

    def __init__(self, name, tag, vals): self.name, self.tag, self.vals = name, tag, vals
    def __eq__(self, o): return self.tag == o.tag and self.vals == o.vals
    def __hash__(self): return id(self)


def quote(s): return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


def show(v, inside=False) -> str:
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, str): return quote(v) if inside else v
    if isinstance(v, float): return repr(v)
    if isinstance(v, int): return str(v)
    if isinstance(v, list): return "[" + ", ".join(show(x, True) for x in v) + "]"
    if isinstance(v, dict): return "[" + (", ".join(f"{show(k, True)}: {show(x, True)}" for k, x in v.items()) or ":") + "]"
    if isinstance(v, Data) and v.name in CUSTOM: return CUSTOM[v.name](v)
    if isinstance(v, Data): return v.name.rsplit(".", 1)[-1] + ("(" + ", ".join(show(x, True) for x in v.vals) + ")" if v.vals else "")
    return "<fn>"


def raw(s): return s.encode("utf-8", "surrogateescape")
def text(b): return b.decode("utf-8", "surrogateescape")
def slen(s): return len(s) if s.isascii() else len(raw(s))


def slice_(s, a, b, line=0):
    n = slen(s)
    if not 0 <= a <= b <= n: raise Panic(f"slice {a}..{b} of a text with length {n}", line)
    return s[a:b] if s.isascii() else text(raw(s)[a:b])


def byte(s, i, line=0):
    n = slen(s)
    if not 0 <= i < n: raise Panic(f"index {i} is outside of a text with length {n}", line)
    return ord(s[i]) if s.isascii() else raw(s)[i]


def at(xs, i, line=0):
    if not 0 <= i < len(xs): raise Panic(f"index {i} is outside of a list with length {len(xs)}", line)
    return xs[i]


def pop(xs, line=0):
    if not xs: raise Panic("pop from an empty list", line)
    return xs.pop()


def mget(m, k, line=0):
    if k not in m: raise Panic(f"the key {show(k, True)} isn't in the map", line)
    return m[k]


def fill(v, n): return [v] * max(0, n)


def to_float(s, line=0):
    try: return float(s)
    except ValueError: raise Panic(f"{quote(s)} isn't a number", line) from None


def flog(x): return math.log(x) if x > 0 else (-math.inf if x == 0 else math.nan)
def fsqrt(x): return math.sqrt(x) if x >= 0 else math.nan
def fexp(x): return math.exp(x) if x < 709.78 else math.inf


def fpow(a, b):
    try: v = math.pow(a, b); return v
    except OverflowError: return math.inf
    except ValueError: return math.nan if a else math.inf


def chr_(n):
    return chr(n) if 0 <= n < 0x110000 and not 0xD800 <= n < 0xE000 else "\ufffd"


def read_file(p, line=0):
    try: return open(p, encoding="utf-8", errors="surrogateescape").read()
    except OSError: raise Panic(f"the file {quote(p)} can't be read", line) from None


def read_line():
    s = sys.stdin.readline(); return s[:-1] if s.endswith("\n") else s


MATH = {"sqrt": fsqrt, "sin": math.sin, "cos": math.cos, "exp": fexp, "log": flog, "floor": lambda x: float(math.floor(x)) if math.isfinite(x) else x}
clock = time.perf_counter
