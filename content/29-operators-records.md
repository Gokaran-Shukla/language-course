---
title: "Own Operators, and Records That Cost Nothing"
part: Part X · A Stronger Language
focus: ★★ Advanced
time: 6 h
summary: With `fn +(a: Vec, b: Vec) -> Vec` vectors and complex numbers read like mathematics. How the checker finds the right function for an operator, and which freedom one better forbids. But each sum creates a new record - a hundred million small objects in one loop. So the second half shows the optimisation that makes them vanish - escape analysis and scalar replacement on SSA, also through loops. Measured - from 0.62 to 0.10 seconds. Project - the complete pass on a small intermediate language.
---

## 29.1 Mathematics as it's written

```ember
struct Vec { x: float, y: float }
fn +(a: Vec, b: Vec) -> Vec { Vec(a.x + b.x, a.y + b.y) }
fn *(k: float, a: Vec) -> Vec { Vec(k * a.x, k * a.y) }
fn -(a: Vec) -> Vec { Vec(-a.x, -a.y) }              // one parameter: the sign
fn str(a: Vec) -> str { "({a.x}, {a.y})" }           // how print shows it

let place = Vec(1.0, 2.0)
let speed = Vec(0.5, 0.0)
print(place + 2.0 * speed, -place)
```

Without own operators the last line would be `add(place, scale(2.0, speed))`. For three operations that's bearable; a formula with twenty becomes unreadable, and unreadable formulas contain errors.

An operator is a normal function with a strange name. Three questions remain.

**1. Which one?** `+` now has several definitions. The checker knows the types of both sides (Module 9) and looks for a definition with exactly these. The full name inside is `+ Vec Vec`.

**2. What if none fits?** A message that lists what there is:

```ember error
struct Vec { x: float, y: float }
fn +(a: Vec, b: Vec) -> Vec { Vec(a.x + b.x, a.y + b.y) }
print(Vec(1.0, 2.0) + 3.0)
```

**3. What isn't allowed?** Ember forbids changing the meaning for built-in types: `1 + 1` must stay 2. There are no *new* operators (`<+>`), because a reader can't know their precedence. And `and`, `or`, `==` stay fixed.

:::exercise Which definition?
`table` maps `(op, left, right)` to the name of a function. Types are texts. Write `pick(table, op, left, right)`: for `int` with `int` and `float` with `float` the text `"builtin"`; otherwise the function from the table. If there's none, raise `TypeError` with this text: `'+' isn't defined for Vec and float`, followed by `; there is Vec + Vec, float + Vec` (all definitions of this operator in the order of the table, if there are any).

```python starter
def pick(table, op, left, right):
    return table[op, left, right]
```

```python solution
def pick(table, op, left, right):
    if left == right and left in ("int", "float"): return "builtin"
    if (op, left, right) in table: return table[op, left, right]
    known = ", ".join(f"{a} {o} {b}" for o, a, b in table if o == op)
    raise TypeError(f"'{op}' isn't defined for {left} and {right}" + (f"; there is {known}" if known else ""))
```

```python tests
t = {("+", "Vec", "Vec"): "add", ("+", "float", "Vec"): "shift", ("*", "float", "Vec"): "scale"}
check(pick(t, "+", "Vec", "Vec") == "add", "vector + vector")
check(pick(t, "*", "float", "Vec") == "scale", "number * vector")
check(pick(t, "+", "float", "float") == "builtin", "numbers stay numbers")
def text(*a):
    try: return pick(t, *a)
    except TypeError as e: return str(e)
