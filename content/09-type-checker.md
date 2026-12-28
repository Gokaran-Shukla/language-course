---
title: "The Type Checker"
part: Part IV · Types
focus: ★★ Core
time: 6 h
summary: A checker is a second interpreter that calculates with types instead of values. It finds mistakes before the program runs, explains them, and gives the later stages the knowledge they need for speed. Scopes and symbols, rules written as code, functions, records, definite returns, and what a type system promises. Project - a type checker for a small language.
---

## 9.1 Calculating with types

An interpreter asks "which *value* does `a + b` have?" A checker asks "which *type*?" It walks over the same tree, but `int + int` gives `int`, no matter which numbers. Each part of the program is visited only once, also the branches that are rarely taken: therefore it finds mistakes that no test has found.

```ember error
fn price(kind: str) -> float {
    if kind == "child" { 5.0 }
    else if kind == "adult" { 9.5 }
    else { "unknown" }          // only a very unlucky user would have found this
}
print(price("adult"))
```

What do types give us?

1. **Safety**: a number is never called as a function.
2. **Documentation** that can't become out of date.
3. **Speed**: `a + b` with two ints becomes *one* machine instruction, without any question at run time (Module 17).
4. **Tools**: completion after a dot, safe renaming (Module 22).

## 9.2 Rules

In books rules look like this:

$$\frac{\Gamma\vdash a:\texttt{int}\qquad \Gamma\vdash b:\texttt{int}}{\Gamma\vdash a<b:\texttt{bool}}$$

Read it from below: "a < b has the type bool, *if* above the line: a is an int and b is an int". Γ (gamma) is the table of the known names. As code:

```python norun
if n.op == "<":
    want(infer(n.left), INT); want(infer(n.right), INT)
    return BOOL
```

The two notations say the same. If you can read one, you can read the other.

:::exercise The first rules
Types are the texts `"int"`, `"float"`, `"bool"`, `"str"`. Expressions: Python values `3`, `2.5`, `True`, `"x"` stand for themselves; `("var", name)`; `("+", a, b)` for two ints, two floats or two strs; `("<", a, b)` for two equal numbers types; `("and", a, b)`; `("if", c, a, b)`: both branches must have the same type. Write `infer(e, env)`, which raises `TypeError` for wrong ones. Careful: in Python `True` is also an `int`.

```python starter
def infer(e, env):
    if isinstance(e, int): return "int"
    if isinstance(e, str): return "str"
```

```python solution
def infer(e, env):
    if isinstance(e, bool): return "bool"
    if isinstance(e, int): return "int"
    if isinstance(e, float): return "float"
    if isinstance(e, str): return "str"
    if e[0] == "var":
        if e[1] not in env: raise TypeError(f"{e[1]} is unknown")
        return env[e[1]]
    ts = [infer(x, env) for x in e[1:]]
    if e[0] == "if":
        if ts[0] != "bool": raise TypeError(f"the condition is {ts[0]}, not bool")
        if ts[1] != ts[2]: raise TypeError(f"the branches differ: {ts[1]} and {ts[2]}")
        return ts[1]
    allowed = {"+": ("int", "float", "str"), "<": ("int", "float"), "and": ("bool",)}[e[0]]
    if ts[0] != ts[1] or ts[0] not in allowed: raise TypeError(f"{e[0]} doesn't work with {ts[0]} and {ts[1]}")
    return "bool" if e[0] == "<" else ts[0]
```

```python tests
env = {"n": "int", "s": "str", "ok": "bool"}
check(infer(("+", ("var", "n"), 1), env) == "int", "n + 1")
check(infer(("if", ("<", ("var", "n"), 3), "a", ("+", ("var", "s"), "b")), env) == "str", "if has a type")
check(infer(True, env) == "bool", "True is a bool")
for name, bad in {"int + str": ("+", 1, "a"), "int + float": ("+", 1, 2.0), "a number as condition": ("if", 1, 2, 3), "two different branches": ("if", True, 1, "a"), "bool < bool": ("<", True, False), "unknown name": ("var", "zz")}.items():
    try: infer(bad, env); check(False, name)
    except TypeError: check(True, name)
```

**Line by line.** First the types of the parts, then the rule of the operation. Both branches of the `if` are checked although at run time only one will be executed: that's the price of safety: `if true { 1 } else { "a" }` is harmless but refused.
:::

