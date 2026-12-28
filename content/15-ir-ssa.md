---
title: "Intermediate Code and SSA"
part: Part VI · Optimisation
focus: ★★ Core
time: 6 h
summary: Before a compiler can improve a program, it must bring it into a form in which one can see who uses which value. Basic blocks and the control flow graph, and then the best idea of the last forty years - each variable gets its value exactly once. What phi means, how to build this form directly from the tree, and how to leave it again. Project - an SSA builder with an interpreter and a checker.
---

## 15.1 Blocks and arrows

Trees show the structure of the text; for optimising we need the structure of the *run*. Cut the program into **basic blocks**: pieces that are always executed from beginning to end, with a jump only at the end. The arrows between them form the **control flow graph** (CFG).

```text
s = 0                              b0: s = 0
i = 1                                  i = 1  ──────┐
while i <= n {          →          b1: if i <= n ───┼──→ b3: return s
    s = s + i                                 │     ↑
    i = i + 1                      b2: s = s + i    │
}                                      i = i + 1 ───┘
return s
```

## 15.2 The trouble with variables

`x = 1; y = x + 2; x = 5; z = x + 2`: are the two `x + 2` the same? No, since x was changed in between. Every question of an optimiser would have to look for changes first.

**SSA** (*static single assignment*): each name is assigned at *one* place only. Every change makes a new name:

```text
x1 = 1;  y1 = x1 + 2;  x2 = 5;  z1 = x2 + 2
```

Now the answer is seen at once: `x1 + 2` and `x2 + 2` are different texts. And: *a name is the same as its definition*. Whoever has `z1`, has its calculation.

**What about branches?** After `if c { x = 1 } else { x = 2 }` there are two candidates. A **phi** joins them: `x3 = φ(from then: x1, from else: x2)`: "take the value that belongs to the way by which we came".

```text
b1:  i2 = φ(b0: 1,  b2: i3)          ← the first time 1, then the value of the last round
     s2 = φ(b0: 0,  b2: s3)
     if i2 <= n goto b2 else b3
b2:  s3 = s2 + i2
     i3 = i2 + 1
     goto b1
```

All phis of a block happen **at the same time**, before everything else.

:::quiz single
Why is there a phi for `i` at the head of the loop, but none for `n`?
- [x] i has two different definitions that reach the head (the start and the end of the last round), n only one
- [ ] n is a parameter, and parameters never have a phi
- [ ] Because i is a whole number
- [ ] Every loop has exactly one phi
> A phi is needed exactly where several different definitions of a variable meet.
:::

## 15.3 Building SSA

The classic method (Cytron and others, 1991) computes "dominance frontiers". There's a simpler one that works directly while walking over the tree (Braun and others, 2013); Ember uses it ([ir.py](https://github.com/Gokaran-Shukla/language-course/blob/main/ember/ir.py)):

- `write(variable, block, value)`: remember in the block.
- `read(variable, block)`:
  - known in this block: done;
  - one predecessor: ask it;
  - several: put in an (empty) phi, remember it, *then* ask all predecessors, and fill it;
  - not all predecessors known yet (the head of a loop, before its body is processed): put in an empty phi and fill it when the block is **sealed**.
- A phi whose operands are all the same value (or itself) is superfluous: replace it.

:::exercise Read and write
Blocks are objects of the class `Block` with `preds` (list), `defs` (dictionary), `phis` (list). A phi is an object `Phi` with `args`. All predecessors are known. Write `read(var, block)`: returns the value; a new phi is only made with two or more predecessors and removed again if all its operands are the same (apart from itself). In a block without predecessors an unknown variable has the value `"undefined"`.

```python starter
def read(var, block):
    if var in block.defs: return block.defs[var]
    if block.preds: return read(var, block.preds[0])
    return "undefined"
```

```python solution
def read(var, block):
    if var in block.defs: return block.defs[var]
    if not block.preds: v = "undefined"
    elif len(block.preds) == 1: v = read(var, block.preds[0])
    else:
        p = Phi(); block.phis.append(p); block.defs[var] = p        # first remember: that breaks the circle
        p.args = [read(var, b) for b in block.preds]
        others = [a for a in dict.fromkeys(p.args) if a is not p]
        v = p
        if len(others) == 1:
            v = others[0]; block.phis.remove(p)
    block.defs[var] = v
    return v
```

