---
title: "Optimisation"
part: Part VI · Optimisation
focus: ★★ Core
time: 7 h
summary: Do less, with the same result. Calculate in advance what is known, recognise equal calculations, move work out of loops, replace calls by their contents, and drop what nobody needs. Seven small passes that make programs several times faster, what each of them is allowed to do, and how one prevents it from being wrong. Project - an optimiser on real Ember programs, with a measurement of every pass.
---

## 16.1 The rule

An optimiser may change *everything*, except what one can observe: output, panics, results. "Observe" has to be defined carefully: is the time observable? (No.) An overflow? (In Ember it wraps: must stay the same.) `0.1 + 0.2 + 0.3` calculated in a different order gives other digits: so for floats the order must stay, unless the user allows it (`-ffast-math`).

Watch an example in the [Studio, tab "SSA"](../studio.html?tab=ir): switch between −O0, −O1 and −O2.

## 16.2 Seven passes

**1. Constant folding**: `60 * 60 * 24` → 86400. And algebra: `x * 1` → x, `x + 0` → x, `x * 8` → `x << 3`. Careful: `x * 0.0` isn't always 0 (x could be infinite), and `x / x` isn't 1 for x = 0.

**2. Common subexpressions** (global value numbering): `a[i] * a[i]` calculates the place only once. With SSA: same operation, same operands, and the first dominates the second → same value.

**3. Dead code**: a value that nobody uses and that has no effect disappears. Often the consequence of other passes.

**4. Loop-invariant code motion**: what gives the same value in every round is calculated once, before the loop.

**5. Inlining**: put the contents of a small function in the place of the call. Saves the call (a few nanoseconds), but above all it *opens the door* for all the others: now constants of the caller meet the code of the callee.

**6. Bounds checks**: in `for i in 0..len(xs) { xs[i] }` the test `i < len(xs)` was done just before, in the head of the loop; i starts at 0 and only grows. So the check inside is superfluous.

**7. Strength reduction**: replace expensive operations: `x % 8` for x ≥ 0 → `x & 7`; a division by a constant → a multiplication and a shift.

:::quiz single
Why is inlining called the most important optimisation, although a call costs only a few nanoseconds?
- [x] Because afterwards the other passes see through the border of the function
- [ ] Because the program becomes shorter
- [ ] Because calls are forbidden in loops
- [ ] Because it saves memory
> `xs.map(|x| x + 1)` in Ember: `map` is inlined, then the function value is known, then the lambda is inlined too: a plain loop remains.
:::

:::exercise Fold and simplify
Expressions: ints, names, `(op, a, b)` with `+ - * / <<`, ints with 64 bits (wrap-around), division towards zero. Write `fold(e)`: constants are calculated; `x + 0`, `0 + x`, `x - 0`, `x * 1`, `1 * x`, `x / 1` become x; `x * 0` becomes 0; `x - x` becomes 0; `x * 2^k` (constant on the right or left) becomes `("<<", x, k)`. `x / 0` stays as it is (the panic belongs to the program), and so does everything that contains such a division: it must not disappear.

```python starter
def fold(e):
    if not isinstance(e, tuple): return e
    op, a, b = e
    if op == "+" and isinstance(a, int) and isinstance(b, int): return a + b
    return e
```

```python solution
def wrap(n): return (n + 2**63) % 2**64 - 2**63

def risky(e):                                       # can it panic?
    return isinstance(e, tuple) and (e[0] == "/" and not (isinstance(e[2], int) and e[2] != 0) or risky(e[1]) or risky(e[2]))

def fold(e):
    if not isinstance(e, tuple): return e
    op, a, b = e[0], fold(e[1]), fold(e[2])
    if isinstance(a, int) and isinstance(b, int):
        if op == "+": return wrap(a + b)
        if op == "-": return wrap(a - b)
        if op == "*": return wrap(a * b)
        if op == "<<": return wrap(a << b)
        if b: q = abs(a) // abs(b); return wrap(q if (a < 0) == (b < 0) else -q)
        return (op, a, b)
    if op in "+*" and isinstance(a, int): a, b = b, a                   # the constant to the right
    if (op in ("+", "-", "<<") and b == 0) or (op in "*/" and b == 1): return a
    if op == "*" and b == 0 and not risky(a): return 0
    if op == "-" and a == b and not risky(a): return 0
    if op == "*" and isinstance(b, int) and b > 1 and b & (b - 1) == 0: return ("<<", a, b.bit_length() - 1)
    return (op, a, b)
```

