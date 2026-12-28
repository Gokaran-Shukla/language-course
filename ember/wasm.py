"""Step 8c of Ember: core -> WebAssembly, as the bytes of a finished module. WebAssembly is a stack machine with structured loops, so the way from
the core is short. Texts and maps are handled by the host (assets/ember-host.js); lists and records live in the memory of the module.

Garbage collection. Nobody can look at the stack of WebAssembly from outside. So every function that may allocate keeps a copy of its pointers in a
frame on a second stack in the memory (the shadow stack), where the collector in the host finds them. It runs only at safe points: at the entry of
such a function and at the head of a loop. A pointer that's waiting in the middle of an expression while a function is called gets a place too. MIT License."""
from __future__ import annotations

import struct

from .bytecode import ARGC
from .lower import COMPARE, RET, Core, kind
from .values import raw

I32, I64, F64, NONE = 0x7F, 0x7E, 0x7C, 0x40
WT = {"i": I64, "p": I64, "f": F64, "a": I32}
FLAG, TABLE, SHADOW = 8, 16, 4 << 20                                      # "please collect"; first free cell of every size; bytes for the shadow stack
FKIND = {"str_f": ["f"], "pow": ["f", "f"], "atan2": ["f", "f"]}
OPI = {"add": 0x7C, "sub": 0x7D, "mul": 0x7E, "and": 0x83, "or": 0x84, "xor": 0x85, "shl": 0x86, "shr": 0x87, "eq": 0x51, "ne": 0x52, "lt": 0x53, "gt": 0x55, "le": 0x57, "ge": 0x59}
OPF = {"add": 0xA0, "sub": 0xA1, "mul": 0xA2, "div": 0xA3, "eq": 0x61, "ne": 0x62, "lt": 0x63, "gt": 0x64, "le": 0x65, "ge": 0x66}


def leb(n: int) -> bytes:
    """Unsigned number in groups of seven bits."""
    o = bytearray()
    while True:
        b = n & 127; n >>= 7; o.append(b | (128 if n else 0))
        if not n: return bytes(o)


def sleb(n: int) -> bytes:
    o = bytearray()
    while True:
        b = n & 127; n >>= 7
        if n == 0 and not b & 64 or n == -1 and b & 64: o.append(b); return bytes(o)
        o.append(b | 128)


def vec(items) -> bytes: items = list(items); return leb(len(items)) + b"".join(items)
def section(n, body) -> bytes: return bytes([n]) + leb(len(body)) + body
def name(s) -> bytes: b = s.encode(); return leb(len(b)) + b


def reaches(e) -> bool:
    """Can this expression allocate or call?"""
    return isinstance(e, tuple) and (e[:1] in (("call",), ("calli",), ("rt",), ("new",), ("list",)) or any(map(reaches, e)))


def allocates(e) -> bool: return isinstance(e, tuple) and (e[:1] in (("rt",), ("new",), ("list",)) or any(map(allocates, e)))
def makes(ss) -> bool: return any(any(makes(x) if isinstance(x, list) else allocates(x) for x in s[1:]) for s in ss)
def calls(e) -> bool: return isinstance(e, tuple) and (e[:1] in (("call",), ("calli",)) or any(map(calls, e)))
def touches(ss) -> bool: return any(any(touches(x) if isinstance(x, list) else reaches(x) for x in s[1:]) for s in ss)