check(text("+", "Vec", "float") == "'+' isn't defined for Vec and float; there is Vec + Vec, float + Vec", "the order of the sides matters")
check(text("/", "Vec", "Vec") == "'/' isn't defined for Vec and Vec", "nothing to offer")
```

**Line by line.** The built-in case comes first, so nobody can redefine it. No conversions are tried: C++ searches among all possible conversions for the "best" match, and its rules for that fill many pages of the standard. One exact match, or a message: readers and compilers are grateful.
:::

:::quiz single
Why is `2.0 * v` a different definition from `v * 2.0`?
- [x] A definition belongs to an ordered pair of types; matrices show that the order may matter
- [ ] Because floats are smaller than vectors
- [ ] It's an error in the design
- [ ] Multiplication is never commutative
> Bloch's library (Module 30) defines both for complex numbers. That's one line more, and no hidden rule.
:::

## 29.2 The price

```text
fn steps(c: Complex) -> int {
    var z = Complex(0.0, 0.0); var n = 0
    while n < 200 and abs2(z) < 4.0 { z = z * z + c; n += 1 }
    n
}
```

One round creates two records: one for `z * z`, one for the sum. For a picture with a million points that's about 76 million small objects, none of which lives longer than a moment. An allocation is fast (some nanoseconds), but the multiplication itself needs less than one. So the "beautiful" version takes 0.62 s on our machine, the one with four hand-written floating-point variables 0.10 s.

C, Rust and Julia avoid the problem with **value types**: such a record is never an object in memory, but simply two numbers. The programmer must choose (`struct` or `class`). Another way keeps the language simple: the compiler finds out for itself which records need no memory.

## 29.3 Who escapes?

A record needs a place in memory only if somebody else gets to see its *address*. It **escapes** if the address

- is stored in another record or in a list,
- is given to a function (that hasn't been inlined),
- is returned,
- or joins, at a phi, with a value that escapes.

Reading a field isn't an escape. If a record doesn't escape, nobody needs it as a whole; its fields are enough. This is called **escape analysis**, and replacing the record by its fields **scalar replacement**.

:::exercise Escape analysis
A program is a list of instructions `(target, op, args)` in SSA form: `new` (args: the field values), `load` (args: `[record, index]`; the index is a number), `store` (args: `[record, index, value]`), `call` (all args are given away), `return` (args: `[value]`), `phi` (args: the values to be joined), and calculations such as `add`. Names are texts. Write `local(ins)`: the set of all targets of `new` that don't escape. Give up on records that are changed (`store` into them) as well. A phi joins its records: if the phi escapes, so do its arguments; if one argument isn't a `new` or a phi of such, all of them escape.

```python starter
def local(ins):
    return {t for t, op, _ in ins if op == "new"}
```

```python solution
def local(ins):
    records = {t for t, op, _ in ins if op == "new"}
    family = records | {t for t, op, _ in ins if op == "phi"}
    out = set()
    for t, op, args in ins:
        if op == "load": continue
        if op != "phi": out |= family & set(args)
    changed = True
    while changed:
        changed = False
        for t, op, args in ins:
            if op != "phi": continue
            if t in out or any(a not in family or a in out for a in args):
                new = ({t} | family & set(args)) - out
                if new: out |= new; changed = True
    return records - out
```

```python tests
add = [("a", "new", ["x", "y"]), ("u", "load", ["a", 0]), ("v", "load", ["a", 1]), ("w", "add", ["u", "v"]), (None, "return", ["w"])]
check(local(add) == {"a"}, "only its fields are read")
check(local([("a", "new", ["x"]), (None, "return", ["a"])]) == set(), "returned")
check(local([("a", "new", ["x"]), ("b", "new", ["a"]), ("c", "load", ["b", 0])]) == {"b"}, "a lies in b; b itself is local")
check(local([("a", "new", ["x"]), (None, "call", ["a"])]) == set(), "given to a function")
loop = [("z0", "new", ["o", "o"]), ("z", "phi", ["z0", "z1"]), ("r", "load", ["z", 0]), ("z1", "new", ["r", "o"]), ("e", "load", ["z", 0]), (None, "return", ["e"])]
check(local(loop) == {"z0", "z1"}, "around a loop")
check(local(loop[:-1] + [(None, "return", ["z"])]) == set(), "the phi escapes, and takes both along")
check(local([("a", "new", ["x"]), ("p", "phi", ["a", "param"]), ("f", "load", ["p", 0])]) == set(), "joined with an unknown record")
check(local([("a", "new", ["x"]), (None, "store", ["a", 0, "y"])]) == set(), "changed")
```

**Line by line.** `family` contains everything that might be "a record that we know". The first loop collects the direct escapes. The second one spreads them along the phis, in both directions, until nothing changes: a **fixed point** again. The direction matters: we begin with "nothing escapes" and add. Whoever begins with "everything escapes" and tries to prove the opposite never gets anywhere at loops, because `z` depends on `z1` and `z1` on `z`.
:::

## 29.4 Through the loop

The interesting case is the loop. Before:

```text
loop:  z  = phi(z0, z1)            a pointer
       r  = load z.0
       i  = load z.1
       ...
       z1 = new (r2, i2)