## 9.3 Synthesis and checking

Two directions of information:

- **From below**: `3` is an int, so `3 + x` … (synthesis).
- **From above**: `let xs: [int] = []`: the empty list learns from outside what it contains (checking).

Ember combines both (**bidirectional**): `expr(node, want)` has an optional wish. Lambdas profit most: in `map(xs, |x| x + 1)` nobody has written the type of x; it comes from the type of `xs`.

## 9.4 Symbols

For each name the checker creates a **symbol**: name, type, changeable or not, place of definition, used or not. Then:

- unknown names → error with a suggestion (Module 5)
- assigning to a `let` → error
- never used → warning
- each *use* in the tree gets a link to its symbol: afterwards nobody has to search for names again.

**Order.** Functions may call each other in any order. So two passes: first collect all signatures, then check the bodies.

**Zonking** (yes, that's the word used by experts): types that were unknown at first and found later are filled in at the end everywhere in the tree.

:::quiz single
Why does a program with mutually recursive functions need two passes over the declarations?
- [x] While checking the first body, the type of the second function must already be known
- [ ] The first pass finds the spelling mistakes
- [ ] Because of the speed
- [ ] So that errors are found twice
> C has only one pass, that's why it needs "prototypes" in advance.
:::

## 9.5 Functions, and the way to the end

At a call: the number of arguments, then each type against the parameter. In the body: every `return` against the promised result. And: does *every* path return something?

```ember error
fn sign(x: int) -> int {
    if x > 0 { return 1 }
    if x < 0 { return -1 }
}
print(sign(5))
```

A small analysis answers it: `return` and `panic` end; an `if` ends if *both* branches do; `while true` without a `break` never comes to its end. Such an expression gets a special type, **never**, which fits everywhere: so `let x = if ok { 3 } else { panic("no") }` works.

:::exercise Does every path return?
Statements: `("return",)`, `("say",)`, `("break",)`, `("if", a, b)` with two blocks, `("while", body)` with an unknown condition, `("forever", body)`. Write `ends(block)`: True if control can never run past the end of the block (because it returned or loops forever). Also write `dead(block)`: the number of statements directly in this block that can never be reached.

```python starter
def ends(block):
    return bool(block) and block[-1][0] == "return"

def dead(block):
    return 0
```

```python solution
def has_break(block):
    return any(s[0] == "break" or (s[0] == "if" and (has_break(s[1]) or has_break(s[2]))) for s in block)

def leaves(s):
    k = s[0]
    if k in ("return", "break"): return True                      # what follows directly isn't reached
    if k == "if": return any(map(leaves, s[1])) and any(map(leaves, s[2]))
    if k == "forever": return not has_break(s[1])
    return False

def ends(block):
    return any(leaves(s) for s in block) and not has_break(block)

def dead(block):
    for i, s in enumerate(block):
        if leaves(s): return len(block) - i - 1
    return 0
```

```python tests
R, S, B = ("return",), ("say",), ("break",)
check(ends([S, R]) and not ends([R, S]) is True or ends([R, S]), "return anywhere ends the block")
check(ends([("if", [R], [S, R])]), "both branches return")
check(not ends([("if", [R], [])]), "one branch runs on")
check(not ends([("while", [R])]), "a while loop may run zero times")
check(ends([("forever", [S])]) and not ends([("forever", [("if", [B], [])])]), "forever: only without a break")
check(ends([("forever", [("while", [B])])]), "this break belongs to the inner loop")
check(dead([S, R, S, S]) == 2 and dead([S, ("if", [R], []), S]) == 0, "code after a return")
```

**Line by line.** `leaves` asks for one statement: does control go on behind it? An `if` leaves if both branches do. `has_break` doesn't look into inner loops, because their breaks don't concern us. The analysis is **conservative**: when unsure it says "may run on". So correct programs are sometimes refused (`if x > 0 { return 1 } else if x <= 0 { return 2 }`), but no wrong one is accepted.
:::

## 9.6 What does a type system promise?

"Well-typed programs can't go wrong" (Robin Milner, 1978). More precisely: whoever passes the checker never reaches a state for which there's no rule, such as adding a number to a function. The proof has two halves: **progress** (a well-typed program is finished or can make a step) and **preservation** (after the step it's still well-typed).