```python tests
check(fold(("*", ("*", 60, 60), 24)) == 86400, "constants")
check(fold(("+", ("*", "x", 1), ("-", "y", "y"))) == "x", "x * 1 + (y - y)")
check(fold(("*", 8, "x")) == ("<<", "x", 3), "a multiplication becomes a shift")
check(fold(("+", 2**63 - 1, 1)) == -2**63, "wrap-around like the machine")
check(fold(("/", -7, 2)) == -3, "towards zero")
check(fold(("/", 1, 0)) == ("/", 1, 0), "the panic stays")
check(fold(("*", ("/", 1, "n"), 0)) == ("*", ("/", 1, "n"), 0), "1 / n * 0 may not become 0: n could be 0")
check(fold(("*", ("+", "x", 0), 0)) == 0, "but x * 0 may")
```

**Line by line.** First the parts, then the whole: so simplifications spread from the inside to the outside. `risky` is the conscience of the pass: a calculation may only disappear if it can't cause a panic. With whole numbers `x + 1 - 1 = x` holds despite wrap-around; with floats it doesn't.
:::

## 16.3 In which order?

Each pass creates work for others: inlining → constants → dead branches → smaller functions → more inlining. Ember runs simplify, share, hoist and drop in a round, and repeats the round while something changes. The theoretical question of the best order has no general answer: a small gap for research, and for years people have been searching with machine learning.

## 16.4 Loops

90 % of the time is spent in 10 % of the code, and that's always loops. To move something in front of a loop, three conditions must hold:

1. All operands are defined outside of the loop (or are movable themselves).
2. It has no effect and *can't fail*: `if n != 0 { … 100 / n … }`: moving the division out would create a panic that the program doesn't have.
3. For loads from memory: nothing in the loop may write to this place.

:::exercise Move it out
A loop body is a list of instructions `(name, op, operands)`; operands are names or numbers. Write `hoist(body)`: returns `(before, inside)`. Movable are `+ - * <` whose operands are constant, defined outside of the loop, or already moved. `load` (from memory) only if there is no `store` in the body; `/` never; `store` and `phi` never. The order stays.

```python starter
def hoist(body):
    return [], body
```

```python solution
def hoist(body):
    inside = {n for n, _, _ in body}
    safe = {"+", "-", "*", "<"} | ({"load"} if all(op != "store" for _, op, _ in body) else set())
    before, rest = [], []
    for ins in body:                                          # one pass is enough: definitions come before uses
        n, op, args = ins
        if op in safe and not any(a in inside for a in args): before.append(ins); inside.discard(n)
        else: rest.append(ins)
    return before, rest
```

```python tests
body = [("i", "phi", [0, "i2"]), ("w", "*", ["a", "b"]), ("w2", "+", ["w", 1]), ("x", "*", ["i", "w2"]), ("i2", "+", ["i", 1])]
b, r = hoist(body)
check([x[0] for x in b] == ["w", "w2"] and [x[0] for x in r] == ["i", "x", "i2"], "a * b and w + 1 don't change")
check(hoist([("q", "/", [100, "n"])])[0] == [], "a division could panic")
check(len(hoist([("l", "load", ["p"]), ("m", "*", ["l", 2])])[0]) == 2, "without a store loads may go out")
check(hoist([("l", "load", ["p"]), ("m", "*", ["l", 2]), ("s", "store", ["p", 5])])[0] == [], "with a store they may not, nor what depends on them")
```

**Line by line.** As soon as an instruction is moved, its name leaves the set `inside`: so those that depend on it can follow. The `phi` never moves: it *is* what changes. Ember's real pass distinguishes kinds of memory: a store to a list element doesn't prevent moving the load of a length.
:::

