"""Step 5 of Ember: core -> bytecode for a stack machine, and a virtual machine in Python that runs it.
The same bytecode, written to a file, runs in the fast virtual machine native/vm.c. MIT License."""
from __future__ import annotations

import struct
import sys

from . import values as V
from .lower import COMPARE, Core, RET, kind

OPS = """const constf str get set get2 inc gget gset pop
addi subi muli divi remi andi ori xori shli shri negi inv addc addf subf mulf divf negf
eqi nei lti lei gti gei eqf nef ltf lef gtf gef not i2f f2i
jmp jz jnz jz_eq jz_ne jz_lt jz_le jz_gt jz_ge
call calli ret retv rt math idx idx2 setidx fld setfld new list llen fnref halt""".split()
CODE = {o: i for i, o in enumerate(OPS)}
ARGC = {"concat": 2, "streq": 2, "strcmp": 2, "str_i": 1, "str_f": 1, "str_b": 1, "quote": 1, "stridx": 3, "slen": 1, "byte": 3, "slice": 4, "chr": 1, "chars": 1, "push": 2, "pop": 2, "fill": 2,
        "map_new": 1, "map_set": 3, "map_get": 3, "map_has": 2, "map_del": 2, "map_len": 1, "map_keys": 1, "pow": 2, "clock": 0, "read_line": 0, "read_file": 2, "s2f": 2, "panic": 2, "print": 1,
        "_thread_start": 1, "_thread_join": 1, "cores": 0, "_mon_new": 0, "_mon_enter": 1, "_mon_leave": 1, "_mon_wait": 1, "_mon_wake": 1, "atan2": 2, "_lapack": 5}
RT = list(ARGC)
RTID = {n: i for i, n in enumerate(RT)}
MATHS = ["sqrt", "sin", "cos", "exp", "log", "floor"]
BIN = {"add": "add", "sub": "sub", "mul": "mul", "div": "div", "rem": "rem", "and": "and", "or": "or", "xor": "xor", "shl": "shl", "shr": "shr", "eq": "eq", "ne": "ne", "lt": "lt", "le": "le", "gt": "gt", "ge": "ge"}


class Code:
    """The bytecode of one function."""
    def __init__(self, name, nparams, nslots, ret): self.name, self.nparams, self.nslots, self.ret, self.code, self.stack = name, nparams, nslots, ret, [], 0


