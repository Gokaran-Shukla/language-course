"""Step 7 of Ember: makes the intermediate representation faster without changing what it does. Every pass is short and does one thing. MIT License."""
from __future__ import annotations

import math

from . import values as V
from .ir import PURE, RT_PURE, WRITES, Block, Fun, Ins, clean, order, substitute

COMMUTE = {"add.i", "mul.i", "and.i", "or.i", "xor.i", "add.f", "mul.f", "eq.i", "ne.i", "eq.f", "ne.f"}
FOLD = {"add": lambda a, b: a + b, "sub": lambda a, b: a - b, "mul": lambda a, b: a * b, "and": lambda a, b: a & b, "or": lambda a, b: a | b, "xor": lambda a, b: a ^ b, "shl": lambda a, b: a << (b & 63), "shr": lambda a, b: a >> (b & 63),
        "eq": lambda a, b: int(a == b), "ne": lambda a, b: int(a != b), "lt": lambda a, b: int(a < b), "le": lambda a, b: int(a <= b), "gt": lambda a, b: int(a > b), "ge": lambda a, b: int(a >= b)}
OPPOSITE = {"eq": "ne", "ne": "eq", "lt": "ge", "ge": "lt", "gt": "le", "le": "gt"}


def replacer():
    m = {}
    def real(v):
        while v in m: v = m[v]
        return v
    return m, real


def fold(f: Fun) -> bool:
    """Calculate what's known; replace x + 0, x * 1 and the like; decide branches whose condition is known."""
    m, real = replacer(); changed = False
    for b in f.blocks:
        for v in b.ins:
            v.args = a = [real(x) for x in v.args]; o, _, k = v.op.partition("."); new = None
            c = [x.imm if x.op in ("const", "constf") else None for x in a]
            def const(x): v.op, v.args, v.imm = ("constf" if v.t == "f" else "const"), [], x
            if v.op in PURE and a and None not in c and len(c) == len(a) and v.op not in ("bits", "unbits"):
                if o in FOLD: r = FOLD[o](*c); const(V.wrap(r) if v.t == "i" else r)
                elif v.op == "div.f": const(V.fdiv(*c))
                elif v.op == "neg.i": const(V.wrap(-c[0]))
                elif v.op == "neg.f": const(-c[0])
                elif v.op == "not": const(1 - c[0])
                elif v.op == "inv": const(~c[0])
                elif v.op == "i2f": const(float(c[0]))
                elif v.op == "f2i": const(V.f2i(c[0]))
                elif v.op == "math": const(V.MATH[v.imm](c[0]))
                changed = True; continue
            if v.op in COMMUTE and c[0] is not None: a.reverse(); c.reverse()
            if k == "i" and len(a) == 2:
                x, n = a[0], c[1]
                if n == 0 and o in ("add", "sub", "or", "xor", "shl", "shr"): new = x
                elif n == 1 and o in ("mul", "div"): new = x
                elif n == 0 and o in ("mul", "and"): const(0); changed = True
                elif o in ("mul", "div", "rem") and n is not None and n > 1 and n & (n - 1) == 0 and o == "mul": s = Ins("const", (), "i", n.bit_length() - 1); s.block = b; b.ins.insert(b.ins.index(v), s); v.op, v.args = "shl.i", [x, s]; changed = True
                elif o in ("sub", "xor") and a[0] is a[1]: const(0); changed = True
                elif o == "add" and n is not None and x.op == "add.i" and x.args[1].op == "const":           # (y + 1) + 2 -> y + 3
                    s = Ins("const", (), "i", V.wrap(n + x.args[1].imm)); s.block = b; b.ins.insert(b.ins.index(v), s); v.args = [x.args[0], s]; changed = True
            elif k == "f" and len(a) == 2 and c[1] == 1.0 and o in ("mul", "div"): new = a[0]                 # x + 0.0 must stay: -0.0 + 0.0 is 0.0
            elif v.op == "not" and a[0].op == "not": new = a[0].args[0] if a[0].args[0].op.partition(".")[0] in OPPOSITE else None
            elif v.op == "not" and a[0].op[-2:] == ".i" and a[0].op[:-2] in OPPOSITE: v.op, v.args = OPPOSITE[a[0].op[:-2]] + ".i", list(a[0].args); changed = True
            elif v.op == "bits" and a[0].op == "unbits" or v.op == "unbits" and a[0].op == "bits": new = a[0].args[0]
            elif v.op == "load" and a[0].op == "list" and v.imm[1] == "len" and False: pass
            if new: m[v] = new; changed = True
        k, a, s = b.term; a = [real(x) for x in a]
        if k == "br":
            c = a[0]
            if c.op == "not": k, a, s = "br", [c.args[0]], [s[1], s[0]]; changed = True
            elif c.op == "ne.i" and c.args[1].op == "const" and c.args[1].imm == 0: a = [c.args[0]]; changed = True
            if a[0].op == "const" or s[0] is s[1]:
                yes, no = (s[0], s[1]) if a[0].op != "const" or a[0].imm else (s[1], s[0]); i = len(no.preds) - 1 - no.preds[::-1].index(b)
                del no.preds[i]
                for p in no.phis: del p.args[i]
                k, a, s = "jmp", [], [yes]; changed = True
        b.term = (k, a, s)
    for b in f.blocks: b.ins = [v for v in b.ins if v not in m]
    substitute(f, real); f.blocks = order(f.blocks[0]); clean(f)
    return changed