## 16.5 What can go wrong

An optimiser is the most dangerous part of a compiler: mistakes show up as *wrong results*, rarely and far away. Protection:

- After each pass a **verifier** checks the rules of SSA (Module 15).
- Each pass can be **switched off**; so by halving one finds the guilty one.
- **Random programs** in thousands: −O0 and −O2 must give the same.
- **Write down the conditions** of each rule. "x / x = 1" looks harmless and is wrong.

:::quiz multi
Which transformations are allowed for 64-bit ints with wrap-around?
- [x] `(a + b) - b` → `a`
- [x] `a * 2` → `a + a`
- [ ] `a / 2 * 2` → `a`
- [ ] `a < a + 1` → `true`
> For the largest number a + 1 is the smallest one. In C signed overflow is "undefined", so C compilers *do* replace the last one by true: a source of many surprises.
:::

## 16.6 What optimisers don't do

They don't change your algorithm: a bubble sort stays a bubble sort. They don't change the layout of your data in memory (C and Rust compilers may not or hardly do), and that's often the largest gain. The best optimisation is still a better idea.

## Challenge questions

1. **Division without division.** How does a compiler calculate `x / 10` for unsigned 32-bit numbers without a division instruction, and why is it exact?

:::answer Answer
It multiplies by a scaled reciprocal: `(x * 0xCCCCCCCD) >> 35`, calculated in 64 bits. $m=\lceil 2^{35}/10\rceil$ is slightly too large, with an error $m\cdot10-2^{35}=2$. So $x\,m/2^{35}=x/10+x\cdot 2/(10\cdot2^{35})$; the additional part is below $2^{33}/(10\cdot 2^{35})=1/40$ for all x < 2³². x/10 has a fractional part of at most 9/10, and 9/10 + 1/40 < 1: rounding down gives the same result. A multiplication takes 3 cycles, a division 20–40 on older processors. The general condition for the constants comes from Granlund and Montgomery (1994).
:::

2. **When does inlining do harm?** Find the arguments against "always inline".

:::answer Answer
The code grows, possibly exponentially (f calls g twice, g calls h twice …). It no longer fits into the instruction cache (32 KB): then each round of a large loop becomes slower. More variables are alive at the same time, more than there are registers: they're spilled to memory. Compilation takes longer. Recursive functions can't be inlined completely at all. So one uses a budget: small functions (Ember: up to 40 instructions) always, functions with only one call always, large ones only if measured to be hot. Compilers with profiles or JITs know the hot places; others guess.
:::

## Plan your project: the optimiser on trial

Use Ember's real intermediate code and *your own* passes. Measure what each contributes, in executed instructions.

**What to build.** (1) Four passes on Ember's SSA: folding, sharing (with dominators), dead code, hoisting. (2) A verifier after each. (3) Inlining may be borrowed from Ember. Tests with real Ember programs: same output, number of instructions executed. (4) A comparison with Ember's own passes.

**Milestones.** All results equal; a table shows the contribution of each pass; in "seconds" more than two thirds of the instructions disappear.