class Compiler:
    def __init__(self, core: Core, fuse=True):
        self.core, self.fuse = core, fuse
        self.ids = {n: i for i, n in enumerate(core.fns)}
        self.codes = [self.function(f) for f in core.fns.values()]

    def function(self, f):
        self.fn, self.out, self.depth, self.most, self.loops, self.labels = f, [], 0, 0, [], 0
        self.block(f.body); self.emit("ret" if not f.ret else "halt", 0)
        c = Code(f.name, len(f.params), len(f.slots), f.ret); c.stack = self.most + 2
        out = peephole(self.out) if self.fuse else self.out
        place, n = {}, 0
        for op, a in out:                                                  # labels become addresses
            if op == "label": place[a] = n
            else: n += 1
        c.code = [(op, place[a] if op.startswith("j") else a) for op, a in out if op != "label"]
        return c

    def emit(self, op, a=0, change=0): self.out.append((op, a)); self.depth += change; self.most = max(self.most, self.depth)
    def label(self): self.labels += 1; return self.labels
    def here(self, l): self.out.append(("label", l))

    def block(self, ss):
        for s in ss: self.stmt(s)

    def jump_if_not(self, c, l):
        if c[0] == "not": self.jump_if(c[1], l)
        elif c[0] == "and": self.jump_if_not(c[1], l); self.jump_if_not(c[2], l)
        elif c[0] == "or": yes = self.label(); self.jump_if(c[1], yes); self.jump_if_not(c[2], l); self.here(yes)
        elif c == ("int", 1): pass
        else: self.expr(c); self.emit("jz", l, -1)

    def jump_if(self, c, l):
        if c[0] == "not": self.jump_if_not(c[1], l)
        elif c[0] == "or": self.jump_if(c[1], l); self.jump_if(c[2], l)
        elif c[0] == "and": no = self.label(); self.jump_if_not(c[1], no); self.jump_if(c[2], l); self.here(no)
        else: self.expr(c); self.emit("jnz", l, -1)

    def stmt(self, s):
        k = s[0]
        if k == "set": self.expr(s[2]); self.emit("set", s[1], -1)
        elif k == "gset": self.expr(s[2]); self.emit("gset", s[1], -1)
        elif k == "do":
            self.expr(s[1])
            if s[1][0] not in ("call", "calli", "rt") or s[1][3]: self.emit("pop", 0, -1)
        elif k == "if":
            no, end = self.label(), self.label(); self.jump_if_not(s[1], no); self.block(s[2])
            if s[3]: self.emit("jmp", end); self.here(no); self.block(s[3]); self.here(end)
            else: self.here(no)
        elif k == "loop":                                                  # the test stands at the end: one jump less per round
            top, test, step, end = (self.label() for _ in range(4))
            if s[1]: self.jump_if_not(s[1], end)
            self.here(top); self.loops.append((end, step)); self.block(s[2]); self.loops.pop(); self.here(step); self.block(s[3])
            if s[1]: self.jump_if(s[1], top)
            else: self.emit("jmp", top)
            self.here(end); del test
        elif k == "break": self.emit("jmp", self.loops[-1][0])
        elif k == "continue": self.emit("jmp", self.loops[-1][1])
        elif k == "ret":
            if s[1] is None: self.emit("ret")
            else: self.expr(s[1]); self.emit("retv", 0, -1)
        elif k == "setidx": self.expr(s[1]); self.expr(s[2]); self.expr(s[3]); self.emit("setidx", s[4], -3)
        elif k == "setfld": self.expr(s[1]); self.expr(s[3]); self.emit("setfld", s[2], -2)

    def expr(self, e):
        k = e[0]
        if k == "int": self.emit("const", e[1], 1)
        elif k == "float": self.emit("constf", e[1], 1)
        elif k in ("str", "get", "gget"): self.emit(k, e[1], 1)
        elif k == "bin": self.expr(e[2]); self.expr(e[3]); self.emit(BIN[e[1]] + ("f" if e[4] == "f" else "i"), e[5] if e[1] in ("div", "rem") else 0, -1)
        elif k in ("neg", "not", "inv", "i2f", "f2i", "llen"): self.expr(e[1]); self.emit(k + ("" if k != "neg" else e[2] if e[2] == "f" else "i"))
        elif k in ("bits", "unbits"): self.expr(e[1])
        elif k == "math": self.expr(e[2]); self.emit("math", MATHS.index(e[1]))
        elif k in ("call", "rt", "calli"):
            if k == "calli": self.expr(e[1])
            for a in e[2]: self.expr(a)
            n = len(e[2]); up = 1 if e[3] else 0
            if k == "call": self.emit("call", self.ids[e[1]], up - n)
            elif k == "rt": self.emit("rt", RTID[e[1]], up - n)
            else: self.emit("calli", n, up - n - 1)
        elif k in ("and", "or"):
            end, other = self.label(), self.label()
            (self.jump_if_not if k == "and" else self.jump_if)(e[1], other)
            self.expr(e[2]); self.emit("jmp", end); self.depth -= 1; self.here(other); self.emit("const", 0 if k == "and" else 1, 1); self.here(end)
        elif k == "idx": self.expr(e[1]); self.expr(e[2]); self.emit("idx", e[4], -1)
        elif k == "fld": self.expr(e[1]); self.emit("fld", e[2])
        elif k == "fnref": self.emit("fnref", self.ids[e[1]], 1)
        elif k in ("new", "list"):
            for a in e[1]: self.expr(a)
            self.emit(k, len(e[1]), 1 - len(e[1]))
        else: raise AssertionError(k)