```python tests
class Block:
    def __init__(self, *preds, **defs): self.preds, self.defs, self.phis = list(preds), defs, []
class Phi:
    def __init__(self): self.args = []
top = Block(x="x1", y="y1"); a = Block(top, x="x2"); b = Block(top); end = Block(a, b)
v = read("x", end)
check(isinstance(v, Phi) and v.args == ["x2", "x1"] and end.phis == [v], "two definitions meet: a phi")
check(read("y", end) == "y1" and len(end.phis) == 1, "the same value from both sides: no phi")
check(read("x", end) is v and len(end.phis) == 1, "asking twice makes only one phi")
start = Block(i="i1", n="n1"); head = Block(start); body = Block(head, i="i3"); head.preds.append(body)
v = read("i", head)
check(isinstance(v, Phi) and v.args == ["i1", "i3"], "a loop")
check(read("n", body) == "n1" and len(head.phis) == 1, "a variable that the loop doesn't change")
check(read("zz", head) == "undefined", "never written")
```

**Line by line.** The order is what matters: *first* put the phi into `defs`, then ask the predecessors. In a loop the question comes back to the same block and finds the phi: without this, endless recursion. For n the phi has the operands [n1, itself]: superfluous. (A removed phi may already have been used by others; in the full version one replaces it there: see the project.)
:::

## 15.4 A story from practice

The first version of Ember's builder contained the line

```python norun
self.write(slot, self.at, self.expr(value))        # wrong!
```

It passed all tests. Then random programs (Module 23) found one that calculated a wrong number. Python evaluates the arguments from left to right: `self.at`, the current block, was read *before* `self.expr` ran; but if the expression itself contains an `if`, the current block is a different one afterwards. The variable was written into the wrong block. The remedy: calculate the value first, then write.

Two lessons: the order of evaluation matters in the compiler's own code as well; and your tests only find mistakes that you can imagine.

## 15.5 Dominance

Block a **dominates** b if every way from the start to b leads through a. In SSA every definition dominates its uses (for a phi: the end of the matching predecessor). This is *the* rule with which one checks an SSA program. Dominators also tell where a loop is: an arrow back to a block that dominates its origin.

:::exercise Dominators
Write `dominators(succ, start)`: `succ` maps each block to its successors. Returns a dictionary block → set of all its dominators (including itself), only for reachable blocks. Also `loops(succ, start)`: the set of the heads of loops, i.e. targets of arrows that lead back to a dominator.

```python starter
def dominators(succ, start):
    return {b: {b} for b in succ}

def loops(succ, start):
    return set()
```

```python solution
def dominators(succ, start):
    order, work = [], [start]
    while work:
        b = work.pop()
        if b in order: continue
        order.append(b); work += succ[b]
    preds = {b: [p for p in order if b in succ[p]] for b in order}
    dom = {b: set(order) for b in order}; dom[start] = {start}
    changed = True
    while changed:
        changed = False
        for b in order:
            if b == start: continue
            new = {b} | set.intersection(*(dom[p] for p in preds[b]))
            if new != dom[b]: dom[b] = new; changed = True
    return dom

def loops(succ, start):
    dom = dominators(succ, start)
    return {t for b in dom for t in succ[b] if t in dom[b]}
```

```python tests
g = {0: [1], 1: [2, 5], 2: [3, 4], 3: [4], 4: [1], 5: [], 9: [1]}
d = dominators(g, 0)
check(d[4] == {0, 1, 2, 4}, "to 4 one gets through 0, 1, 2, but not necessarily through 3")
check(9 not in d, "block 9 can't be reached")
check(loops(g, 0) == {1}, "one loop, its head is block 1")
check(loops({0: [1], 1: [1, 2], 2: [3], 3: [2, 4], 4: []}, 0) == {1, 2}, "a loop of a single block, and another")
check(dominators({0: [1, 2], 1: [3], 2: [3], 3: []}, 0)[3] == {0, 3}, "after an if neither branch dominates")
```

**Line by line.** Begin with "everything dominates everything" and take away what's contradicted: a block is dominated by itself and by what dominates *all* its predecessors. Again a fixed point, this time from above. Ember uses a faster version (Cooper, Harvey, Kennedy) that stores only the *immediate* dominator.
:::

## 15.6 Leaving SSA

No machine has a phi instruction. At the end it becomes copies in the predecessors: at the end of b2 `i := i3; s := s3`. Caution, two traps:

