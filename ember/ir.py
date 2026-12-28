"""Step 6 of Ember: core -> intermediate representation in SSA form (every value is assigned once), its text form, and a small machine that runs it.
SSA is built directly while walking over the program, after Braun and others (2013): no dominators needed. MIT License."""
from __future__ import annotations

from . import values as V
from .bytecode import ARGC, VM
from .lower import RET, Core, kind

PURE = {"const", "constf", "str", "param", "add.i", "sub.i", "mul.i", "and.i", "or.i", "xor.i", "shl.i", "shr.i", "neg.i", "inv", "not", "add.f", "sub.f", "mul.f", "div.f", "neg.f", "i2f", "f2i", "bits", "unbits", "math", "fnref",
        *(f"{o}.{k}" for o in ("eq", "ne", "lt", "le", "gt", "ge") for k in "if")}
RT_PURE = {"streq", "strcmp", "str_i", "str_f", "str_b", "quote", "slen", "concat", "chr", "pow", "atan2", "map_len", "map_has"}                  # no effect that anybody could see
WRITES = {"push": ("len", "data", "elem"), "pop": ("len", "elem")}


class Ins:
    """One instruction, and at the same time the value that it calculates."""
    __slots__ = ("op", "args", "t", "imm", "block", "id", "users")
    n = 0

    def __init__(self, op, args=(), t=None, imm=None): Ins.n += 1; self.op, self.args, self.t, self.imm, self.block, self.id = op, list(args), t, imm, None, Ins.n


class Block:
    n = 0

    def __init__(self): Block.n += 1; self.id, self.phis, self.ins, self.term, self.preds, self.defs, self.sealed, self.open = Block.n, [], [], None, [], {}, False, {}

    def succs(self): return self.term[2] if self.term else []


class Fun:
    def __init__(self, name, params, ret): self.name, self.params, self.ret, self.blocks, self.line = name, params, ret, [], 0