def merge(f: Fun):
    """A block with one successor that has only this predecessor: make one of both."""
    for b in f.blocks:
        while b.term and b.term[0] == "jmp" and (n := b.term[2][0]) is not b and len(n.preds) == 1 and n is not f.blocks[0]:
            for v in n.ins: v.block = b
            b.ins += n.ins; b.term = n.term; n.term = None
            for s in b.succs(): s.preds = [b if p is n else p for p in s.preds]
    f.blocks = order(f.blocks[0])


def dominators(f: Fun) -> dict:
    """The immediate dominator of every block (Cooper, Harvey and Kennedy)."""
    num = {b: i for i, b in enumerate(f.blocks)}; idom = {f.blocks[0]: f.blocks[0]}; changed = True
    def meet(a, b):
        while a is not b:
            while num[a] > num[b]: a = idom[a]
            while num[b] > num[a]: b = idom[b]
        return a
    while changed:
        changed = False
        for b in f.blocks[1:]:
            new = None
            for p in b.preds:
                if p in idom: new = p if new is None else meet(new, p)
            if idom.get(b) is not new: idom[b] = new; changed = True
    return idom


def effects(v) -> tuple | None:
    """Which kinds of memory does this instruction write? None: possibly all."""
    if v.op == "store": return (v.imm[1],)
    if v.op == "storex": return ("elem",)
    if v.op == "gstore": return ("g",)
    if v.op in ("call", "calli"): return None
    if v.op == "rt" and v.imm[0] == "_": return None                      # another thread may have changed anything in the meantime
    if v.op == "rt": return () if v.imm in RT_PURE or not v.imm.startswith("map_") and v.imm not in WRITES else WRITES.get(v.imm, ())
    return ()


def share(f: Fun):
    """Value numbering: what a dominating block has already calculated isn't calculated again. Loads are shared as long as nobody writes."""
    idom = dominators(f); kids = {b: [] for b in f.blocks}
    for b, d in idom.items():
        if b is not d: kids[d].append(b)
    m, real = replacer()
    work = [(f.blocks[0], {}, {})]
    while work:
        b, known, mem = work.pop(); known = dict(known)
        mem = dict(mem) if len(b.preds) == 1 and idom[b] is b.preds[0] else {}
        keep = []
        for v in b.ins:
            v.args = [real(a) for a in v.args]
            if v.op in PURE and v.op != "param" or v.op == "check" or v.op in ("div.i", "rem.i"):
                key = (v.op, repr(v.imm) if v.op not in ("check", "div.i", "rem.i") else 0, *(id(a) for a in v.args)); o = known.setdefault(key, v)
                if o is not v: m[v] = o; continue
            elif v.op in ("load", "loadx", "gload"):
                c = v.imm[1] if v.op == "load" else "elem" if v.op == "loadx" else "g"; key = (c, v.imm, v.t, *(id(a) for a in v.args)); o = mem.setdefault(key, v)
                if o is not v: m[v] = o; continue
            else:
                e = effects(v)
                if e is None: mem = {}
                elif e: mem = {k: x for k, x in mem.items() if k[0] not in e}
                if v.op == "store": mem[(v.imm[1], v.imm, v.args[1].t, id(v.args[0]))] = v.args[1]                  # a load after this store gets the stored value
                elif v.op == "storex": mem[("elem", "elem", v.args[2].t, id(v.args[0]), id(v.args[1]))] = v.args[2]
            keep.append(v)
        b.ins = keep
        for k in kids[b]: work.append((k, known, mem))
    substitute(f, real)