Not promised: that the *result* is right, that no index is outside of its list, that the program ends. Richer systems can promise some of that; the price is more work for the programmer. And no checker can be perfect: whether a branch is ever reached is in general undecidable (Turing), so every safe checker refuses some harmless programs.

:::quiz multi
Which mistakes does Ember's type checker find before the run?
- [x] A function called with two arguments instead of three
- [x] A forgotten variant in a match
- [ ] An index beyond the end of a list
- [x] The result of `len(xs)` used as a text
> The index depends on values. There are languages (Idris, Lean) whose types contain values: there even that can be proved.
:::

## Challenge questions

1. **int and float.** Ember refuses `1 + 2.5`; C, Java and Python convert silently. Arguments?

:::answer Answer
For converting: mathematicians expect it, and formulas like `2 * x` with a float x are common. Against: 64-bit ints above $2^{53}$ lose digits silently; `1 / 2 * x` is 0 in C because the division was done with whole numbers first, a mistake that has cost students of all generations hours; overloads and inference become more complicated. A middle way: *literals* adapt (Go, Haskell, Rust partly): `2 * x` works, because the 2 has no fixed type yet; two *variables* must be converted explicitly. In Ember a hint says "write 2.0 or float(n)". Adding adaptable literals is a good exercise: in the checker a literal gets a type variable with the bound Num (Module 10).
:::

2. **Is a list of cats a list of animals?** In a language with classes, Cat is a kind of Animal. May I pass a `[Cat]` where a `[Animal]` is expected?

:::answer Answer
If the function only *reads*: yes (covariance). If it *writes* (it pushes a Dog): no, afterwards my list of cats contains a dog. For function types it's reversed at the parameters: where a `fn(Cat)` is expected I may pass a `fn(Animal)`, because it can do more (contravariance). Java decided for arrays "yes" and must therefore check every write at run time (ArrayStoreException); for generics "no", unless you write `? extends`. Kotlin and C# let the author of the type declare it (`out`, `in`). Ember has no subtypes and thus no problem: many modern designs do without inheritance exactly for that reason.
:::

## Plan your project: a checker for a whole language

A language with `let`/`var`, functions, records and loops. The checker should report *several* errors, with suggestions, and warnings.

**What to build.** (1) Types: basic ones, lists, functions, records. (2) Two passes. (3) Bidirectional checking for `[]` and lambdas. (4) The type "error", which silences follow-up messages. (5) Unused variables and missing returns.

**Milestones.** The correct program passes and shows the inferred types; the program with seven mistakes gets exactly seven messages.