class Builder:
    def __init__(self, core: Core, f):
        self.core, self.f = core, f
        self.fun = Fun(f.name, [f.slots[p] for p in f.params], f.ret); self.loops = []
        self.at = self.block(); self.seal(self.at)
        for i, p in enumerate(f.params): self.write(p, self.at, self.add("param", (), f.slots[p], i))
        self.stmts(f.body)
        if self.at and not self.at.term: self.at.term = ("ret", [], [])
        self.fun.blocks = order(self.fun.blocks[0]); clean(self.fun)

    # ------------------------------------------------------------ SSA on the fly
    def block(self): b = Block(); self.fun.blocks.append(b); return b
    def write(self, slot, b, v): b.defs[slot] = v

    def read(self, slot, b):
        """The value of a variable at the end of block b. If b doesn't know it, ask the predecessors; if they may disagree, a phi decides."""
        if slot in b.defs: return b.defs[slot]
        k = self.f.slots[slot]
        if not b.sealed: v = self.phi(b, k); b.open[slot] = v                                          # more predecessors may come: a phi without arguments for now
        elif len(b.preds) == 1: v = self.read(slot, b.preds[0])
        elif not b.preds: v = Ins("constf", (), "f", 0.0) if k == "f" else Ins("const", (), k, 0); v.block = b; b.ins.insert(0, v)     # never assigned on this path
        else: v = self.phi(b, k); self.write(slot, b, v); v.args = [self.read(slot, p) for p in b.preds]
        self.write(slot, b, v)
        return v

    def phi(self, b, k): v = Ins("phi", (), k); v.block = b; b.phis.append(v); return v

    def seal(self, b):
        """From now on b gets no more predecessors."""
        for slot, v in b.open.items(): v.args = [self.read(slot, p) for p in b.preds]
        b.open, b.sealed = {}, True

    def add(self, op, args=(), t=None, imm=None): v = Ins(op, args, t, imm); v.block = self.at; self.at.ins.append(v); return v

    def jump(self, to):
        if self.at and not self.at.term: self.at.term = ("jmp", [], [to]); to.preds.append(self.at)

    def branch(self, c, yes, no): self.at.term = ("br", [c], [yes, no]); yes.preds.append(self.at); no.preds.append(self.at)

    # ------------------------------------------------------------ statements
    def stmts(self, ss):
        for s in ss:
            if self.at is None: return                                                                # after return, break or continue nothing is reached
            self.stmt(s)

    def cond(self, c, yes, no):
        k = c[0]
        if k == "not": self.cond(c[1], no, yes)
        elif k in ("and", "or"):
            mid = self.block(); self.cond(c[1], *((mid, no) if k == "and" else (yes, mid))); self.seal(mid); self.at = mid; self.cond(c[2], yes, no)
        else: self.branch(self.expr(c), yes, no)

    def stmt(self, s):
        k = s[0]
        if k == "set": v = self.expr(s[2]); self.write(s[1], self.at, v)                              # first the value: it may end in another block
        elif k == "gset": self.add("gstore", [self.expr(s[2])], None, s[1])
        elif k == "do": self.expr(s[1])
        elif k == "if":
            a, b, end = self.block(), self.block(), self.block(); self.cond(s[1], a, b); self.seal(a); self.seal(b)
            self.at = a; self.stmts(s[2]); self.jump(end); self.at = b; self.stmts(s[3]); self.jump(end); self.seal(end); self.at = end if end.preds else None
        elif k == "loop":                                                                             # test before the loop and again at its end
            body, step, end = self.block(), self.block(), self.block()
            if s[1]: self.cond(s[1], body, end)
            else: self.jump(body)
            self.at = body; self.loops.append((end, step)); self.stmts(s[2]); self.loops.pop(); self.jump(step); self.seal(step)
            if step.preds:
                self.at = step; self.stmts(s[3])
                if s[1]: self.cond(s[1], body, end)
                else: self.jump(body)
            self.seal(body); self.seal(end); self.at = end if end.preds else None
        elif k in ("break", "continue"): self.jump(self.loops[-1][k == "continue"]); self.at = None
        elif k == "ret": v = [self.expr(s[1])] if s[1] else []; self.at.term = ("ret", v, []); self.at = None
        elif k == "setidx":
            l, i, v = self.expr(s[1]), self.expr(s[2]), self.expr(s[3]); self.check(l, i, s[4]); self.add("storex", [self.add("load", [l], "p", (16, "data")), i, v], None, "elem")
        elif k == "setfld": o, v = self.expr(s[1]), self.expr(s[3]); self.add("store", [o, v], None, (8 * s[2], "fld"))

    def check(self, l, i, line): n = self.add("load", [l], "i", (0, "len")); self.add("check", [i, n], None, line)

    # ------------------------------------------------------------ expressions
    def expr(self, e):
        k = e[0]; t = kind(e, self.f)
        if k == "int": return self.add("const", (), "i", e[1])
        if k == "float": return self.add("constf", (), "f", e[1])
        if k == "str": return self.add("str", (), "p", e[1])
        if k == "get": return self.read(e[1], self.at)
        if k == "gget": return self.add("gload", (), t, e[1])
        if k == "bin": a, b = self.expr(e[2]), self.expr(e[3]); return self.add(f"{e[1]}.{e[4]}", [a, b], t, e[5] if e[1] in ("div", "rem") and e[4] == "i" else None)
        if k == "neg": return self.add("neg." + e[2], [self.expr(e[1])], t)
        if k in ("not", "inv", "i2f", "f2i", "bits", "unbits"): return self.add(k, [self.expr(e[1])], t)
        if k == "math": return self.add("math", [self.expr(e[2])], "f", e[1])
        if k in ("and", "or"):
            a, b, end = self.block(), self.block(), self.block(); self.cond(e, a, b); self.seal(a); self.seal(b); v = self.phi(end, "i")
            for x, n in ((a, 1), (b, 0)): self.at = x; v.args.append(self.add("const", (), "i", n)); self.jump(end)
            self.seal(end); self.at = end; return v
        if k == "llen": return self.add("load", [self.expr(e[1])], "i", (0, "len"))
        if k == "idx": l, i = self.expr(e[1]), self.expr(e[2]); self.check(l, i, e[4]); return self.add("loadx", [self.add("load", [l], "p", (16, "data")), i], t, "elem")
        if k == "fld": return self.add("load", [self.expr(e[1])], t, (8 * e[2], "fld"))
        if k == "fnref": return self.add("fnref", (), "i", e[1])
        if k in ("new", "list"): return self.add(k, [self.expr(a) for a in e[1]], "p")
        if k == "calli": f = self.expr(e[1]); return self.add("calli", [f] + [self.expr(a) for a in e[2]], t)
        return self.add(k, [self.expr(a) for a in e[2]], t, e[1])                                       # call, rt


def order(entry: Block) -> list[Block]:
    """Reverse postorder: every block after its predecessors, except at loops."""
    out, seen, work = [], {entry}, [(entry, iter(entry.succs()))]
    while work:
        b, it = work[-1]
        for s in it:
            if s not in seen: seen.add(s); work.append((s, iter(s.succs()))); break
        else: out.append(b); work.pop()
    return out[::-1]


def clean(f: Fun):
    """Drop unreachable blocks, and phis that have only one real argument."""
    live = set(f.blocks)
    for b in f.blocks:
        keep = [i for i, p in enumerate(b.preds) if p in live]
        if len(keep) < len(b.preds):
            b.preds = [b.preds[i] for i in keep]
            for v in b.phis: v.args = [v.args[i] for i in keep]
    replace, again = {}, True
    def real(v):
        while v in replace: v = replace[v]
        return v
    while again:
        again = False
        for b in f.blocks:
            for v in b.phis[:]:
                vals = {real(a) for a in v.args} - {v}
                if len(vals) == 1: replace[v] = vals.pop(); b.phis.remove(v); again = True
    substitute(f, real)


def substitute(f, real):
    for b in f.blocks:
        for v in b.phis + b.ins: v.args = [real(a) for a in v.args]
        b.term = (b.term[0], [real(a) for a in b.term[1]], b.term[2])


