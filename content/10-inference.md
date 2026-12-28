---
title: "Inference and Generics"
part: Part IV · Types
focus: ★★ Core
time: 7 h
summary: How can a compiler know the types although nobody wrote them? It invents unknowns, collects equations and solves them, like in school algebra. The algorithm is called unification and has thirty lines. From it follow type inference in the style of ML, generic functions, bounds such as "any type that can be ordered", and the question what the machine does with them. Project - Hindley and Milner's inference.
---

## 10.1 Equations between types

What's the type of `|x| x + 1`? Think like a detective: call the type of x **α** (unknown). `x + 1` demands α = int. So: `fn(int) -> int`.

And `|f, x| f(f(x))`? Let x have type α, f be a function `β → γ`. The inner call: β = α. The outer call gets a γ as its argument: β = γ. All equal: `fn(fn(α) -> α, α) -> α`. α stays unknown: the function works for **every** type.

That's all: invent unknowns, collect equations, solve.

## 10.2 Unification

`unify(a, b)` makes two types equal, or says that it's impossible:

1. Both the same: done.
2. One is an unknown: from now on it *is* the other.
3. Both composite with the same head (`[…]` and `[…]`): unify the parts.
4. Otherwise: error.

:::exercise Unify
Types: texts are basic types (`"int"`); tuples `("list", t)`, `("fn", a, b)`; unknowns are objects of the class `Var` with the attribute `to` (None at first). Write `find(t)` (follow the links) and `unify(a, b)`; it raises `TypeError` if impossible. Also check the **occurs check**: α = [α] is impossible.

```python starter
class Var:
    def __init__(self): self.to = None

def find(t): return t

def unify(a, b):
    if a != b: raise TypeError((a, b))
```

```python solution
class Var:
    def __init__(self): self.to = None

def find(t):
    while isinstance(t, Var) and t.to is not None: t = t.to
    return t

def occurs(v, t):
    t = find(t)
    return t is v or (isinstance(t, tuple) and any(occurs(v, x) for x in t[1:]))

def unify(a, b):
    a, b = find(a), find(b)
    if a is b: return
    if isinstance(a, Var):
        if occurs(a, b): raise TypeError("a type would contain itself")
        a.to = b; return
    if isinstance(b, Var): return unify(b, a)
    if isinstance(a, tuple) and isinstance(b, tuple) and a[0] == b[0] and len(a) == len(b):
        for x, y in zip(a[1:], b[1:]): unify(x, y)
        return
    if a != b: raise TypeError(f"{a} is not {b}")
```

```python tests
a, b, c = Var(), Var(), Var()
unify(a, "int"); check(find(a) == "int", "an unknown gets a type")
unify(("fn", b, c), ("fn", "str", ("list", b))); check(find(b) == "str" and find(find(c)[1]) == "str", "knowledge flows from one part to the other")
x, y = Var(), Var(); unify(x, y); unify(y, "bool"); check(find(x) == "bool", "first equal to each other, later known")
for name, p, q in (("int is not str", "int", "str"), ("a list is not a function", ("list", "int"), ("fn", "int", "int")), ("already int", a, "str")):
    try: unify(p, q); check(False, name)
    except TypeError: check(True, name)
z = Var()
try: unify(z, ("list", z)); check(False, "a list of itself")
except TypeError: check(True, "a list of itself")
unify(z, z); check(True, "equal to itself is fine")
```

**Line by line.** `find` follows the chain of links: after `x → y → bool` it finds bool. The occurs check comes before the link; without it `find` or the printing of the type would run forever later. Note the order: *first* `a is b`, then the occurs check: an unknown is allowed to equal itself.
:::

It's the same algorithm with which Prolog answers questions, and close to what you do when solving equations by substitution.

## 10.3 Generic functions

`let id = |x| x` has the type `α → α`. In ML such a type is **generalised**: "for all α", and at every use the α is replaced by a *fresh* unknown. So `id(3)` and `id("a")` are both fine. When may one generalise? If α isn't connected to anything outside of the definition. This is the famous **let-polymorphism** of Hindley and Milner.

In Ember generic functions are declared, `fn first[T](xs: [T]) -> T`, and the *use* is inferred:

```ember
fn swap[A, B](p: Pair[A, B]) -> Pair[B, A] { Pair(p.b, p.a) }
struct Pair[A, B] { a: A, b: B }

print(swap(Pair(1, "one")))
print([3, 1, 2].map(|x| x * 10).sort())
print(["pear", "fig"].map(|s| len(s)))
```