```

Each phi of records becomes **one phi per field**, and each `load` simply disappears:

```text
loop:  r  = phi(0.0, r2)           two numbers, in two registers
       i  = phi(0.0, i2)
       ...
```

Exactly what one would have written by hand. Our beautiful version now takes 0.107 s, the hand-written one 0.101 s. No annotation, no second kind of record.

**The order of the passes** decides about success: first inline (otherwise `*` and `+` are calls, and everything escapes), then split, then clean up. Splitting makes new constants and common subexpressions visible, and sometimes further records: the pass runs until nothing changes.

:::quiz multi
Which changes to the program make the optimisation fail (in Ember)?
- [x] The records are collected in a list
- [x] The function is recursive, so its calls aren't inlined, and it gets the record as an argument
- [ ] The loop runs very often
- [x] In one branch `z` comes from a list, `z = points[i]`
> In the last case one side of the phi is a real object in memory. One could copy its fields into registers, but only if nobody changes the object in the meantime.
:::

## 29.5 A story about a constant

For a while the program with `var z = zero` was three times slower than the one with `var z = Complex(0.0, 0.0)`, although `zero` is defined in the library as exactly that. The reason: `zero` is a global variable, so at the beginning of the loop its address comes *from memory*: one side of the phi is an unknown record, and all the others escape with it.

The repair needs knowledge about the whole program: the checker notes for each type of record whether *any* line of the program assigns to one of its fields. For `Complex` there's none. Then nobody can tell whether two variables point to the same `zero` or to two copies, and the compiler may write a new record at each use, which the optimiser dissolves at once.

**The lesson:** immutability isn't only a matter of clean style. It's information that allows the compiler to do things that would otherwise be wrong. And: always measure two versions that *should* be equal.

## Challenge questions

1. **Identity.** Java has escape analysis too, but an object there has an *identity* (`a == b` compares addresses, and one can lock every object). Why does this make the optimisation harder?

:::answer Answer
After the replacement there's no address left to compare. So each comparison and each lock must be answered in another way: two fresh objects are never identical (the comparison becomes `false` at compile time), a lock on an object that nobody else sees can be left out. Where the answer isn't known at compile time, the object must stay. In a phi with several objects even that's difficult. Ember has no operator for identity, so there's nothing to preserve. That's why Java is getting *value classes* (Project Valhalla): the programmer gives up identity expressly, and gets flat arrays as well, which escape analysis can never give.
:::

2. **Partial escape.** A record escapes only in a rare branch, say for an error message. What would a better pass do?

:::answer Answer
Create the record only there. In the hot path only the fields exist; at the entrance of the rare branch one inserts `new` with the current values of the fields. This is *partial escape analysis* (GraalVM is known for it). It needs an analysis for each place in the program ("has it escaped *up to here*?") instead of one answer for the whole function, and it must create the object only once, even if several branches need it.
:::

## Plan your project: the pass itself

A small intermediate language with records, an interpreter that counts allocations, and the pass `split`. Test program: the Mandelbrot loop with complex numbers.

**What to build.** (1) Blocks with phis, instructions and jumps. (2) An interpreter with a counter for `new`. (3) A builder that writes complex multiplication and addition as the inlined operators would. (4) `split`: family, shapes, escapes, phis per field. (5) Random programs that compare before and after.

**Milestones.** Same results, 0 allocations in the loop; a record that's returned stays; 300 random programs agree.

:::answer Full solution with line-by-line explanation
```python
import random

