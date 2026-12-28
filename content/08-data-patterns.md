---
title: "Data and Pattern Matching"
part: Part III · Making It Run
focus: ★★ Core
time: 6 h
summary: Numbers alone don't make a language. Lists and maps, records with fields, and enums, values that are "either this or that". Then match, the nicest invention of the ML family - take data apart by its shape, with a compiler that tells you which case you forgot. How it works inside, from simple tests to decision trees. Project - a compiler for pattern matching with a completeness check.
---

## 8.1 And, or, many

All data are built in three ways:

| | Example | in Ember |
|---|---|---|
| **and** | a point has an x *and* a y | `struct Point { x: float, y: float }` |
| **or** | a shape is a circle *or* a rectangle *or* nothing | `enum Shape { Circle(float), Rect(float, float), Empty }` |
| **many** | any number of the same kind; or found by a key | `[Shape]`, `[str: int]` |

"And" exists in every language since Cobol. "Or" is missing in many (C, old Java, Go), and people make do with `null`, with flags, or with classes. Yet it's everywhere: a tree is a leaf *or* a node; a result is a value *or* an error; an answer from a server is one of seven messages.

## 8.2 Enums and match

```ember
enum Tree { Leaf, Node(Tree, int, Tree) }

fn insert(t: Tree, v: int) -> Tree {
    match t {
        Leaf => Node(Leaf, v, Leaf),
        Node(l, x, r) => if v < x { Node(insert(l, v), x, r) } else { Node(l, x, insert(r, v)) },
    }
}
fn total(t: Tree) -> int { match t { Leaf => 0, Node(l, x, r) => total(l) + x + total(r) } }

var t = Leaf
for v in [5, 2, 8, 1] { t = insert(t, v) }
print(t)
print("sum:", total(t))
```

A `match` does three things at once: it **asks** which variant it is, **takes it apart**, and **names** the parts. The names exist only where they make sense: in the arm for `Leaf` there's no `x` that one could use by mistake.

**Patterns** can be nested: `Add(Num(0), b)` fits only additions whose left side is the number 0. They can contain values (`1`, `"yes"`), names (fit everything), and `_`. A **guard** adds a condition: `Rect(w, h) if w == h => …`.

## 8.3 How is it stored?

In memory a variant is a small record: a number that says which variant it is (the **tag**), then its contents:

```text
Circle(2.0)     →   [ 0 | 2.0 ]
Rect(2.0, 3.0)  →   [ 1 | 2.0 | 3.0 ]
Empty           →   [ 2 ]
```

A pattern becomes tests and reads: "is field 0 equal to 1? then w = field 1, h = field 2". Enums without any contents (`enum Color { Red, Green }`) are just numbers. Look at it in [Ember Studio, tab "Core"](../studio.html?show=Shapes&tab=core).

:::exercise Match by hand
Values: variants are tuples like `("Rect", 2, 3)`, everything else plain values. Patterns: `"_"`; `("name", "x")` binds; `("con", "Rect", [patterns])`; `("lit", 5)`. Write `fits(pattern, value)`: the dictionary of the bound names, or `None`.

```python starter
def fits(pattern, value):
    if pattern == "_": return {}
    if pattern[0] == "name": return {pattern[1]: value}
    if pattern[0] == "con" and value[0] == pattern[1]: return {}
```

```python solution
def fits(pattern, value):
    if pattern == "_": return {}
    if pattern[0] == "name": return {pattern[1]: value}
    if pattern[0] == "lit": return {} if value == pattern[1] else None
    if not isinstance(value, tuple) or value[0] != pattern[1] or len(value) - 1 != len(pattern[2]): return None
    out = {}
    for p, v in zip(pattern[2], value[1:]):
        r = fits(p, v)
        if r is None: return None
        out.update(r)
    return out
```

```python tests
rect = ("con", "Rect", [("name", "w"), ("name", "h")])
check(fits(rect, ("Rect", 2, 3)) == {"w": 2, "h": 3}, "takes a rectangle apart")
check(fits(rect, ("Circle", 2)) is None, "a circle doesn't fit")
nested = ("con", "Add", [("con", "Num", [("lit", 0)]), ("name", "b")])
check(fits(nested, ("Add", ("Num", 0), ("Num", 7))) == {"b": ("Num", 7)}, "0 + b")
check(fits(nested, ("Add", ("Num", 1), ("Num", 7))) is None, "the inner value decides")
check(fits(("lit", 0), 0) == {} and fits("_", 5) == {}, "fits without names: {}, not None")
```