- **At the same time**: `a = φ(…, b); b = φ(…, a)` is a swap. Copying one after the other would destroy a value: a helper variable is needed.
- **Critical edges**: if the predecessor has several successors *and* the target several predecessors, there's no right place for the copy: insert an empty block.

:::quiz multi
What makes SSA so practical?
- [x] For each use the definition is known at once
- [x] Two calculations with the same operands have the same value
- [ ] Programs become shorter
- [x] Values that nobody uses can be recognised immediately
> LLVM, GCC, V8, Go, the Java HotSpot compiler: they all use it.
:::

## Challenge questions

1. **Variables in memory.** What about `xs[i] = 5`? Is a list element also a variable with single assignment?

:::answer Answer
No. Memory stays changeable; only local variables become SSA values. For memory one must ask: could this write have changed the place that I want to read? (alias analysis). Ember divides into classes: fields of records, elements of lists, lengths; and a list element can never be a record field; writes of floats don't touch ints. LLVM has "MemorySSA": the state of the memory as a whole gets a version number, so that loads can also be handled as values. And local variables whose address is taken (in C: `&x`) can't become SSA at first; Ember has no `&`, therefore *all* its local variables are SSA. Such things decide how well a language can be optimised.
:::

2. **How many phis?** Give a program with n variables and m branches in which the simple rule "a phi for each variable at each junction" makes n·m phis, although hardly any are needed. What do builders do about it?

:::answer Answer
n variables at the top, then m small `if`s that each change only one of them. Needed: m phis; the simple rule: n·m. The classic method puts phis only into the *dominance frontier* of the blocks that change a variable: just where its power ends; that's the minimal form. "Pruned" SSA leaves out those whose result nobody uses. Braun's method makes a phi only when somebody *reads* (so it's pruned automatically) and removes the trivial ones (so it's minimal for normal programs). That's why it's so pleasant for a compiler of your own.
:::

## Plan your project: an SSA builder

From a small language with `while`, `if` and assignments to SSA; with an interpreter for SSA, a checker, and a way back to ordinary code.

**What to build.** (1) The builder after Braun with sealing. (2) A printer. (3) A verifier: every operand is defined, and its definition dominates the use. (4) An interpreter with simultaneous phis. (5) The translation out of SSA. (6) A comparison on random programs.

**Milestones.** Collatz and gcd (with its swap) work; 300 random programs give the same result in three ways.