class Fn:
    """blocks: name → (phis, instructions, jump). A phi: (target, {from block: value}). An instruction: (target, op, args). Values are names or numbers."""
    def __init__(self): self.blocks, self.n = {}, 0
    def block(self, name): self.blocks[name] = ([], [], []); self.now = name; return name
    def fresh(self): self.n += 1; return f"v{self.n}"
    def add(self, op, *args): t = self.fresh(); self.blocks[self.now][1].append((t, op, args)); return t
    def phi(self, **src): t = self.fresh(); self.blocks[self.now][0].append((t, src)); return t
    def jump(self, *j): self.blocks[self.now][2][:] = j

def run(f, args, limit=100000):
    env, made, at, before = dict(args), 0, "start", None; val = lambda a: env[a] if isinstance(a, str) else a
    for _ in range(limit):
        phis, ins, jump = f.blocks[at]
        env.update([(t, val(src[before])) for t, src in phis])                         # all phis at the same time
        for t, op, a in ins:
            if op == "new": made += 1; env[t] = tuple(map(val, a))
            elif op == "load": env[t] = val(a[0])[a[1]]
            else: x, y = map(val, a); env[t] = {"+": x + y, "-": x - y, "*": x * y, "<": x < y, "and": x and y}[op]
        if jump[0] == "ret": return val(jump[1]), made
        before, at = at, jump[1] if jump[0] == "go" else jump[2] if val(jump[1]) else jump[3]
    raise TimeoutError

def split(f):
    """Records that never leave the function become their fields. Returns how many 'new' are gone."""
    ins = [i for _, b, _ in f.blocks.values() for i in b]; phis = [p for ps, _, _ in f.blocks.values() for p in ps]
    shape = {t: len(a) for t, op, a in ins if op == "new"}; family = set(shape) | {t for t, _ in phis}
    out = {a for _, op, args in ins if op != "load" for a in args if a in family} | {a for *_, j in f.blocks.values() for a in j if a in family and j[0] != "go"}
    changed = True
    while changed:
        changed = False
        for t, src in phis:
            known = {shape[a] for a in src.values() if a in shape}
            if len(known) == 1 and t not in shape: shape[t] = known.copy().pop(); changed = True
            if t in out or len(known) > 1 or any(a not in family or a in out for a in src.values()):
                more = {t} | {a for a in src.values() if a in family}
                if not more <= out: out |= more; changed = True
    good = {t for t in family if t in shape and t not in out}
    part = {t: list(a) for t, op, a in ins if op == "new" and t in good} | {t: [f"{t}.{i}" for i in range(shape[t])] for t, _ in phis if t in good}
    same = {t: part[a[0]][a[1]] for t, op, a in ins if op == "load" and a[0] in good}
    def real(a):
        while a in same: a = same[a]
        return a
    for ps, b, j in f.blocks.values():
        ps[:] = [q for t, src in ps for q in ([(f"{t}.{i}", {k: real(part[a][i]) for k, a in src.items()}) for i in range(shape[t])] if t in good else [(t, {k: real(a) for k, a in src.items()})])]
        b[:] = [(t, op, tuple(real(a) if not (op == "load" and i) else a for i, a in enumerate(args))) for t, op, args in b if t not in good and t not in same]
        j[:] = [real(a) if isinstance(a, str) and i else a for i, a in enumerate(j)]
    return sum(1 for t, op, _ in ins if op == "new" and t in good)