:::answer Full solution with line-by-line explanation
```python
import copy, operator
import ember
from ember import ir, optimise as opt
from ember.lower import lower

PROGRAMS = {
"matrix": '''fn dot(a: [float], b: [float], n: int, r: int, c: int) -> float { var s = 0.0; for k in 0..n { s += a[r * n + k] * b[k * n + c] }; s }
let n = 8
let a = [1.5; n * n]; let b = [2.0; n * n]; var t = 0.0
for i in 0..n { for j in 0..n { t += dot(a, b, n, i, j) } }
print(t)''',
"collatz": '''var best = 0; var at = 0
for i in 1..200 { var x = i; var k = 0; while x != 1 { x = if x % 2 == 0 { x / 2 } else { 3 * x + 1 }; k += 1 }; if k > best { best = k; at = i } }
print(at, best)''',
"lambdas": '''let xs = range(0, 60)
print(fold(map(filter(xs, |x| x % 3 == 0), |x| x * x + 60 * 60 * 24), 0, |a, b| a + b))''',
"seconds": '''fn seconds(d: int, h: int, m: int) -> int { d * 24 * 60 * 60 + h * 60 * 60 + m * 60 }
var s = 0
for i in 0..50 { s += seconds(1, 2, 3) + seconds(0, 0, 1) * i }
print(s)'''}

PURE = {"add.i", "sub.i", "mul.i", "lt.i", "le.i", "gt.i", "ge.i", "eq.i", "ne.i", "add.f", "sub.f", "mul.f", "shl.i", "and.i", "const"}
CALC = {"add.i": operator.add, "sub.i": operator.sub, "mul.i": operator.mul, "lt.i": operator.lt, "le.i": operator.le, "gt.i": operator.gt, "ge.i": operator.ge, "eq.i": operator.eq, "ne.i": operator.ne}
wrap = lambda n: (int(n) + 2**63) % 2**64 - 2**63

def replace(f, new):
    """Replace values everywhere (a value may be replaced by one that is itself replaced)."""
    def real(v):
        while v in new: v = new[v]
        return v
    for b in f.blocks:
        b.phis = [p for p in b.phis if p not in new]; b.ins = [v for v in b.ins if v not in new]
        for v in b.phis + b.ins: v.args = [real(a) for a in v.args]
        if b.term: b.term = (b.term[0], [real(a) for a in b.term[1]]) + tuple(b.term[2:])

def my_fold(f):
    new = {}
    val = lambda v: v.imm if v.op == "const" else None
    for b in f.blocks:
        for v in b.ins:
            v.args = [new.get(a, a) for a in v.args]
            if v.op not in CALC: continue
            x, y = map(val, v.args)
            if x is not None and y is not None: v.op, v.imm, v.args = "const", wrap(CALC[v.op](x, y)), []
            elif v.op in ("add.i", "sub.i") and y == 0 or v.op == "mul.i" and y == 1: new[v] = v.args[0]
            elif v.op == "add.i" and x == 0 or v.op == "mul.i" and x == 1: new[v] = v.args[1]
    replace(f, new)

def my_share(f):
    """Equal calculations: the first one that dominates wins. We walk down the dominator tree with a stack of tables."""
    idom = opt.dominators(f); new = {}; tables = {}
    for b in ir.order(f.blocks[0]):                                       # a dominator always comes before
        up = idom.get(b); table = tables[b] = dict(tables[up]) if up is not None and up is not b else {}
        for v in b.ins:
            if v.op not in PURE: continue
            key = (v.op, repr(v.imm), tuple(new.get(a, a) for a in v.args))
            if key in table: new[v] = table[key]
            else: table[key] = v
    replace(f, new)

def my_drop(f):
    needed, work = set(), [a for b in f.blocks for a in (b.term[1] if b.term else [])] + [v for b in f.blocks for v in b.ins if v.op not in PURE]
    while work:
        v = work.pop()
        if v not in needed: needed.add(v); work += v.args
    for b in f.blocks: b.phis = [p for p in b.phis if p in needed]; b.ins = [v for v in b.ins if v in needed]

def my_hoist(f):
    idom = opt.dominators(f)
    def dominates(a, b):
        while True:
            if a is b: return True
            if idom.get(b) in (None, b): return False
            b = idom[b]
    for head in list(f.blocks):
        back = [p for p in head.preds if dominates(head, p)]; enter = [p for p in head.preds if p not in back]
        if not back or len(enter) != 1: continue
        if len(enter[0].term[2]) != 1:                                    # the block in front also leads elsewhere: put an empty one in between
            pre = ir.Block(); pre.term = ("jmp", [], [head]); pre.preds = enter; k, args, to = enter[0].term
            enter[0].term = (k, args, [pre if t is head else t for t in to]); head.preds = [pre if p is enter[0] else p for p in head.preds]
            enter = [pre]; f.blocks = ir.order(f.blocks[0]); idom = opt.dominators(f)
        loop, work = {head}, list(back)
        while work:
            b = work.pop()
            if b not in loop: loop.add(b); work += b.preds
        for b in f.blocks:
            if b in loop:
                for v in list(b.ins):
                    if v.op in PURE and all(a.block not in loop for a in v.args): b.ins.remove(v); enter[0].ins.append(v); v.block = enter[0]

def verify(f):
    idom = opt.dominators(f); place = {v: (b, i) for b in f.blocks for i, v in enumerate(b.phis + b.ins)}
    def dominates(a, b):
        while a is not b:
            if idom.get(b) in (None, b): return False
            b = idom[b]
        return True
    for b in f.blocks:
        for i, v in enumerate(b.phis + b.ins):
            for k, a in enumerate(v.args):
                assert a in place, f"{v.op}: an operand has disappeared"
                pb, pi = place[a]; assert dominates(pb, b.preds[k]) if v.op == "phi" else pi < i if pb is b else dominates(pb, b), f"{v.op}: used before its definition"

def inlined(core):
    """We borrow one pass from Ember: calls of small functions are replaced by their contents."""
    funs = ir.build(core); opt.inline(funs); [opt.merge(f) for f in funs.values()]; return opt.needed(funs)
def execute(core, funs):
    out = []; n = ir.run(core, funs, out=out.append); return "".join(out), n
MINE = [("fold", my_fold), ("share", my_share), ("hoist", my_hoist), ("drop", my_drop)]

print(f"{'':10s}{'as built':>10s}{'+ inline':>10s}" + "".join(f"{'+ ' + n:>9s}" for n, _ in MINE) + f"{'repeated':>10s}{'Ember -O1':>11s}{'Ember -O2':>11s}")
for name, src in PROGRAMS.items():
    core = lower(ember.check(src)); want, base = execute(core, ir.build(core)); row = [base]
    funs = inlined(core); got, n = execute(core, funs); assert got == want; row.append(n)
    for _, p in MINE:
        for f in funs.values(): p(f); verify(f)
        got, n = execute(core, funs); assert got == want; row.append(n)
    for _ in range(3):
        for _, p in MINE:
            for f in funs.values(): p(f); verify(f)
    got, n = execute(core, funs); assert got == want; row.append(n)
    for level in (1, 2): got, n = execute(core, opt.optimise(ir.build(core), level)); assert got == want; row.append(n)
    print(f"{name:10s}{row[0]:10d}{100 * row[1] / base:9.0f}%" + "".join(f"{100 * x / base:8.0f}%" for x in row[2:6]) + f"{100 * row[6] / base:9.0f}%" + "".join(f"{100 * x / base:10.0f}%" for x in row[7:]) + f"   → {want.strip()[:24]}")
```