:::answer Full solution with line-by-line explanation
```python
import difflib, re

INT, FLOAT, BOOL, STR, UNIT, ERROR = "int", "float", "bool", "str", "nothing", "?"          # ? fits everything
show = lambda t: t if isinstance(t, str) else f"[{show(t[1])}]" if t[0] == "list" else f"fn({', '.join(map(show, t[1]))}) -> {show(t[2])}"

def same(a, b):
    if ERROR in (a, b): return True
    if isinstance(a, str) or isinstance(b, str): return a == b
    return a[0] == b[0] and (same(a[1], b[1]) if a[0] == "list" else len(a[1]) == len(b[1]) and all(map(same, a[1], b[1])) and same(a[2], b[2]))

class Checker:
    """Expressions: numbers, True, 'text' as ("text", s), ("var", x), (op, a, b), ("call", f, args), ("list", items), ("field", e, f), ("new", S, {f: e}), ("lambda", params, e)
       Statements (line, kind, ...): let/var name type|None e; set name e; if c a b; while c body; for x list body; return e; do e; fn name params result body; struct name fields"""
    def __init__(self): self.messages, self.structs, self.scopes, self.found = [], {}, [{}], {}
    def say(self, text, level="error"): self.messages.append((self.line, level, text)); return ERROR
    def want(self, got, t, what):
        if not same(got, t): self.say(f"{what} must be {show(t)}, but it is {show(got)}")
    def define(self, name, t, var=False):
        if name in self.scopes[-1]: self.say(f"'{name}' is already defined here")
        self.scopes[-1][name] = [t, var, False, self.line]; self.found.setdefault(name, t)
    def find(self, name):
        for s in reversed(self.scopes):
            if name in s: s[name][2] = True; return s[name]
        near = difflib.get_close_matches(name, [n for s in self.scopes for n in s], 1)
        self.say(f"'{name}' is unknown" + (f"; did you mean '{near[0]}'?" if near else ""))
        self.scopes[-1][name] = [ERROR, True, True, 0]                       # say it only once
        return self.scopes[-1][name]
    def close(self):
        for n, (t, _, used, line) in self.scopes.pop().items():
            if not used and n[0] != "_": self.messages.append((line, "warning", f"'{n}' is never used"))

    def expr(self, e, want=None):
        if isinstance(e, bool): return BOOL
        if isinstance(e, int): return INT
        if isinstance(e, float): return FLOAT
        k = e[0]
        if k == "text": return STR
        if k == "var": return self.find(e[1])[0]
        if k == "list":
            item = want[1] if want and want[0] == "list" else None           # the wish from above goes on to the elements
            for x in e[1]:
                t = self.expr(x, item)
                if item is None: item = t
                else: self.want(t, item, "each element")
            return ("list", item) if item else self.say("the type of this empty list is unknown; write it: let xs: [int] = []")
        if k == "lambda":
            if not want or want[0] != "fn" or len(want[1]) != len(e[1]): return self.say("the types of this lambda's parameters can't be found here")
            self.scopes.append(dict((p, [t, False, True, self.line]) for p, t in zip(e[1], want[1])))
            t = self.expr(e[2], want[2]); self.close(); return ("fn", want[1], t)
        if k == "call":
            f = self.expr(e[1])
            if f == ERROR: [self.expr(a) for a in e[2] if not (isinstance(a, tuple) and a[0] == "lambda")]; return ERROR
            if f[0] != "fn": return self.say(f"this is a {show(f)}, not a function")
            if len(f[1]) != len(e[2]): return self.say(f"this function needs {len(f[1])} arguments, found {len(e[2])}")
            for i, (a, t) in enumerate(zip(e[2], f[1]), 1): self.want(self.expr(a, t), t, f"argument {i}")
            return f[2]
        if k == "field":
            t = self.expr(e[1])
            if t == ERROR: return ERROR
            fields = self.structs.get(t) if isinstance(t, str) else None
            if fields is None: return self.say(f"a {show(t)} has no fields")
            return fields.get(e[2]) or self.say(f"{t} has no field '{e[2]}'; it has {', '.join(fields)}")
        if k == "new":
            fields = self.structs.get(e[1])
            if fields is None: return self.say(f"the record {e[1]} is unknown")
            for f, x in e[2].items():
                if f in fields: self.want(self.expr(x, fields[f]), fields[f], f"the field {f}")
                else: self.say(f"{e[1]} has no field '{f}'")
            missing = [f for f in fields if f not in e[2]]
            if missing: self.say(f"{e[1]}: missing {', '.join(missing)}")
            return e[1]
        a, b = self.expr(e[1]), self.expr(e[2])
        if ERROR in (a, b): return BOOL if k in ("<", "==", "and", "or") else ERROR
        if k == "==": self.want(b, a, "the right side"); return BOOL
        if k in ("and", "or"): self.want(a, BOOL, f"the left side of '{k}'"); self.want(b, BOOL, f"the right side of '{k}'"); return BOOL
        if a != b or a not in ((INT, FLOAT, STR) if k == "+" else (INT, FLOAT)): return self.say(f"'{k}' doesn't work with {show(a)} and {show(b)}")
        return BOOL if k == "<" else a

    def block(self, ss, result):
        """Returns True if the end of the block is never reached."""
        self.scopes.append({}); done = False
        for s in ss:
            self.line = s[0]
            if done: self.say("this is never reached", "warning"); done = False
            done = self.stmt(s, result) or done
        self.close(); return done
    def stmt(self, s, result):
        k = s[1]
        if k in ("let", "var"):
            t = self.expr(s[4], s[3])
            if s[3]: self.want(t, s[3], "this value"); t = s[3]
            self.define(s[2], t, k == "var")
        elif k == "set":
            sym = self.find(s[2]); self.want(self.expr(s[3], sym[0]), sym[0], f"the new value of '{s[2]}'")
            if not sym[1]: self.say(f"'{s[2]}' can't be changed; declare it with var")
        elif k == "if": self.want(self.expr(s[2]), BOOL, "the condition"); a = self.block(s[3], result); b = self.block(s[4], result); return a and b
        elif k == "while": self.want(self.expr(s[2]), BOOL, "the condition"); self.block(s[3], result); return s[2] is True
        elif k == "for":
            t = self.expr(s[3]); self.scopes.append({})
            if t != ERROR and t[0] != "list": t = self.say(f"for needs a list, not {show(t)}")
            self.define(s[2], ERROR if t == ERROR else t[1]); self.block(s[4], result); self.close()
        elif k == "return": self.want(self.expr(s[2], result), result, "the result"); return True
        elif k == "do": self.expr(s[2])
        return False
    def program(self, ss):
        self.line = 0; T = lambda ts: [t for _, t in ts]
        self.scopes[0].update(print=[("fn", [ERROR], UNIT), False, True, 0], map=[("fn", [("list", INT), ("fn", [INT], INT)], ("list", INT)), False, True, 0], len=[("fn", [("list", ERROR)], INT), False, True, 0])
        for s in ss:                                                          # pass 1: only the signatures
            if s[1] == "struct": self.structs[s[2]] = s[3]
            if s[1] == "fn": self.scopes[0][s[2]] = [("fn", T(s[3]), s[4]), False, True, s[0]]
        for s in ss:                                                          # pass 2: the bodies
            if s[1] == "fn":
                self.line = s[0]; self.scopes.append({}); [self.define(n, t) for n, t in s[3]]
                if not self.block(s[5], s[4]) and s[4] != UNIT: self.line = s[0]; self.say(f"'{s[2]}' can reach its end without returning a {show(s[4])}")
                self.close()
        self.block([s for s in ss if s[1] not in ("fn", "struct")], UNIT)
        return sorted(self.messages)

V = lambda n: ("var", n)
good = [(1, "struct", "Point", {"x": FLOAT, "y": FLOAT}),
        (2, "fn", "norm", [("p", "Point")], FLOAT, [(3, "return", ("+", ("*", ("field", V("p"), "x"), ("field", V("p"), "x")), ("*", ("field", V("p"), "y"), ("field", V("p"), "y"))))]),
        (5, "let", "p", None, ("new", "Point", {"x": 3.0, "y": 4.0})), (6, "let", "n", None, ("call", V("norm"), [V("p")])),
        (7, "let", "xs", ("list", INT), ("list", [])), (8, "let", "ys", None, ("call", V("map"), [V("xs"), ("lambda", ["v"], ("+", V("v"), 1))])), (9, "do", ("call", V("print"), [("<", V("n"), 30.0)])), (9, "do", ("call", V("print"), [V("ys")]))]
c = Checker(); print("good program:", c.program(good) or "no messages"); print("  found:", {n: show(c.found[n]) for n in ("p", "n", "ys")})
bad = [(1, "struct", "Point", {"x": FLOAT, "y": FLOAT}),
       (2, "fn", "sign", [("v", INT)], INT, [(3, "if", ("<", V("v"), 0), [(3, "return", -1)], [])]),
       (5, "let", "count", None, 3), (6, "set", "count", 4), (7, "let", "p", None, ("new", "Point", {"x": 1})),
       (8, "do", ("call", V("print"), [("+", V("cout"), 1)])), (9, "do", ("call", V("print"), [V("cout")])),
       (10, "do", ("call", V("sign"), [("text", "a")])), (11, "do", ("call", V("print"), [("field", V("p"), "z")])), (12, "let", "unused", None, ("list", [1, 2]))]
for line, level, text in Checker().program(bad): print(f"  line {line}: {level}: {text}")
```

**`same`** lets the type `?` fit everything: so the unknown `cout` in line 8 is reported once, and neither `+ 1` nor line 9 adds noise.

**`expr(e, want)`** is the bidirectional checker: only lists, lambdas and records use the wish. `map(xs, |v| v + 1)` works because the parameter type of `map` is passed down.

**`define` / `find` / `close`** are the symbols. A name that's unknown is entered with the type `?`: only one message.

**`stmt` returns True** if control doesn't go on. `while` with the literal condition `True` counts as endless (without looking for breaks: this small language has none).

**`program`** makes the two passes; so functions may be used before their definition.

**From here to Ember's checker** two things are missing: types with *variables*, and the completeness of matches. The first comes now.
:::