def loops(f: Fun):
    """All natural loops: (head, set of blocks), inner ones first."""
    idom = dominators(f); out = {}
    def dom(a, b):
        while b is not idom[b] and a is not b: b = idom[b]
        return a is b
    for b in f.blocks:
        for s in b.succs():
            if dom(s, b):
                body = out.setdefault(s, {s}); work = [b]
                while work:
                    x = work.pop()
                    if x not in body: body.add(x); work += x.preds
    return sorted(out.items(), key=lambda x: len(x[1])), dom


def hoist(f: Fun):
    """What stays the same in every round of a loop moves in front of it."""
    for head, body in loops(f)[0]:
        outside = [p for p in head.preds if p not in body]
        if not outside: continue
        if len(outside) == 1 and outside[0].term[0] == "jmp": pre = outside[0]
        else:
            pre = Block(); pre.term = ("jmp", [], [head]); pre.preds = outside; inside = [p for p in head.preds if p in body]
            for v in head.phis:
                old = [a for a, p in zip(v.args, head.preds) if p in outside]; back = [a for a, p in zip(v.args, head.preds) if p in body]
                if len(old) > 1: n = Ins("phi", old, v.t); n.block = pre; pre.phis.append(n); old = [n]
                v.args = old + back
            head.preds = [pre] + inside
            for p in outside: p.term = (p.term[0], p.term[1], [pre if s is head else s for s in p.term[2]])
        written, all_ = set(), False
        for b in body:
            for v in b.ins:
                e = effects(v)
                if e is None: all_ = True
                else: written |= set(e)
        again = True
        while again:
            again = False
            for b in [x for x in f.blocks if x in body]:
                for v in b.ins[:]:
                    if any(a.block in body for a in v.args): continue
                    c = v.imm[1] if v.op == "load" else "g" if v.op == "gload" else None
                    if (v.op in PURE and v.op != "param") or (c in ("len", "data", "fld", "g") and not all_ and c not in written): b.ins.remove(v); pre.ins.append(v); v.block = pre; again = True
        f.blocks = order(f.blocks[0])


def bounds(f: Fun):
    """for i in 0..len(xs) { xs[i] }: the loop already asks whether i < len(xs), so the check inside is superfluous."""
    _, dom = loops(f)
    def natural(v, depth=4):                                                                       # never negative?
        if v.op == "const": return v.imm >= 0
        if v.op == "load" and v.imm[1] == "len": return True
        if v.op == "phi" and depth: return all(a.op == "add.i" and a.args[0] is v and a.args[1].op == "const" and a.args[1].imm > 0 or a is not v and a.op != "phi" and natural(a, depth - 1) for a in v.args)
        if v.op == "add.i" and depth: return all(natural(a, depth - 1) for a in v.args)
        return False
    facts = []
    for b in f.blocks:
        if b.term[0] == "br" and b.term[1][0].op == "lt.i" and b.term[2][0] is not b.term[2][1]: facts.append((b.term[1][0].args, b.term[2][0], b))
    for b in f.blocks:
        for v in b.ins[:]:
            if v.op != "check": continue
            i, n = v.args
            def known(x, at):                                                                       # is x < n certain in block at?
                for (p, q), to, frm in facts:
                    if p is x and q is n and to.preds == [frm] and dom(to, at): return True
                return False
            ok = known(i, b)
            if not ok and i.op == "phi" and dom(i.block, b):                                          # a loop with its test at the end: every way in has asked
                h = i.block; ok = all(any(q is n and p is a and frm is pr and to is h for (p, q), to, frm in facts) or (a.op == "const" and n.op == "const" and a.imm < n.imm) or any(q is n and p is a and to.preds == [frm] and dom(to, pr) for (p, q), to, frm in facts) for a, pr in zip(i.args, h.preds))
            if ok and natural(i): b.ins.remove(v)