**Line by line.** The function follows the pattern, not the value: it only looks as deep as the pattern is. `{}` ("fits, no names") and `None` ("doesn't fit") must not be confused: `if r is None`, never `if not r`.
:::

## 8.4 Did you forget a case?

The best part: the compiler can check that every possible value is covered. If you add a new variant next year, it shows all places that must be changed.

```ember error
enum Light { Red, Yellow, Green }
fn next(l: Light) -> Light { match l { Red => Green, Green => Yellow } }
print(next(Red))
```

The question "is there a value that no arm catches?" is answered by an elegant recursion (Maranget, 2007). Write the patterns as rows of a table; look at the first column:

- For each **variant** c of the type: keep the rows that could match c, replace the first column by the *contents* of c, and ask the same question for the smaller table.
- If the first column has only names and `_`: drop it and go on.
- **No columns left**: if rows are left too, everything is covered; if there are no rows, we've found a gap.

On the way back one assembles the example: `Add(Neg(_), _)`. The same algorithm finds arms that can never match: "is there a value that this row catches and those above don't?"

:::quiz single
What must the check do with an arm that has a guard, `Rect(w, h) if w == h => …`?
- [x] Not count it, because the compiler can't know whether the guard is true
- [ ] Count it as covering all rectangles
- [ ] Forbid it
- [ ] Execute the guard
> Even `x if x > 0` and `x if x <= 0` together aren't seen as complete: for that the compiler would have to understand arithmetic.
:::

:::exercise Which case is missing?
A simplified version: `types` maps a type name to its variants, `{"Shape": {"Circle": ["float"], "Empty": []}}`; a type that isn't a key has infinitely many values. Patterns as in the last exercise, without literals. Write `missing(rows, ts)`: `rows` is a list of lists of patterns, `ts` the list of the types of the columns. Returns a list of example patterns as texts (`"_"`, `"Empty"`, `"Circle(_)"`), one per column, or `None` if all is covered.

```python starter
def missing(rows, ts, types):
    if not rows: return ["_"] * len(ts)
    return None
```

```python solution
def missing(rows, ts, types):
    if not ts: return None if rows else []
    wild = lambda p: p == "_" or p[0] == "name"
    if ts[0] not in types or all(wild(r[0]) for r in rows):
        rest = missing([r[1:] for r in rows if wild(r[0])], ts[1:], types)
        return None if rest is None else ["_"] + rest
    for name, parts in types[ts[0]].items():
        n = len(parts)
        sub = [(["_"] * n if wild(r[0]) else r[0][2]) + r[1:] for r in rows if wild(r[0]) or r[0][1] == name]
        w = missing(sub, parts + ts[1:], types)
        if w is not None: return [name + (f"({', '.join(w[:n])})" if n else "")] + w[n:]
    return None
```

```python tests
T = {"Light": {"Red": [], "Yellow": [], "Green": []}, "Expr": {"Num": ["int"], "Neg": ["Expr"], "Add": ["Expr", "Expr"]}}
c = lambda n, *a: ("con", n, list(a))
check(missing([[c("Red")], [c("Green")]], ["Light"], T) == ["Yellow"], "yellow is missing")
check(missing([[c("Red")], [("name", "x")]], ["Light"], T) is None, "a name catches the rest")
rows = [[c("Num", "_")], [c("Neg", "_")], [c("Add", c("Num", "_"), "_")]]
check(missing(rows, ["Expr"], T) == ["Add(Neg(_), _)"], "a gap one level deeper")
check(missing(rows + [[c("Add", "_", "_")]], ["Expr"], T) is None, "now complete")
check(missing([], ["Expr"], T) == ["_"], "no arms at all")
check(missing([[c("Red"), "_"], ["_", c("Red")]], ["Light", "Light"], T) == ["Yellow", "Yellow"], "two values at once")
```