class Module:
    def __init__(self, core: Core):
        self.core = core; self.types: list[bytes] = []; self.used: list[str] = []
        self.imports = [(n, FKIND.get(n, ["i"] * ARGC[n]), RET[n]) for n in ARGC if n not in ("push", "clock")] + [("clock", [], "f")]
        self.imports += [(n, ["f"], "f") for n in ("sin", "cos", "exp", "log")] + [("refill", ["i"], "i"), ("big", ["i"], "i"), ("collect", [], None), ("deep", [], None), ("bounds", ["i", "i", "i"], None), ("divzero", ["i"], None)]
        self.fid = {f"host.{n}": i for i, (n, _, _) in enumerate(self.imports)}
        helpers = ["$alloc", "$leaf", "$push", "$div", "$rem", "$list"]
        for n in helpers + list(core.fns): self.fid[n] = len(self.fid)
        self.ref = {n: i for i, n in enumerate(core.fns)}                                             # the number in the table for calls through values
        at, self.at, data = 2080, [], b""
        for s in core.strings:
            b = raw(s); self.at.append(at + len(data)); data += struct.pack("<q", len(b)) + b + b"\0" * (8 - len(b) % 8)
        self.low = (at + len(data) + 15) & ~15; self.heap = (self.low + SHADOW + 65535) & ~65535
        sigs = [(p, r) for _, p, r in self.imports] + [(["i"], "i"), (["i"], "i"), (["i", "i"], None), (["i", "i", "i"], "i"), (["i", "i", "i"], "i"), (["i"], "i")] + [([f.slots[p] for p in f.params], f.ret) for f in core.fns.values()]
        ty = [self.type(*s) for s in sigs]; ni = len(self.imports)
        bodies = [self.helper(h) for h in helpers] + [self.function(f) for f in core.fns.values()]
        self.bytes = b"\0asm\1\0\0\0" + section(1, vec(self.types)) + section(2, vec(name("host") + name(n) + b"\0" + leb(t) for (n, _, _), t in zip(self.imports, ty))) + section(3, vec(map(leb, ty[ni:]))) \
            + section(4, b"\1\x70\0" + leb(len(core.fns))) + section(5, b"\1\0" + leb(self.heap // 65536)) \
            + section(6, vec([bytes([I32, 1, 0x41]) + sleb(self.low) + b"\x0b", bytes([I32, 0, 0x41]) + sleb(self.heap) + b"\x0b"] + [bytes([WT[k], 1]) + (b"\x42\0" if k != "f" else b"\x44" + b"\0" * 8) + b"\x0b" for k in core.globals])) \
            + section(7, vec([name("memory") + b"\2\0", name("main") + b"\0" + leb(self.fid["main$"]), name("alloc") + b"\0" + leb(self.fid["$alloc"]), name("push") + b"\0" + leb(self.fid["$push"]), name("leaf") + b"\0" + leb(self.fid["$leaf"]), name("sp") + b"\3\0", name("base") + b"\3\1"] + [name(f"root{i}") + b"\3" + leb(i + 2) for i, k in enumerate(core.globals) if k == "p"])) \
            + section(9, b"\1\0\x41\0\x0b" + vec(leb(self.fid[n]) for n in core.fns)) + section(10, vec(leb(len(b)) + b for b in bodies)) + (section(11, b"\1\0\x41" + sleb(at) + b"\x0b" + leb(len(data)) + data) if data else b"")

    def type(self, params, ret) -> int:
        t = b"\x60" + vec(bytes([WT[k]]) for k in params) + (bytes([1, WT[ret]]) if ret else b"\0")
        if t not in self.types: self.types.append(t)
        return self.types.index(t)

    # ------------------------------------------------------------ the few functions that the compiler brings along
    def helper(self, h):
        g = lambda n: b"\x20" + leb(n); s = lambda n: b"\x21" + leb(n); c = lambda n: b"\x42" + sleb(n); call = lambda n: b"\x10" + leb(self.fid[n]); a = b"\xa7"        # local.get, local.set, i64.const, call, address
        ld = lambda o: b"\x29\3" + leb(o); st = lambda o: b"\x37\3" + leb(o); END = b"\x0b"
        if h in ("$alloc", "$leaf"):                                                                  # take the first free cell of this size; if there's none, the host prepares a block
            k = 0 if h == "$alloc" else 129; cell = g(0) + c(15) + b"\x7c" + c(4) + b"\x88" + g(0) + b"\x50\xad\x7c"
            return b"\1\2\x7e" + g(0) + c(2048) + b"\x55\x04\x40" + g(0) + call("host.big") + b"\x0f" + END + cell + c(k) + b"\x7c" + s(1) + g(1) + c(8) + b"\x7e" + a + ld(TABLE) + b"\x22\2\x50\x04\x40" + g(1) + call("host.refill") + s(2) + END \
                + g(1) + c(8) + b"\x7e" + a + g(2) + a + ld(0) + st(TABLE) + g(2) + END
        if h == "$list": return b"\1\1\x7e" + c(24) + call("$alloc") + s(1) + g(1) + a + g(0) + st(0) + g(1) + a + g(0) + st(8) + g(1) + a + g(0) + c(8) + b"\x7e" + call("$alloc") + st(16) + g(1) + END
        if h == "$push":                                                                              # locals: 0 list, 1 value, 2 length, 3 new place, 4 capacity
            grow = g(2) + b"\x50\x04\x7e" + c(4) + b"\x05" + g(2) + c(2) + b"\x7e" + END + s(4) + g(4) + c(8) + b"\x7e" + call("$alloc") + s(3) + g(3) + a + g(0) + a + ld(16) + a + g(2) + c(8) + b"\x7e" + a + b"\xfc\x0a\0\0" + g(0) + a + g(3) + st(16) + g(0) + a + g(4) + st(8)
            return b"\1\3\x7e" + g(0) + a + ld(0) + s(2) + g(2) + g(0) + a + ld(8) + b"\x51\x04\x40" + grow + END + g(0) + a + ld(16) + g(2) + c(8) + b"\x7e\x7c" + a + g(1) + st(0) + g(0) + a + g(2) + c(1) + b"\x7c" + st(0) + END
        zero = g(1) + b"\x50\x04\x40" + g(2) + call("host.divzero") + END + g(1) + c(-1) + b"\x51\x04\x7e"
        return b"\0" + zero + ((c(0) + g(0) + b"\x7d\x05" + g(0) + g(1) + b"\x7f") if h == "$div" else (c(0) + b"\x05" + g(0) + g(1) + b"\x81")) + END + END

    # ------------------------------------------------------------ functions
    def function(self, f, sure=False):
        self.f, self.o, self.depth, self.loops = f, bytearray(), 0, []
        n = len(f.params); self.map = {p: i for i, p in enumerate(f.params)}; self.locals = []
        for i, k in enumerate(f.slots):
            if i not in self.map: self.map[i] = n + len(self.locals); self.locals.append(k)
        self.fp = self.temp("a") if touches(f.body) else None; self.place = {}; self.size = 0; self.skipped = False; self.sure = sure
        if self.fp is not None:
            for p in f.params:
                if f.slots[p] == "p": self.shadow(p)
            if makes(f.body): self.safepoint()
        self.block(f.body); front = b""
        if f.ret: self.o += b"\x00"                                                                   # unreachable
        elif self.fp is not None: self.pop()
        if self.fp is not None and self.size and self.skipped: return self.function(f, True)          # a frame after all: once more, with a clean-up at every return
        if self.fp is not None and self.size:                                                         # the size of the frame is known only now
            size = 8 * self.size; body, self.o = self.o, bytearray()
            self.w(0x23, 0, 0x22, leb(self.fp), 0x41, sleb(size), 0x6A, 0x24, 0, 0x23, 0, 0x41, sleb(self.low + SHADOW), 0x4B, 0x04, NONE); self.call("host.deep"); self.w(0x0B); front, self.o = bytes(self.o), body
        return vec(b"\1" + bytes([WT[k]]) for k in self.locals) + front + bytes(self.o) + b"\x0b"

    def spot(self): self.size += 1; return 8 * (self.size - 1)
    def shadow(self, slot):
        """Copy a pointer variable into the frame."""
        if slot not in self.place: self.place[slot] = self.spot()
        self.get(self.fp); self.get(self.map[slot]); self.store("i", self.place[slot])

    def keep(self):
        """The pointer on top of the stack has to survive a call: put a copy into the frame."""
        t = self.temp(); self.w(0x22, leb(t)); self.get(self.fp); self.get(t); self.store("i", self.spot())

    def pop(self):
        if self.size or self.sure: self.get(self.fp); self.w(0x24, 0)
        else: self.skipped = True                                                                     # so far there's no frame
    def safepoint(self): self.w(0x41, FLAG, 0x28, 2, 0, 0x04, NONE); self.call("host.collect"); self.w(0x0B)

    def several(self, es):
        """Operands from left to right; pointers that wait while a later one calls a function are kept."""
        for i, e in enumerate(es):
            self.expr(e)
            if kind(e, self.f) == "p" and e[0] not in ("get", "str", "gget") and any(map(calls, es[i + 1:])): self.keep()

    def temp(self, k="i"): self.locals.append(k); return len(self.f.params) + len(self.locals) - 1
    def w(self, *bs):
        for b in bs: self.o += bytes([b]) if isinstance(b, int) else b
    def get(self, n): self.w(0x20, leb(n))
    def put(self, n): self.w(0x21, leb(n))
    def const(self, n): self.w(0x42, sleb(n))
    def call(self, n): self.w(0x10, leb(self.fid[n]))
    def load(self, k, off): self.w(0x2B if k == "f" else 0x29, 3, leb(off))
    def store(self, k, off): self.w(0x39 if k == "f" else 0x37, 3, leb(off))
    def addr(self): self.w(0xA7)
    def open(self, op): self.w(op, NONE); self.depth += 1
    def close(self): self.w(0x0B); self.depth -= 1

    def block(self, ss):
        for s in ss: self.stmt(s)

    def truth(self, c):
        """A condition as the 32-bit number that if and br_if want."""
        if c[0] == "bin" and c[1] in COMPARE: self.expr(c[2]); self.expr(c[3]); self.w((OPF if c[4] == "f" else OPI)[c[1]])
        elif c[0] == "not": self.truth(c[1]); self.w(0x45)
        elif c[0] in ("and", "or"):
            self.truth(c[1]); self.w(0x04, I32)
            if c[0] == "and": self.truth(c[2]); self.w(0x05, 0x41, 0)
            else: self.w(0x41, 1, 0x05); self.truth(c[2])
            self.w(0x0B)
        else: self.expr(c); self.w(0x50, 0x45)

    def element(self, l, i, line, v=None):
        """Checks the index and leaves the address of the element on the stack. v, a new value for the element, is calculated before the check."""
        a, n = self.temp(), self.temp(); self.several([l, i] + ([v] if v else [])); t = None
        if v: t = self.temp(kind(v, self.f)); self.put(t)
        self.put(n); self.put(a)
        self.get(n); self.get(a); self.addr(); self.load("i", 0); self.w(0x5A, 0x04, NONE); self.get(n); self.get(a); self.addr(); self.load("i", 0); self.const(line); self.call("host.bounds"); self.w(0x0B)
        self.get(a); self.addr(); self.load("i", 16); self.get(n); self.const(3); self.w(0x86, 0x7C); self.addr(); return t

    def stmt(self, s):
        k = s[0]
        if k == "set":
            self.expr(s[2]); self.put(self.map[s[1]])
            if self.f.slots[s[1]] == "p" and self.fp is not None: self.shadow(s[1])
        elif k == "gset": self.expr(s[2]); self.w(0x24, leb(s[1] + 2))
        elif k == "do":
            self.expr(s[1])
            if s[1][0] not in ("call", "calli", "rt") or s[1][3]: self.w(0x1A)
        elif k == "if":
            self.truth(s[1]); self.open(0x04); self.block(s[2])
            if s[3]: self.w(0x05); self.block(s[3])
            self.close()
        elif k == "loop":                                                                             # block { loop { leave if not cond; block { body } step; again } }
            self.open(0x02); end = self.depth; self.open(0x03); top = self.depth
            if self.fp is not None and (makes(s[2]) or makes(s[3]) or s[1] and allocates(s[1])): self.safepoint()
            if s[1]: self.truth(s[1]); self.w(0x45, 0x0D, leb(self.depth - end))
            self.open(0x02); self.loops.append((end, self.depth)); self.block(s[2]); self.loops.pop(); self.close(); self.block(s[3]); self.w(0x0C, leb(self.depth - top)); self.close(); self.close()
        elif k in ("break", "continue"): self.w(0x0C, leb(self.depth - self.loops[-1][k == "continue"]))
        elif k == "ret":
            if s[1]: self.expr(s[1])
            if self.fp is not None: self.pop()
            self.w(0x0F)
        elif k == "setidx": t = self.element(s[1], s[2], s[4], s[3]); self.get(t); self.store(kind(s[3], self.f), 0)
        elif k == "setfld":
            self.expr(s[1])
            if s[1][0] != "get" and calls(s[3]): self.keep()
            self.addr(); self.expr(s[3]); self.store(kind(s[3], self.f), 8 * s[2])

    def expr(self, e):
        k = e[0]
        if k == "int": self.const(e[1])
        elif k == "float": self.w(0x44, struct.pack("<d", e[1]))
        elif k == "str": self.const(self.at[e[1]])
        elif k == "get": self.get(self.map[e[1]])
        elif k == "gget": self.w(0x23, leb(e[1] + 2))
        elif k == "bin":
            o, t = e[1], e[4]
            if o in COMPARE: self.truth(e); self.w(0xAD); return
            self.expr(e[2]); self.expr(e[3])
            if o in ("div", "rem") and t == "i": self.const(e[5]); self.call("$" + o)
            else: self.w((OPF if t == "f" else OPI)[o])
        elif k in ("not", "and", "or"): self.truth(e); self.w(0xAD)
        elif k == "neg":
            if e[2] == "f": self.expr(e[1]); self.w(0x9A)
            else: self.const(0); self.expr(e[1]); self.w(0x7D)
        elif k == "inv": self.expr(e[1]); self.const(-1); self.w(0x85)
        elif k == "i2f": self.expr(e[1]); self.w(0xB9)
        elif k == "f2i": self.expr(e[1]); self.w(0xFC, 6)
        elif k == "bits": self.expr(e[1]); self.w(0xBD)
        elif k == "unbits": self.expr(e[1]); self.w(0xBF)
        elif k == "math": self.expr(e[2]); self.w({"sqrt": 0x9F, "floor": 0x9C}[e[1]]) if e[1] in ("sqrt", "floor") else self.call("host." + e[1])
        elif k == "call":
            self.several(e[2]); self.call(e[1])
        elif k == "rt":
            self.several(e[2]); self.call("$push" if e[1] == "push" else "host." + e[1])
        elif k == "calli":
            self.several((e[1],) + e[2])
            self.expr(e[1]); self.addr(); self.load("i", 0); self.addr(); self.w(0x11, leb(self.type([kind(a, self.f) for a in (e[1],) + e[2]], e[3])), 0)
        elif k == "llen": self.expr(e[1]); self.addr(); self.load("i", 0)
        elif k == "idx": self.element(e[1], e[2], e[4]); self.load(e[3], 0)
        elif k == "fld": self.expr(e[1]); self.addr(); self.load(e[3], 8 * e[2])
        elif k == "fnref": self.const(self.ref[e[1]])
        elif k in ("new", "list"):
            t = self.temp(); vs = [self.temp(kind(a, self.f)) for a in e[1]]
            self.several(e[1])
            for v in reversed(vs): self.put(v)
            self.const(8 * len(vs) if k == "new" else len(vs)); self.call("$alloc" if k == "new" else "$list"); self.put(t)
            base = t
            if k == "list" and vs: base = self.temp(); self.get(t); self.addr(); self.load("i", 16); self.put(base)
            for i, (a, v) in enumerate(zip(e[1], vs)): self.get(base); self.addr(); self.get(v); self.store(kind(a, self.f), 8 * i)
            self.get(t)
        else: raise AssertionError(k)


def generate(core: Core) -> bytes: return Module(core).bytes