# ---- what the inliner leaves of  z * z + c  and  abs2(z)
def times(f, a, b): r, i, s, t = f.add("load", a, 0), f.add("load", a, 1), f.add("load", b, 0), f.add("load", b, 1); return f.add("new", f.add("-", f.add("*", r, s), f.add("*", i, t)), f.add("+", f.add("*", r, t), f.add("*", i, s)))
def plus(f, a, b): return f.add("new", *[f.add("+", f.add("load", a, k), f.add("load", b, k)) for k in (0, 1)])
def mandelbrot():
    f = Fn(); f.block("start"); c = f.add("new", "x", "y"); z0 = f.add("new", 0.0, 0.0); f.jump("go", "loop")
    f.block("loop"); z = f.phi(start=z0, body="Z"); n = f.phi(start=0, body="N"); r, i = f.add("load", z, 0), f.add("load", z, 1)
    small = f.add("<", f.add("+", f.add("*", r, r), f.add("*", i, i)), 4.0); f.jump("if", f.add("and", small, f.add("<", n, 50)), "body", "end")
    f.block("body"); z1 = plus(f, times(f, z, z), c); n1 = f.add("+", n, 1); f.jump("go", "loop")
    for t, src in f.blocks["loop"][0]: src["body"] = {"Z": z1, "N": n1}[src["body"]]
    f.block("end"); f.jump("ret", n); return f

a, b = mandelbrot(), mandelbrot(); print("records removed:", split(b), "| instructions in the loop:", len(a.blocks["body"][1]) + len(a.blocks["loop"][1]), "→", len(b.blocks["body"][1]) + len(b.blocks["loop"][1]))
for x, y in ((0.0, 0.0), (0.3, 0.5), (1.0, 1.0)): print((x, y), "before (steps, records):", run(a, {"x": x, "y": y}), " after:", run(b, {"x": x, "y": y}))
print("the loop now begins with", b.blocks["loop"][0])

f = Fn(); f.block("start"); p = f.add("new", "x", 1); q = f.add("new", p, 2); f.jump("ret", f.add("load", q, 0)); print("p is returned:", split(f), "of 2 removed, result", run(f, {"x": 7})[0])

def chance(r):
    """A random program: records that are made, joined, read, and sometimes given away"""
    f = Fn(); f.block("start"); recs = [f.add("new", "x", r.randrange(5)) for _ in range(3)]; f.jump("go", "loop"); f.block("loop"); n = f.phi(start=0, body="N")
    ps = [f.phi(start=a, body=None) for a in recs]; f.jump("if", f.add("<", n, r.randrange(1, 6)), "body", "end"); f.block("body"); pool = ps + ([f.add("new", 1, 2, 3)] if r.random() < 0.2 else []); nums = [n, 1]
    for _ in range(r.randrange(2, 9)):
        if r.random() < 0.5: nums.append(f.add(r.choice("+-"), f.add("load", r.choice(pool), r.randrange(2)), r.choice(nums)))
        else: pool.append(f.add("new", r.choice(nums), r.choice(nums)))
    n1 = f.add("+", n, 1); last = [r.choice(pool) for _ in ps]
    for t, src in f.blocks["loop"][0]: src["body"] = n1 if t == n else last[ps.index(t)]
    f.jump("go", "loop"); f.block("end")
    if r.random() < 0.3: f.jump("ret", r.choice(ps))
    else: f.jump("ret", f.add("load", r.choice(ps), 0))
    return f
gone = made = 0
for seed in range(300):
    f, g = chance(random.Random(seed)), chance(random.Random(seed)); split(g); (x, m), (y, k) = run(f, {"x": 3}), run(g, {"x": 3}); assert x == y, seed; made += m; gone += m - k
print(f"300 random programs agree; {gone} of {made} records were never made")
```

**`shape`** gives each member of the family its number of fields. A phi gets its shape from its arguments. Two different shapes at one phi: then nobody knows which fields exist, so all of them stay in memory.

**`part`** contains for each good record the list of its field values. For a `new` these are simply its arguments; for a phi they're new names such as `v3.0`, `v3.1`, for which new phis are written.

**`real`** follows chains: the field of one record may itself be the field of another one that has just vanished.

**In the loop** two phis now stand instead of one pointer. The interpreter counts: no record is made any more, neither in the loop nor before it.

**The random programs** contain all the nasty cases: records of different shape at one phi, records that are returned, chains around the loop. A pass that "looks right" nearly always fails at the first hundred of them.
:::