def drop(f: Fun):
    """Remove everything whose result nobody uses."""
    used, work = set(), []
    def keep(v): return v.op in ("store", "storex", "gstore", "check", "call", "calli", "div.i", "rem.i") and not (v.op in ("div.i", "rem.i") and v.args[1].op == "const" and v.args[1].imm) or v.op == "rt" and v.imm not in RT_PURE
    for b in f.blocks: work += [v for v in b.ins if keep(v)] + b.term[1]
    while work:
        v = work.pop()
        if v not in used: used.add(v); work += v.args
    for b in f.blocks: b.ins = [v for v in b.ins if v in used]; b.phis = [v for v in b.phis if v in used]


def size(f): return sum(len(b.ins) + len(b.phis) for b in f.blocks)


def inline(funs: dict, limit=40) -> bool:
    """Put the body of small functions in the place of their calls. A call through a lambda that's visible becomes an ordinary call first."""
    calls = {n: {v.imm for b in f.blocks for v in b.ins if v.op == "call"} for n, f in funs.items()}
    small = {n for n, f in funs.items() if size(f) <= limit and n not in calls[n] and not any(n in calls.get(c, ()) for c in calls[n])}
    done = False
    for f in funs.values():
        grown = 0
        for b in list(f.blocks):
            i = 0
            while i < len(b.ins):
                v = b.ins[i]; i += 1
                if v.op == "calli" and v.args[0].op == "new" and v.args[0].args[0].op == "fnref": v.op, v.imm = "call", v.args[0].args[0].imm; done = True
                if v.op == "call" and v.imm in small and v.imm != f.name and grown < 1500: grown += size(funs[v.imm]); b = insert(f, b, i - 1, v, funs[v.imm]); i = 0; done = True
        f.blocks = order(f.blocks[0]); clean(f)
    return done


def insert(f, b, i, call, g):
    """Cut block b at the call, copy the blocks of g in between, and lead every return to the rest."""
    rest = Block(); rest.ins, b.ins = b.ins[i + 1:], b.ins[:i]; rest.term = b.term
    for v in rest.ins: v.block = rest
    for s in set(rest.succs()): s.preds = [rest if p is b else p for p in s.preds]
    new, val = {x: Block() for x in g.blocks}, {}
    for x in g.blocks:
        for v in x.phis + x.ins:
            if v.op == "param": val[v] = call.args[v.imm]
            else: n = Ins(v.op, (), v.t, v.imm); n.block = new[x]; val[v] = n
    result = Ins("phi", (), call.t) if call.t else None
    for x, n in new.items():
        n.phis = [val[v] for v in x.phis]; n.ins = [val[v] for v in x.ins if v.op != "param"]; n.preds = [new[p] for p in x.preds]
        for v in x.phis + x.ins:
            if v.op != "param": val[v].args = [val[a] for a in v.args]
        k, a, s = x.term
        if k == "ret":
            n.term = ("jmp", [], [rest]); rest.preds.append(n)
            if result: result.args.append(val[a[0]])
        else: n.term = (k, [val[y] for y in a], [new[y] for y in s])
    b.term = ("jmp", [], [new[g.blocks[0]]]); new[g.blocks[0]].preds.append(b)
    if result: result.block = rest; rest.phis.append(result)
    f.blocks += [*new.values(), rest]
    if result: substitute(f, lambda v: result if v is call else v)
    return rest