**Line by line.** When a variant is opened, the table gets its contents as new columns, and rows with `_` are filled up with as many `_`. On the way back the first n results belong inside the brackets. The test "does anybody look at this column at all?" is important: without it a recursive type like Expr would be opened forever. (Ember's first version forgot it, and ran into an endless recursion on its first test program.)
:::

## 8.5 Fast matching

The simple method tests the arms one after the other. With 30 variants that's slow, and `Add(Num(0), b)` and `Add(a, b)` ask twice whether it's an Add. A **decision tree** asks each question only once: first the tag (with a jump table), then, inside of "Add", the tag of the left child. The compiler uses the same table as above, and chooses the column that most rows look at.

Ember takes the simple way and lets the optimiser remove repeated questions (Module 16): the second load of the tag is recognised as the same.

## 8.6 Lists and maps

A **list** that can grow is a block of memory with some reserve. If it's full, take a block twice as large and copy: so n pushes cost only about 2n copies altogether ("amortised constant"). A **map** calculates from the key a number (the **hash**), and from it the place in a table. Both are written in C for Ember ([runtime.c](https://github.com/Gokaran-Shukla/language-course/blob/main/ember/native/runtime.c)); in the tree walker we simply use Python's.

:::quiz multi
Which statements are right?
- [x] An enum value needs a tag, so that the program knows which variant it is
- [x] After a new variant is added, a complete match without `_` makes the compiler point out all places to change
- [ ] A last arm `_ => …` is always the best style
- [x] Doubling the size when a list is full makes push cheap on average
> `_` switches the most useful check off. Write it only if new variants really should be treated the same.
:::

## Challenge questions

1. **Null in disguise.** Compare `fn find(xs, v) -> int` that returns −1, `-> Option[int]`, and an exception. Which mistakes can happen in each case?

:::answer Answer
−1: the caller forgets to test it, and `xs[-1]` in some languages is even the last element: a wrong result without an error. Exception: the signature doesn't tell that it can happen; forgotten, the program stops far away. `Option[int]`: the caller *can't* use it as a number; `match` forces a decision, and the signature tells the truth. The price is a little writing, which is why languages add shortcuts: `or_else(find(xs, v), 0)`, or a `?` that returns None at once (Rust). Good exercise for your own language: `?` is sugar for a match with a return.
:::

2. **The expression problem.** With enums it's easy to add a new *function* over all variants, and hard to add a new variant. With classes and methods it's the other way round. Explain, and say when each is better.

:::answer Answer
Think of a table: rows are variants (Circle, Rect), columns are operations (area, draw). An enum with matches groups by columns: a new function is a new piece of code, a new variant touches every function. Classes group by rows: a new class brings all its methods along; a new operation must be added to every class. Compilers have a fixed set of nodes and ever new passes: enums are ideal, and compilers written in Java use the clumsy "visitor pattern" to imitate them. A drawing program with plug-ins for new shapes is better off with classes. Some languages offer both (Rust: enums and traits); solutions that allow extension in both directions without changing old code exist (type classes, multimethods), at the price of more machinery.
:::

## Plan your project: a compiler for match

From a table of patterns to a decision tree, with a check for gaps and for useless arms.

**What to build.** (1) The type descriptions. (2) `missing` and `useful`. (3) The decision tree: choose a column, split by variants, end with the number of the arm. (4) An interpreter for both ways that counts the tests. (5) A comparison on random expressions.

**Milestones.** The tree never tests the same tag twice; it gives the same arm as the simple method for 1000 random values; it needs fewer tests.

:::answer Full solution with line-by-line explanation
```python
import random

TYPES = {"Expr": {"Num": ["int"], "Var": ["str"], "Neg": ["Expr"], "Add": ["Expr", "Expr"], "Mul": ["Expr", "Expr"]}}
C = lambda name, *args: ("con", name, list(args))
N = lambda n: ("lit", n)
# the rules of a small simplifier for formulas
ARMS = [("0 + b", C("Add", C("Num", N(0)), "b")), ("a + 0", C("Add", "a", C("Num", N(0)))), ("0 * b", C("Mul", C("Num", N(0)), "_")), ("a * 0", C("Mul", "_", C("Num", N(0)))),
        ("1 * b", C("Mul", C("Num", N(1)), "b")), ("a * 1", C("Mul", "a", C("Num", N(1)))), ("numbers +", C("Add", C("Num", "x"), C("Num", "y"))), ("- - a", C("Neg", C("Neg", "a"))), ("anything", "e")]

wild = lambda p: isinstance(p, str)                               # a name or _

def split(rows, i, name, n):
    """The rows that can match this variant in column i; its contents take the place of the column."""
    return [(r[:i] + (["_"] * n if wild(r[i]) else r[i][2] if r[i][0] == "con" else []) + r[i + 1:], k) for r, k in rows if wild(r[i]) or r[i][1] == name]

def useful(rows, q, ts):
    """An example that q catches and no row above does; or None"""
    if not ts: return None if rows else []
    heads = {r[0][0][1] for r in rows if not wild(r[0][0])} | ({q[0][1]} if not wild(q[0]) else set())
    if not heads: w = useful([(r[1:], k) for r, k in rows], q[1:], ts[1:]); return None if w is None else ["_"] + w
    if ts[0] in TYPES: options = [(n, p) for n, p in TYPES[ts[0]].items() if wild(q[0]) or n == q[0][1]]
    else: options = [(h, []) for h in heads if wild(q[0]) or h == q[0][1]] + ([(None, [])] if wild(q[0]) else [])       # None: any other number
    for name, parts in options:
        w = useful(split(rows, 0, name, len(parts)), (["_"] * len(parts) if wild(q[0]) else q[0][2] if q[0][0] == "con" else []) + q[1:], parts + ts[1:])
        if w is not None: n = len(parts); return [("_" if name is None else str(name)) + (f"({', '.join(w[:n])})" if n else "")] + w[n:]
    return None

def tree(rows, paths, ts):
    """Decision tree: ('arm', k) or ('test', path, {variant: tree}, other)"""
    if not rows: return ("gap",)
    first, k = rows[0]
    if all(map(wild, first)): return ("arm", k)
    i = max((j for j in range(len(ts)) if not wild(first[j])), key=lambda j: sum(not wild(r[j]) for r, _ in rows))       # the column that most rows ask for
    cases = {}
    for name in dict.fromkeys(r[i][1] for r, _ in rows if not wild(r[i])):
        parts = TYPES[ts[i]][name] if ts[i] in TYPES else []
        cases[name] = tree(split(rows, i, name, len(parts)), paths[:i] + [paths[i] + (j + 1,) for j in range(len(parts))] + paths[i + 1:], ts[:i] + parts + ts[i + 1:])
    rest = [(r[:i] + r[i + 1:], k) for r, k in rows if wild(r[i])]
    return ("test", paths[i], cases, tree(rest, paths[:i] + paths[i + 1:], ts[:i] + ts[i + 1:]))

tests = 0
def tag(v): global tests; tests += 1; return v[0] if isinstance(v, tuple) else v
def simple(p, v): return True if wild(p) else tag(v) == p[1] and (p[0] == "lit" or all(simple(q, x) for q, x in zip(p[2], v[1:])))
def by_arms(v): return next(k for k, (_, p) in enumerate(ARMS) if simple(p, v))
def by_tree(t, v):
    while t[0] == "test":
        x = v
        for step in t[1]: x = x[step]
        t = t[2].get(tag(x), t[3])
    return t[1]
def show(t, pad=""):
    if t[0] != "test": return f" {ARMS[t[1]][0]!r}\n" if t[0] == "arm" else " gap!\n"
    return f" value{''.join(f'.{s}' for s in t[1])}?\n" + "".join(f"{pad}  {n}:{show(s, pad + '    ')}" for n, s in t[2].items()) + f"{pad}  else:{show(t[3], pad + '    ')}"

rows = [([p], k) for k, (_, p) in enumerate(ARMS)]
print("complete:", useful(rows, ["_"], ["Expr"]) is None, "   without the last arm, missing:", useful(rows[:-1], ["_"], ["Expr"])[0])
print("useless arms:", [ARMS[k][0] for k in range(len(rows)) if useful(rows[:k], rows[k][0], ["Expr"]) is None] or "none")
again = rows + [([C("Add", C("Num", N(0)), C("Num", N(5)))], 9)]
print("a further arm 0 + 5:", "useless" if useful(rows, again[-1][0], ["Expr"]) is None else "useful")
t = tree(rows, [()], ["Expr"]); print("decision tree:" + "\n".join(show(t).split("\n")[:12]) + "\n  ...")
rng = random.Random(2)
def value(d): k = rng.choice(["Num", "Num", "Var", "Neg", "Add", "Mul"] if d else ["Num", "Var"]); return ("Num", rng.randint(0, 2)) if k == "Num" else ("Var", "x") if k == "Var" else (k,) + tuple(value(d - 1) for _ in TYPES["Expr"][k])
vs = [value(3) for _ in range(1000)]
tests = 0; a = [by_arms(v) for v in vs]; n1 = tests; tests = 0; b = [by_tree(t, v) for v in vs]
print(f"same arms: {a == b};  tests per value: {n1 / 1000:.1f} one after the other, {tests / 1000:.1f} with the tree")
```

**`split`** is the central operation; the check and the tree both use it. Column i disappears, the contents of the variant take its place.

**`useful`** answers both questions: with `q = _` "is a case missing?", with `q = arm k` and the rows above it "is this arm useless?". For numbers there are infinitely many "variants": all those mentioned, and one that stands for the rest (`None`).

**`tree`** ends when the first row asks nothing any more: then its arm fits. The heuristic (take the column that most rows ask for) keeps the tree small. Rows with `_` go into *every* branch: so code can be copied, the known weakness of decision trees; real compilers share equal subtrees.

**Counting.** The tree needs less than a quarter of the tests. In a compiler that runs through millions of nodes, that's worth it.
:::