def build(core: Core) -> dict[str, Fun]: return {n: Builder(core, f).fun for n, f in core.fns.items()}


def number(f: Fun):
    n = 0
    for i, b in enumerate(f.blocks):
        b.id = i
        for v in b.phis + b.ins: v.id = n; n += 1
    return n


def text(f: Fun, strings=()) -> str:
    number(f); o = [f"fn {f.name}({', '.join(f.params)})" + (f" -> {f.ret}" if f.ret else "")]
    for b in f.blocks:
        o.append(f"b{b.id}:" + (f"    ; from {', '.join(f'b{p.id}' for p in b.preds)}" if b.preds else ""))
        for v in b.phis + b.ins:
            a = ", ".join(f"v{x.id}" for x in v.args) if v.op != "phi" else ", ".join(f"b{p.id}: v{x.id}" for p, x in zip(b.preds, v.args))
            imm = "" if v.imm is None else repr(strings[v.imm]) if v.op == "str" and strings else "+{} {}".format(*v.imm) if isinstance(v.imm, tuple) else f"line {v.imm}" if v.op in ("check", "div.i", "rem.i") else str(v.imm)
            o.append("  " + (f"v{v.id} = " if v.t else "") + " ".join(x for x in (v.op, imm, a) if x))
        k, a, s = b.term; o.append("  " + (f"ret {' '.join(f'v{x.id}' for x in a)}".rstrip() if k == "ret" else f"jump b{s[0].id}" if k == "jmp" else f"if v{a[0].id} then b{s[0].id} else b{s[1].id}" if k == "br" else k))
    return "\n".join(o)


def run(core: Core, funs: dict, out=None, limit=None):
    """Runs the IR and counts the instructions: shows what an optimisation is worth. Objects are Python lists here."""
    import operator as O
    vm = VM(core, [None], out); glob = [0] * len(core.globals); count = [0]; w = V.wrap
    F = {"add": O.add, "sub": O.sub, "mul": O.mul, "and": O.and_, "or": O.or_, "xor": O.xor, "shl": lambda a, b: a << (b & 63), "shr": lambda a, b: a >> (b & 63)}
    C = {"eq": O.eq, "ne": O.ne, "lt": O.lt, "le": O.le, "gt": O.gt, "ge": O.ge}

    def one(v, x):
        op = v.op; a = [x[y] for y in v.args]
        if op in ("const", "constf", "fnref"): return v.imm
        if op == "str": return core.strings[v.imm]
        o, _, k = op.partition(".")
        if o in C: return int(C[o](a[0], a[1]))
        if o in F and k == "i": return w(F[o](a[0], a[1]))
        if op == "load": return len(a[0]) if v.imm[1] == "len" else a[0] if v.imm[1] == "data" else a[0][v.imm[0] // 8]
        if op == "loadx": return a[0][a[1]]
        if op == "check":
            if not 0 <= a[0] < a[1]: raise V.Panic(f"index {a[0]} is outside of a list with length {a[1]}", v.imm)
        elif op == "storex": a[0][a[1]] = a[2]
        elif op == "store": a[0][v.imm[0] // 8] = a[1]
        elif o in F: return F[o](a[0], a[1])
        elif op == "div.i": return V.div(a[0], a[1], v.imm)
        elif op == "rem.i": return V.rem(a[0], a[1], v.imm)
        elif op == "div.f": return V.fdiv(a[0], a[1])
        elif op == "neg.i": return w(-a[0])
        elif op == "neg.f": return -a[0]
        elif op == "not": return 1 - a[0]
        elif op == "inv": return ~a[0]
        elif op == "i2f": return float(a[0])
        elif op == "f2i": return V.f2i(a[0])
        elif op in ("bits", "unbits"): return a[0]
        elif op == "math": return V.MATH[v.imm](a[0])
        elif op in ("new", "list"): return a
        elif op == "gload": return glob[v.imm]
        elif op == "gstore": glob[v.imm] = a[0]
        elif op == "call": return call(funs[v.imm], a)
        elif op == "calli": return call(funs[a[0][0]], a)
        elif op == "rt": return getattr(vm, "r_" + v.imm)(*a[:ARGC[v.imm]])
        else: raise AssertionError(op)

    def call(f, args):
        x, b, prev = {}, f.blocks[0], None
        while True:
            if b.phis: i = b.preds.index(prev); new = [x[v.args[i]] for v in b.phis]; x.update(zip(b.phis, new))
            for v in b.ins:
                if v.op == "param": x[v] = args[v.imm]
                else: count[0] += v.op not in ("const", "constf"); x[v] = one(v, x)
            k, a, s = b.term; count[0] += 1; prev = b
            if limit and count[0] > limit: raise V.Panic(f"stopped after {limit} steps")
            if k == "ret": return x[a[0]] if a else None
            b = s[0] if k == "jmp" or x[a[0]] else s[1]
    call(funs["main$"], [])
    return count[0]