:::quiz single
In `first([1, 2]) + 1` the checker replaces T by a fresh unknown at the call. Why fresh each time?
- [x] Otherwise after the first call with ints, T would be int forever, and `first(["a"])` would fail
- [ ] It's faster
- [ ] Because T is a reserved word
- [ ] To find unused functions
> The declaration is a template. Each call gets its own copy.
:::

:::exercise Fresh copies
Continue with the representation above (it's defined for you as in the solution). A generic type is written with texts beginning with an apostrophe: `("fn", ("list", "'t"), "'t")`. Write `fresh(t)`: replaces each such name by a new `Var`, equal names by the same one. Then `call(f, args)`: `f` is `("fn", arg1, …, result)`; returns the result type of a call with the given argument types.

```python starter
def fresh(t):
    return t

def call(f, args):
    f = fresh(f)
    return f[-1]
```

```python solution
def fresh(t):
    known = {}
    def go(t):
        if isinstance(t, str) and t[0] == "'": return known.setdefault(t, Var())
        if isinstance(t, tuple): return (t[0],) + tuple(go(x) for x in t[1:])
        return t
    return go(t)

def full(t):
    t = find(t)
    return (t[0],) + tuple(full(x) for x in t[1:]) if isinstance(t, tuple) else t

def call(f, args):
    f = fresh(f)
    if len(f) - 2 != len(args): raise TypeError("wrong number of arguments")
    for p, a in zip(f[1:-1], args): unify(p, a)
    return full(f[-1])
```

```python tests
class Var:
    def __init__(self): self.to = None
def find(t):
    while isinstance(t, Var) and t.to is not None: t = t.to
    return t
def unify(a, b):
    a, b = find(a), find(b)
    if a is b: return
    if isinstance(a, Var): a.to = b
    elif isinstance(b, Var): b.to = a
    elif isinstance(a, tuple) and isinstance(b, tuple) and a[0] == b[0] and len(a) == len(b):
        for x, y in zip(a[1:], b[1:]): unify(x, y)
    elif a != b: raise TypeError((a, b))
first = ("fn", ("list", "'t"), "'t"); mapping = ("fn", ("list", "'a"), ("fn", "'a", "'b"), ("list", "'b"))
check(call(first, [("list", "int")]) == "int", "first of a list of ints")
check(call(first, [("list", "str")]) == "str", "and then of a list of texts")
check(call(mapping, [("list", "int"), ("fn", "int", "str")]) == ("list", "str"), "map from int to str")
for name, f, args in (("the function doesn't fit the list", mapping, [("list", "int"), ("fn", "str", "str")]), ("one argument is missing", mapping, [("list", "int")])):
    try: call(f, args); check(False, name)
    except TypeError: check(True, name)
```

**Line by line.** The dictionary `known` lives for one copy only: equal names inside of one signature become the same unknown, but each call gets new ones. `full` replaces all unknowns by what was found, at every depth.
:::

## 10.4 Bounds

`fn max[T](a: T, b: T) -> T { if a > b … }`: can every T be compared? Functions can't. So Ember writes `[T: Ord]`, and `[T: Num]` for calculating. The body may use only what the bound allows, and the caller must bring a type that satisfies it.

Other languages let users define such bounds: **type classes** (Haskell), **traits** (Rust), interfaces (Go, Java), concepts (C++). It's the next big step after this course: a trait is a list of function signatures, an implementation is a record of functions.

## 10.5 What does the machine do with T?

| | Idea | Used by | Price |
|---|---|---|---|
| **Monomorphisation** | a copy of the function for each type used | C++, Rust, **Ember** | larger program, longer compilation |
| **Boxing** | every value is a pointer, one code for all | Java, OCaml, Haskell | memory accesses, more garbage |
| **Dictionaries** | one code + hidden table of operations | Haskell classes, Go (partly), Swift | indirect calls |

Ember's `lower.py` creates the copies on demand: starting from the main program, each call notes the wanted version (`max$int`, `max$float`), a work list produces them. What isn't called doesn't exist in the result.

```ember
fn biggest[T: Ord](xs: [T]) -> T { var b = xs[0]; for x in xs { if x > b { b = x } }; b }
print(biggest([3, 9, 2]), biggest([2.5, 1.5]), biggest(["b", "abc"]))
```

Open it in the Studio, tab "Core": there are three functions.

:::quiz multi
What's true of monomorphisation?
- [x] The code for `biggest` with ints is as fast as if it had been written only for ints
- [x] Ten types used mean ten copies
- [ ] It needs type information at run time
- [x] A function that calls itself with an ever larger type can't be compiled this way
> `fn f[T](x: T, n: int) { if n > 0 { f([x], n - 1) } }` would need [T], [[T]], [[[T]]] … Ember stops with a message.
:::

## Challenge questions

1. **Where is the mistake?** Inference finds contradictions, but where it reports them depends on the order. Look at `let f = |x| x + 1` … `f("a")` … Where could messages appear, and what would be the best?

:::answer Answer
If the body is solved first, α = int and the call is wrong: "argument must be int". If the call were solved first, α = str, and the body is wrong: "can't add str and int". Both are correct contradictions. The best message shows *both* places: "f takes an int, because of x + 1 in line 1; in line 7 it's called with a str". For that every unification must remember its reason; research compilers go further and search for the smallest set of places that contradict each other. In practice written signatures are the simplest help: they stop the spread of consequences at the border of the function.
:::

2. **A trap with changeable variables.** In ML: `let r = ref []`: a changeable cell with an empty list. If its type were generalised to "for all α: ref [α]", what could go wrong?

:::answer Answer
Every use would get a fresh α: once one writes a list of ints into the cell, then reads it as a list of texts: the type system would have a hole, and the program would crash. The remedy is the **value restriction**: only expressions that are obviously values (lambdas, constants) are generalised, not calls like `ref []`. Ember avoids the question: only declared functions are generic, local variables never; an unknown that remains at the end is an error with the request for an annotation.
:::

## Plan your project: Hindley–Milner

A small functional language *without any type annotation*, and an inference that finds the most general type.

**What to build.** (1) A parser for `fn x => e`, application `f x`, `let x = e in e`, `if`, numbers, operators, lists. (2) Unification. (3) Generalisation at `let`. (4) Nice names for the types: `a -> b`. (5) Tests with the classics: `compose`, `fold`, the fixed-point operator, and programs that must be refused.

**Milestones.** `fn f => fn g => fn x => f (g x)` has the type `(a -> b) -> (c -> a) -> c -> b`; `fn x => x x` is refused by the occurs check.

:::answer Full solution with line-by-line explanation
```python
import re

class Var:
    n = 0
    def __init__(self, level): self.to, self.level = None, level

INT, BOOL = ("int",), ("bool",)
fn = lambda a, b: ("->", a, b)
def find(t):
    while isinstance(t, Var) and t.to: t = t.to
    return t

def bind(v, t):
    """Occurs check, and: whatever becomes connected with an outer unknown belongs outside too."""
    t = find(t)
    if t is v: raise TypeError("this type would contain itself")
    if isinstance(t, Var): t.level = min(t.level, v.level)
    else: [bind(v, x) for x in t[1:]]

def unify(a, b):
    a, b = find(a), find(b)
    if a is b: return
    if isinstance(b, Var): a, b = b, a
    if isinstance(a, Var): bind(a, b); a.to = b; return
    if a[0] != b[0] or len(a) != len(b): raise TypeError(f"{show(a)} does not fit {show(b)}")
    for x, y in zip(a[1:], b[1:]): unify(x, y)

def show(t, names=None):
    names = {} if names is None else names; t = find(t)
    if isinstance(t, Var): return names.setdefault(t, "abcdefgh"[len(names) % 8])
    if t[0] == "->":
        a = show(t[1], names); return (f"({a})" if isinstance(find(t[1]), tuple) and find(t[1])[0] == "->" else a) + " -> " + show(t[2], names)
    return f"[{show(t[1], names)}]" if t[0] == "list" else t[0]

def parse(src):
    toks = re.findall(r"\d+|\w+|=>|==|[-+*<()=\[\],]", src) + [""]; i = 0
    def take(w=None):
        nonlocal i
        if w and toks[i] != w: raise SyntaxError(f"expected {w}, found {toks[i]}")
        i += 1; return toks[i - 1]
    def expr():
        if toks[i] == "fn": take(); x = take(); take("=>"); return ("fn", x, expr())
        if toks[i] == "let":
            take(); rec = toks[i] == "rec"
            if rec: take()
            x = take(); take("="); a = expr(); take("in"); return ("let", x, a, expr(), rec)
        if toks[i] == "if": take(); c = expr(); take("then"); a = expr(); take("else"); return ("if", c, a, expr())
        return binary(0)
    def binary(least):
        a = apply()
        while (p := {"==": 1, "<": 1, "+": 2, "-": 2, "*": 3}.get(toks[i], 0)) > least: op = take(); a = ("app", ("app", ("var", op), a), binary(p))
        return a
    def apply():
        a = atom()
        while re.match(r"[\w(\[]", toks[i]) and toks[i] not in ("in", "then", "else"): a = ("app", a, atom())
        return a
    def atom():
        w = take()
        if w == "(": a = expr(); take(")"); return a
        if w == "[":
            items = []
            while toks[i] != "]":
                items.append(expr())
                if toks[i] == ",": take()
            take(); out = ("var", "nil")
            for x in reversed(items): out = ("app", ("app", ("var", "cons"), x), out)
            return out
        return ("num", int(w)) if w.isdigit() else ("var", w)
    e = expr(); take(""); return e

def instance(t, level, new):
    """A fresh copy: only unknowns of the level 'generic' (99) are replaced."""
    t = find(t)
    if isinstance(t, Var): return new.setdefault(t, Var(level)) if t.level == 99 else t
    return (t[0],) + tuple(instance(x, level, new) for x in t[1:])

def generalise(t, level):
    t = find(t)
    if isinstance(t, Var):
        if t.level > level: t.level = 99                       # born inside this let, and not connected with outside
    else: [generalise(x, level) for x in t[1:]]

def infer(e, env, level=0):
    k = e[0]
    if k == "num": return INT
    if k == "var":
        if e[1] not in env: raise TypeError(f"{e[1]} is unknown")
        return instance(env[e[1]], level, {})
    if k == "fn": a = Var(level); return fn(a, infer(e[2], {**env, e[1]: a}, level))
    if k == "app": f = infer(e[1], env, level); x = infer(e[2], env, level); r = Var(level); unify(f, fn(x, r)); return r
    if k == "if": unify(infer(e[1], env, level), BOOL); a = infer(e[2], env, level); unify(a, infer(e[3], env, level)); return a
    x, body, rest, rec = e[1:]
    if rec: me = Var(level + 1); t = infer(body, {**env, x: me}, level + 1); unify(me, t)
    else: t = infer(body, env, level + 1)
    generalise(t, level)
    return infer(rest, {**env, x: t}, level)

G = lambda: Var(99)
a, b, c, d, f = G(), G(), G(), G(), G()
ENV = {"+": fn(INT, fn(INT, INT)), "-": fn(INT, fn(INT, INT)), "*": fn(INT, fn(INT, INT)), "<": fn(INT, fn(INT, BOOL)), "==": fn(a, fn(a, BOOL)), "nil": ("list", b), "cons": fn(c, fn(("list", c), ("list", c))),
       "empty": fn(("list", d), BOOL), "head": fn(("list", f), f), "tail": fn(("list", f), ("list", f)), "true": BOOL}
for src in ("fn x => x", "fn f => fn g => fn x => f (g x)", "let id = fn x => x in id id 3", "fn f => fn x => f (f x)",
            "let rec fold = fn f => fn s => fn xs => if empty xs then s else fold f (f s (head xs)) (tail xs) in fold",
            "let rec map = fn f => fn xs => if empty xs then nil else cons (f (head xs)) (map f (tail xs)) in map (fn x => x < 3) [1, 2, 5]",
            "fn x => let y = x in y", "fn x => x x", "(fn id => id id) (fn x => x)", "1 + true", "if 1 then 2 else 3", "[1, true]"):
    try: print(f"{src[:62]:62s}  {show(infer(parse(src), ENV))}")
    except TypeError as err: print(f"{src[:62]:62s}  error: {err}")
```

**Levels** are an elegant trick (Didier Rémy): every unknown remembers how deeply nested the `let` was in which it was born. When unified with an older one, it takes the smaller level (`bind`). At the end of a `let` exactly those with a larger level are free to be generalised. The obvious alternative, searching the whole environment, is much slower.

**`fn x => let y = x in y`**: here y must *not* be generalised, since its type belongs to x. The levels do it right: the unknown of x has a smaller level.

**`(fn id => id id) (fn x => x)`** is refused, although `let id = … in id id` is accepted: parameters of functions are never generic. This is the border of Hindley–Milner; beyond it inference is undecidable, and annotations are needed.

**No annotation anywhere**, and yet each function gets the *most general* type possible: that's a theorem (principal types), and one of the most beautiful results of computer science.
:::