**`replace`** is the tool of all passes: "value a is from now on value b", also over several steps.

**`my_share`**: a block inherits the table of its immediate dominator: exactly the calculations that have certainly been done already. Two branches of an `if` don't see each other's tables: right, because only one of them runs.

**`my_hoist`** needs a block in front of the loop that leads only into it (a *preheader*). A load or a division isn't in PURE and therefore never moves.

**`my_drop`** begins with what has an effect and collects what's needed for it, backwards. Everything else goes, even circles of phis that only feed each other: counting uses wouldn't find them.

**The table.** Read it line by line, it's instructive because it's *not* a triumph everywhere. "seconds": inlining alone brings little, but it makes constants visible, and folding then removes most of the rest: teamwork. "matrix": hoisting saves `r * n`. The remaining distance to Ember is one thing that our passes don't dare: Ember knows the kinds of memory, so it loads the address and the length of a list only once, before the loop. "collatz": hardly anything can be saved, and hoisting even costs a little, because now something is calculated in front of a loop that sometimes doesn't run at all. Nothing in the world of optimisation is free. "lambdas": the last step needs inlining *through* function values.

**Your turn**: add loads to `my_share` and `my_hoist`, with the condition that no instruction in between may write to the same kind of memory (`opt.effects` tells what an instruction writes).

**`assert got == want` and `verify`** after *every* pass: this habit saves days.
:::