:::answer Full solution with line-by-line explanation
```python
import random

class Val:
    n = 0
    def __init__(self, op, args=(), block=None): Val.n += 1; self.op, self.args, self.block, self.id = op, list(args), block, Val.n
    def __repr__(self): return f"v{self.id}"
class Block:
    n = 0
    def __init__(self): Block.n += 1; self.id, self.preds, self.phis, self.ins, self.end, self.defs, self.open, self.sealed = Block.n, [], [], [], None, {}, {}, False

class Builder:
    """Statements: ("set", x, e) ("if", e, a, b) ("while", e, body) ("return", e); expressions: number, name, (op, a, b)"""
    def __init__(self, params, body):
        Val.n = Block.n = 0; self.blocks = []; self.at = self.block(); self.at.sealed = True; self.params = []
        for p in params: v = self.add("param"); self.params.append(v); self.at.defs[p] = v
        self.stmts(body)
        if self.at and not self.at.end: self.at.end = ("return", [self.add(0)])
        self.clean()
    def block(self): b = Block(); self.blocks.append(b); return b
    def add(self, op, args=()): v = Val(op, args, self.at); self.at.ins.append(v); return v
    def jump(self, to): self.at.end = ("goto", [], to); to.preds.append(self.at)
    def branch(self, c, a, b): self.at.end = ("if", [c], a, b); a.preds.append(self.at); b.preds.append(self.at)
    def read(self, x, b):
        if x in b.defs: return b.defs[x]
        if not b.sealed: v = b.open[x] = Val("phi", (), b); b.phis.append(v)          # the loop isn't finished: fill it later
        elif len(b.preds) == 1: v = self.read(x, b.preds[0])
        elif not b.preds: raise NameError(f"{x} has no value")
        else: v = b.defs[x] = Val("phi", (), b); b.phis.append(v); v.args = [self.read(x, p) for p in b.preds]
        b.defs[x] = v; return v
    def seal(self, b):
        b.sealed = True
        for x, v in b.open.items(): v.args = [self.read(x, p) for p in b.preds]
    def expr(self, e):
        if isinstance(e, int): return self.add(e)
        if isinstance(e, str): return self.read(e, self.at)
        a = self.expr(e[1]); return self.add(e[0], [a, self.expr(e[2])])
    def stmts(self, ss):
        for s in ss:
            if self.at.end: return
            if s[0] == "set": v = self.expr(s[2]); self.at.defs[s[1]] = v
            elif s[0] == "return": self.at.end = ("return", [self.expr(s[1])])
            elif s[0] == "if":
                a, b, end = self.block(), self.block(), self.block(); self.branch(self.expr(s[1]), a, b)
                for blk, code in ((a, s[2]), (b, s[3])):
                    self.seal(blk); self.at = blk; self.stmts(code)
                    if not self.at.end: self.jump(end)
                self.seal(end); self.at = end
                if not end.preds: end.end = ("dead", [])
            else:
                head, body, end = self.block(), self.block(), self.block(); self.jump(head); self.at = head
                self.branch(self.expr(s[1]), body, end); self.seal(body); self.at = body; self.stmts(s[2])
                if not self.at.end: self.jump(head)
                self.seal(head); self.seal(end); self.at = end
    def clean(self):
        """Remove phis that only repeat one value; and blocks that nobody reaches."""
        self.blocks = [b for b in self.blocks if b.preds or b is self.blocks[0]]; new = {}
        def real(v):
            while v in new: v = new[v]
            return v
        again = True
        while again:
            again = False
            for b in self.blocks:
                for p in list(b.phis):
                    others = {real(a) for a in p.args} - {p}
                    if len(others) == 1: new[p] = others.pop(); b.phis.remove(p); again = True
        for b in self.blocks:
            for v in b.phis + b.ins: v.args = [real(a) for a in v.args]
            b.end = (b.end[0], [real(a) for a in b.end[1]]) + b.end[2:]

def show(f):
    out = []
    for b in f.blocks:
        out.append(f"b{b.id}:")
        for p in b.phis: out.append(f"  {p} = phi " + ", ".join(f"b{q.id}: {a}" for q, a in zip(b.preds, p.args)))
        for v in b.ins: out.append(f"  {v} = {v.op} " + ", ".join(map(str, v.args)))
        k, a, *to = b.end; out.append(f"  {k} {', '.join(map(str, a))} " + " ".join(f"b{t.id}" for t in to))
    return "\n".join(out)

OPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "%": lambda a, b: a % b if b else 0, "/": lambda a, b: a // b if b else 0, "<": lambda a, b: int(a < b), "!=": lambda a, b: int(a != b)}

def verify(f):
    order = f.blocks; dom = {b: set(order) for b in order}; dom[order[0]] = {order[0]}; more = True
    while more:
        more = False
        for b in order[1:]:
            new = {b} | set.intersection(*(dom[p] for p in b.preds))
            if new != dom[b]: dom[b] = new; more = True
    for b in order:
        seen = set(b.phis)
        for p in b.phis:
            assert len(p.args) == len(b.preds), "a phi has the wrong number of operands"
            for a, q in zip(p.args, b.preds): assert a.block in dom[q], f"{a} does not dominate the edge b{q.id} -> b{b.id}"
        for v in b.ins + [Val("end", b.end[1], b)]:
            for a in v.args: assert a in seen if a.block is b else a.block in dom[b], f"{a} is used before its definition"
            seen.add(v)
    return True

def run(f, args, limit=5000):
    x = {}; b, last = f.blocks[0], None; it = iter(args)
    while limit > 0:
        limit -= 1
        if b.phis: i = b.preds.index(last); new = [x[p.args[i]] for p in b.phis]; x.update(zip(b.phis, new))      # read all, then write all
        for v in b.ins: x[v] = next(it) if v.op == "param" else v.op if isinstance(v.op, int) else OPS[v.op](x[v.args[0]], x[v.args[1]])
        k, a, *to = b.end
        if k == "return": return x[a[0]]
        last, b = b, to[0] if k == "goto" or x[a[0]] else to[1]

def leave(f):
    """Out of SSA: every phi becomes copies at the end of the predecessors, first all into helpers, then into their places."""
    code = []
    for b in f.blocks:
        ins = [("move", v, v.op) if isinstance(v.op, int) else ("param", v) if v.op == "param" else ("op", v, v.op, *v.args) for v in b.ins]; k, a, *to = b.end; outs = []
        for t in to:
            i = t.preds.index(b); outs.append(([("copy", f"t{p.id}", p.args[i]) for p in t.phis] + [("copy", p, f"t{p.id}") for p in t.phis], t.id))      # its own piece for each edge
        code.append((b.id, ins, k, a, outs))
    return code
def run_plain(code, args, limit=5000):
    blocks = {c[0]: c for c in code}; at = code[0][0]; x = {}; it = iter(args)
    while limit > 0:
        limit -= 1; _, ins, k, a, outs = blocks[at]
        for i in ins: x[i[1]] = i[2] if i[0] == "move" else next(it) if i[0] == "param" else OPS[i[2]](x[i[3]], x[i[4]])
        if k == "return": return x[a[0]]
        copies, at = outs[0] if k == "goto" or x[a[0]] else outs[1]
        for _, to, frm in copies: x[to] = x[frm]

def direct(body, env, limit):
    def ev(e): return e if isinstance(e, int) else env[e] if isinstance(e, str) else OPS[e[0]](ev(e[1]), ev(e[2]))
    for s in body:
        if s[0] == "set": env[s[1]] = ev(s[2])
        elif s[0] == "return": return ("r", ev(s[1]))
        elif s[0] == "if":
            r = direct(s[2] if ev(s[1]) else s[3], env, limit)
            if r: return r
        else:
            while ev(s[1]):
                limit[0] -= 1
                if limit[0] < 0: return ("r", None)
                r = direct(s[2], env, limit)
                if r: return r

gcd = [("while", ("!=", "b", 0), [("set", "t", ("%", "a", "b")), ("set", "a", "b"), ("set", "b", "t")]), ("return", "a")]
f = Builder(["a", "b"], gcd); print(show(f)); print("verified:", verify(f), " gcd(48, 36) =", run(f, [48, 36]), run_plain(leave(f), [48, 36]))
swap = [("set", "i", 0), ("while", ("<", "i", 5), [("set", "t", "a"), ("set", "a", "b"), ("set", "b", "t"), ("set", "i", ("+", "i", 1))]), ("return", ("-", "a", "b"))]
f = Builder(["a", "b"], swap); print("five swaps:", run(f, [10, 3]), run_plain(leave(f), [10, 3]))

rng = random.Random(7)
def ex(d): return rng.choice(["a", "b", "c", rng.randint(0, 9)]) if d == 0 else (rng.choice("+-*%<"), ex(d - 1), ex(rng.randint(0, d - 1)))
def st(d):
    k = rng.random()
    if d == 0 or k < 0.5: return ("set", rng.choice("abc"), ("%", ex(rng.randint(0, 2)), 1000))
    if k < 0.75: return ("if", ex(1), [st(d - 1) for _ in range(2)], [st(d - 1) for _ in range(rng.randint(0, 2))])
    n = f"i{rng.random()}"[:8]; return ("seq", n, [st(d - 1) for _ in range(2)])
def flat(ss):
    out = []
    for s in ss:
        if s[0] == "seq": out += [("set", s[1], 0), ("while", ("<", s[1], 3), flat(s[2]) + [("set", s[1], ("+", s[1], 1))])]
        elif s[0] == "if": out.append(("if", s[1], flat(s[2]), flat(s[3])))
        else: out.append(s)
    return out
good = 0
for _ in range(300):
    body = flat([st(3) for _ in range(4)]) + [("return", ("+", "a", ("*", "b", "c")))]; f = Builder(["a", "b", "c"], body); verify(f); args = [rng.randint(0, 50) for _ in range(3)]
    want = direct(body, dict(zip("abc", args)), [9999])[1]; good += want == run(f, args) == run_plain(leave(f), args)
print("random programs with three equal results:", good, "of 300")
```

**`read` with `sealed`.** The head of a loop isn't sealed while its body is being translated: we don't know yet what comes from below. The phi stays empty in `open` until `seal`.

**`expr` before `defs`** in `set`: exactly the order of Section 15.4.

**`clean`** repeats until nothing changes, because removing one phi can make another superfluous. `real` follows the chain of replacements.

**`run`**: `new = [...]` reads all operands *before* anything is written. The five swaps show it: with one-after-the-other the result would be 0.

**`leave`** puts the copies on the *edges* (each target has its own piece): so critical edges are no problem. All go through helpers `t…`: safe, but often superfluous; a good register allocator (Module 17) removes most of the copies again.

**Three ways, one result.** The direct interpreter, SSA, and the code after SSA agree on 300 random programs. Trust in a compiler comes from that, not from staring at the code.
:::