def peephole(code):
    """Common sequences become one instruction. Works on a window of the last instructions and never looks across a label."""
    out = []
    for op, a in code:
        out.append((op, a))
        while len(out) > 1:
            (o1, a1), (o2, a2) = out[-2:]
            if o1 == "get" and o2 == "get" and a1 < 65536 > a2: new = ("get2", a1 | a2 << 16)
            elif o1 == "const" and o2 == "addi": new = ("addc", a1)
            elif o1 == "const" and o2 == "subi" and a1 != -(1 << 63): new = ("addc", -a1)
            elif o2 in ("jz", "jnz") and o1[-1] == "i" and o1[:-1] in COMPARE:
                t = o1[:-1]; new = ("jz_" + (t if o2 == "jz" else {"eq": "ne", "ne": "eq", "lt": "ge", "ge": "lt", "le": "gt", "gt": "le"}[t]), a2)
            elif o1 == "get2" and o2 == "idx" and 0 <= a2 < 1 << 31: new = ("idx2", a1 | a2 << 32)
            elif len(out) > 2 and o2 == "set" and o1 == "addc" and out[-3] == ("get", a2) and abs(a1) < 1 << 31: out[-3:] = [("inc", a2 | a1 << 16)]; continue
            else: break
            out[-2:] = [new]
    return out


def listing(codes) -> str:
    o = []
    for c in codes:
        o.append(f"{c.name}  ({c.nparams} parameters, {c.nslots} slots)")
        for i, (op, a) in enumerate(c.code):
            t = "" if op in ("ret", "retv", "pop", "not", "halt") or (a == 0 and op[-1] in "if" and op not in ("constf",)) else f"s{a & 65535} s{a >> 16 & 65535}" if op in ("get2", "idx2") else f"s{a & 65535} {a >> 16:+d}" if op == "inc" else f"-> {a}" if op.startswith("j") else codes[a].name if op in ("call", "fnref") else RT[a] if op == "rt" else MATHS[a] if op == "math" else f"s{a}" if op in ("get", "set") else str(a)
            o.append(f"  {i:4d}  {op:7s} {t}")
    return "\n".join(o)


def dump(core: Core, codes) -> bytes:
    """The file for the virtual machine in C: everything as 64-bit words."""
    W = lambda *v: b"".join(struct.pack("<q", x) for x in v)
    def S(s): b = V.raw(s); return W(len(b)) + b + b"\0" * (-len(b) % 8)
    o = [b"EMBER001", W(len(core.globals), len(core.strings), len(codes))] + [S(s) for s in core.strings]
    for c in codes:
        o += [S(c.name), W(c.nparams, c.nslots, c.stack, 1 if c.ret else 0, len(c.code))]
        o += [struct.pack("<qd", CODE[op], a) if op == "constf" else W(CODE[op], a) for op, a in c.code]
    return b"".join(o)