def forward(f: Fun):
    """A field of a closure that was made right here is known: closures never change."""
    m, real = replacer()
    for b in f.blocks:
        for v in b.ins:
            if v.op == "load" and v.imm[1] == "fld" and v.args[0].op == "new" and v.args[0].args and v.args[0].args[0].op == "fnref": m[v] = v.args[0].args[v.imm[0] // 8]
    if m:
        for b in f.blocks: b.ins = [v for v in b.ins if v not in m]
        substitute(f, real)


def split(f: Fun) -> bool:
    """Scalar replacement. A record that never leaves this function needs no memory: each of its fields becomes a value of its own.
    That holds for whole families too: records that are joined by phis, as with a complex number that is summed up in a loop."""
    family = {v for b in f.blocks for v in b.ins if v.op == "new" and v.args and v.args[0].op != "fnref"} | {v for b in f.blocks for v in b.phis if v.t == "p"}
    shape = {v: tuple(a.t for a in v.args) for v in family if v.op == "new"}
    out = set()                                                           # values that escape: somebody else sees the address
    for b in f.blocks:
        for v in b.ins: out |= {a for i, a in enumerate(v.args) if a in family and not (v.op == "load" and v.imm[1] == "fld")}
        out |= {a for a in b.term[1] if a in family}
    again = True
    while again:                                                          # what is joined with an escaping record escapes too
        again = False
        for b in f.blocks:
            for v in b.ins:                                               # reading a field that isn't there happens in branches that never run: leave those alone
                if v.op == "load" and (a := v.args[0]) in shape and a not in out and (v.imm[0] // 8 >= len(shape[a]) or shape[a][v.imm[0] // 8] != v.t): out.add(a); again = True
            for p in b.phis:
                if p not in family:
                    new = {a for a in p.args if a in family} - out
                else:
                    known = {shape[a] for a in p.args if a in shape}
                    if len(known) == 1 and p not in shape: shape[p] = known.pop(); again = True
                    bad = p in out or any(a not in family or a in out for a in p.args) or len(known) > 1 or (p in shape and any(a in shape and shape[a] != shape[p] for a in p.args))
                    new = ({p} | {a for a in p.args if a in family}) - out if bad else set()
                if new: out |= new; again = True
    family = {v for v in family if v not in out and v in shape}
    if not family: return False
    part = {v: list(v.args) for v in family if v.op == "new"}
    for b in f.blocks:
        for p in b.phis:
            if p in family:
                part[p] = [Ins("phi", (), t) for t in shape[p]]
                for q in part[p]: q.block = b
    m, real = replacer()
    for b in f.blocks:
        for p in [p for p in b.phis if p in family]:
            for i, q in enumerate(part[p]): q.args = [part[a][i] for a in p.args]
        b.phis = [q for p in b.phis for q in (part[p] if p in family else [p])]
        for v in b.ins:
            if v.op == "load" and v.args[0] in family: m[v] = part[v.args[0]][v.imm[0] // 8]
        b.ins = [v for v in b.ins if v not in m and v not in family]
    substitute(f, real); clean(f); return True


def needed(funs):
    seen, work = set(), ["main$"]
    while work:
        n = work.pop()
        if n not in seen: seen.add(n); work += [v.imm for b in funs[n].blocks for v in b.ins if v.op in ("call", "fnref")]
    return {n: f for n, f in funs.items() if n in seen}


PASSES = {"fold": fold, "share": share, "hoist": hoist, "bounds": bounds, "drop": drop, "merge": merge, "forward": forward, "split": split}


def optimise(funs: dict, level=2, passes=None) -> dict:
    def polish(f):
        for _ in range(3):
            for p in ("fold", "forward", "share", "drop", "merge"):
                if passes is None or p in passes: PASSES[p](f)
    if level == 0: return funs
    for f in funs.values(): polish(f)
    if level > 1 and (passes is None or "inline" in passes):
        for _ in range(4):
            if not inline(funs): break
            funs = needed(funs)
            for f in funs.values(): polish(f)
    if level > 1 and (passes is None or "split" in passes):
        for f in funs.values():
            while split(f): polish(f)
    for f in funs.values():
        for p in ("hoist", "share", "bounds", "fold", "drop", "merge"):
            if passes is None or p in passes: PASSES[p](f)
    return funs