class VM:
    """A stack machine. Slots of the running function lie in a list, temporary values on the stack."""
    def __init__(self, core: Core, codes=None, out=None):
        self.core, self.codes = core, codes or Compiler(core).codes
        self.out = out or sys.stdout.write
        self.steps, self.globals = 0, [0] * len(core.globals)
        self.counts = None

    def runtime(self, name, a, line_of=None):
        f = getattr(self, "r_" + name, None)
        return f(*a)

    def r_concat(self, a, b): return a + b
    def r_streq(self, a, b): return int(a == b)
    def r_strcmp(self, a, b): a, b = V.raw(a), V.raw(b); return (a > b) - (a < b)
    def r_str_i(self, a): return str(a)
    def r_str_f(self, a): return repr(a)
    def r_str_b(self, a): return "true" if a else "false"
    def r_quote(self, a): return V.quote(a)
    def r_stridx(self, s, i, l): V.byte(s, i, l); return V.slice_(s, i, i + 1)
    def r_slen(self, s): return V.slen(s)
    def r_byte(self, s, i, l): return V.byte(s, i, l)
    def r_slice(self, s, a, b, l): return V.slice_(s, a, b, l)
    def r_chr(self, n): return V.chr_(n)
    def r_chars(self, s): return list(s)
    def r_push(self, xs, v): xs.append(v)
    def r_pop(self, xs, l): return V.pop(xs, l)
    def r_fill(self, v, n): return V.fill(v, n)
    def r_map_new(self, k): return {}
    def r_map_set(self, m, k, v): m[k] = v
    def r_map_get(self, m, k, l): return V.mget(m, k, l)
    def r_map_has(self, m, k): return int(k in m)
    def r_map_del(self, m, k): m.pop(k, None)
    def r_map_len(self, m): return len(m)
    def r_map_keys(self, m): return list(m)
    def r_pow(self, a, b): return V.fpow(a, b)
    def r_atan2(self, a, b): return V.atan2(a, b)
    def r_clock(self): return V.clock()
    def r_read_line(self): return V.read_line()
    def r_read_file(self, p, l): return V.read_file(p, l)
    def r_s2f(self, s, l): return V.to_float(s, l)
    def r_panic(self, s, l): raise V.Panic(s, l)
    def r__thread_start(self, f): return -1                               # no threads here: whoever starts a task runs it himself
    def r__thread_join(self, t): pass
    def r_cores(self): return 1
    def r__lapack(self, *a): return 0                                    # only native programs know LAPACK; the library then calculates itself
    def r__mon_new(self): return 0
    def r__mon_enter(self, m): pass
    r__mon_leave = r__mon_wake = r__mon_enter
    def r__mon_wait(self, m): return 0
    def r_print(self, s): self.out(s + "\n")

    def run(self, limit=None):
        N = CODE; codes = [[(N[o], a) for o, a in c.code] for c in self.codes]; info = [(c.nparams, c.nslots) for c in self.codes]
        rts = [(getattr(self, "r_" + n), ARGC[n], RET[n]) for n in RT]; maths = [V.MATH[m] for m in MATHS]; strings, glob, wrap = self.core.strings, self.globals, V.wrap
        (CONST, CONSTF, STR, GET, SET, GET2, INC, GGET, GSET, POP, ADDI, SUBI, MULI, DIVI, REMI, ANDI, ORI, XORI, SHLI, SHRI, NEGI, INV, ADDC, ADDF, SUBF, MULF, DIVF, NEGF, EQI, NEI, LTI, LEI, GTI, GEI, EQF, NEF, LTF, LEF,
         GTF, GEF, NOT, I2F, F2I, JMP, JZ, JNZ, JEQ, JNE, JLT, JLE, JGT, JGE, CALL, CALLI, RETN, RETV, RTC, MATHC, IDX, IDX2, SETIDX, FLD, SETFLD, NEW, LIST, LLEN, FNREF, HALT) = range(len(OPS))
        st: list = []; push, pop = st.append, st.pop
        code, pc, s, frames, steps = codes[0], 0, [0] * info[0][1], [], 0
        while True:
            op, a = code[pc]; pc += 1; steps += 1
            if op == GET: push(s[a])
            elif op == GET2: push(s[a & 65535]); push(s[a >> 16])
            elif op == CONST or op == CONSTF: push(a)
            elif op == SET: s[a] = pop()
            elif op == IDX2: push(V.at(s[a & 65535], s[a >> 16 & 65535], a >> 32))
            elif op == INC: s[a & 65535] = wrap(s[a & 65535] + (a >> 16))
            elif op == ADDC: st[-1] = wrap(st[-1] + a)
            elif JEQ <= op <= JGE:
                y = pop(); x = pop()
                if not (x < y if op == JLT else x >= y if op == JGE else x == y if op == JEQ else x != y if op == JNE else x <= y if op == JLE else x > y):
                    pc = a
                    if limit and steps > limit: raise V.Panic(f"stopped after {limit} steps")
            elif op == ADDF: y = pop(); st[-1] += y
            elif op == MULF: y = pop(); st[-1] *= y
            elif op == SUBF: y = pop(); st[-1] -= y
            elif op == ADDI: y = pop(); st[-1] = wrap(st[-1] + y)
            elif op == SUBI: y = pop(); st[-1] = wrap(st[-1] - y)
            elif op == MULI: y = pop(); st[-1] = wrap(st[-1] * y)
            elif op == JMP:
                pc = a
                if limit and steps > limit: raise V.Panic(f"stopped after {limit} steps")
            elif op == JZ:
                if not pop():
                    pc = a
                    if limit and steps > limit: raise V.Panic(f"stopped after {limit} steps")
            elif op == JNZ:
                if pop():
                    pc = a
                    if limit and steps > limit: raise V.Panic(f"stopped after {limit} steps")
            elif op == IDX: i = pop(); st[-1] = V.at(st[-1], i, a)
            elif op == SETIDX: v = pop(); i = pop(); xs = pop(); V.at(xs, i, a); xs[i] = v
            elif op == CALL:
                n, m = info[a]
                if len(frames) > 100000: raise V.Panic("too many nested calls")
                frames.append((code, pc, s)); s = st[len(st) - n:] + [0] * (m - n) if n else [0] * m
                if n: del st[-n:]
                code, pc = codes[a], 0
            elif op == RETV or op == RETN:
                if not frames: self.steps = steps; return
                code, pc, s = frames.pop()
            elif op == RTC:
                f, n, r = rts[a]
                if n: args = st[-n:]; del st[-n:]; v = f(*args)
                else: v = f()
                if r: push(v)
            elif op == FLD: st[-1] = st[-1][a]
            elif op == SETFLD: v = pop(); pop()[a] = v
            elif op == NEW or op == LIST:
                if a: v = st[-a:]; del st[-a:]; push(v)
                else: push([])
            elif op == CALLI:
                f = st[-a - 1][0]; n, m = info[f]
                if len(frames) > 100000: raise V.Panic("too many nested calls")
                frames.append((code, pc, s)); s = st[-n:] + [0] * (m - n); del st[-n:]; code, pc = codes[f], 0
            elif op == LLEN: st[-1] = len(st[-1])
            elif op == GGET: push(glob[a])
            elif op == GSET: glob[a] = pop()
            elif op == STR: push(strings[a])
            elif EQI <= op <= GEF:
                y = pop(); x = st[-1]; o = op - EQI if op <= GEI else op - EQF
                st[-1] = int(x == y if o == 0 else x != y if o == 1 else x < y if o == 2 else x <= y if o == 3 else x > y if o == 4 else x >= y)
            elif op == NOT: st[-1] = 1 - st[-1]
            elif op == DIVI: y = pop(); st[-1] = V.div(st[-1], y, a)
            elif op == REMI: y = pop(); st[-1] = V.rem(st[-1], y, a)
            elif op == DIVF: y = pop(); st[-1] = V.fdiv(st[-1], y)
            elif op == NEGF: st[-1] = -st[-1]
            elif op == NEGI: st[-1] = wrap(-st[-1])
            elif op == I2F: st[-1] = float(st[-1])
            elif op == F2I: st[-1] = V.f2i(st[-1])
            elif op == MATHC: st[-1] = maths[a](st[-1])
            elif op == POP: pop()
            elif op == ANDI: y = pop(); st[-1] &= y
            elif op == ORI: y = pop(); st[-1] |= y
            elif op == XORI: y = pop(); st[-1] ^= y
            elif op == SHLI: y = pop(); st[-1] = wrap(st[-1] << (y & 63))
            elif op == SHRI: y = pop(); st[-1] >>= y & 63
            elif op == INV: st[-1] = ~st[-1]
            elif op == FNREF: push(a)
            else: raise AssertionError(OPS[op])
