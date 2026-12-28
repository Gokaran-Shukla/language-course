---
title: "The Interpreter: Making It Run"
part: Part III · Making It Run
focus: ★★ Core
time: 7 h
summary: Your language comes to life. Walk over the tree and do what it says. Variables live in environments, blocks are nested environments, a function is a piece of tree with a memory. Return, break and continue as signals; closures in a single line; recursion, and what happens when it never ends. And why this way is slow. Project - an interpreter for a language with functions as values.
---

## 7.1 Evaluate and execute

Two functions that call each other:

- `expr(node, env)` gives the **value** of an expression.
- `stmt(node, env)` **does** something; it returns no value, but perhaps a signal (Section 7.4).

`env` is the **environment**: which name has which value? For each kind of node there's one method. The whole of Ember's interpreter ([interp.py](https://github.com/Gokaran-Shukla/language-course/blob/main/ember/interp.py)) is 225 lines, and most methods have one or two:

```python norun
def x_If(self, n, env):    return self.block(n.a, env) if self.expr(n.cond, env) else self.block(n.b, env)
def x_List(self, n, env):  return [self.expr(x, env) for x in n.items]
def x_Lambda(self, n, env): return Function(n, {v.id: env[v.id] for v in n.captures})
```

We borrow a lot from Python: its numbers, lists and texts become ours. Only where the meaning differs we must be careful: whole numbers with 64 bits, division towards zero (Module 2).

## 7.2 Scopes

```ember
let x = 1
fn show() { print("outside:", x) }
fn main() {
    let x = 2
    if x > 1 { let x = 3; print("in the block:", x) }
    print("in main:", x)
    show()
}
```

Each block opens a new environment that knows its parent. Looking up a name: here? If not, ask the parent, and so on. This is **lexical scope**: what a name means can be seen from the *text*. The function `show` sees the outer x, no matter from where it's called.

(The alternative, **dynamic scope**, where `show` would see the x of its *caller*, was common in early Lisps and lives on in shell scripts. It makes functions unpredictable.)

:::exercise Environments
Write a class `Env(parent=None)` with `define(name, value)`, `get(name)`, and `set(name, value)`, which changes an *existing* variable where it was defined. Unknown names raise `NameError`.

```python starter
class Env:
    def __init__(self, parent=None): self.vars = {}
    def define(self, name, value): self.vars[name] = value
    def get(self, name): return self.vars[name]
    def set(self, name, value): self.vars[name] = value
```

```python solution
class Env:
    def __init__(self, parent=None): self.vars, self.parent = {}, parent
    def define(self, name, value): self.vars[name] = value
    def find(self, name):
        e = self
        while e is not None:
            if name in e.vars: return e
            e = e.parent
        raise NameError(name)
    def get(self, name): return self.find(name).vars[name]
    def set(self, name, value): self.find(name).vars[name] = value
```

```python tests
g = Env(); g.define("x", 1); inner = Env(g); inner.define("y", 2)
check(inner.get("x") == 1 and inner.get("y") == 2, "look here, then outside")
inner.set("x", 5)
check(g.get("x") == 5 and "x" not in inner.vars, "set changes the variable where it lives")
inner.define("x", 9)
check(inner.get("x") == 9 and g.get("x") == 5, "a new variable hides the outer one")
for f in (lambda: g.get("y"), lambda: g.set("nope", 1)):
    try: f(); check(False, "unknown name")
    except NameError: check(True, "unknown name")
```

**Line by line.** `define` and `set` are different things: that's why `let x = 1` and `x = 1` should look different in the language. Python mixes them, and needs the words `global` and `nonlocal` as a repair. `find` walks outwards along the chain.
:::

**Faster**: the checker (Module 9) knows already for each name which variable is meant. So Ember gives each variable a number, and the chain isn't needed at run time.

## 7.3 Functions, and functions as values

A call does four things: calculate the arguments (from left to right), make a **new** environment, bind the parameters, execute the body.

*Whose* child is the new environment? Not the caller's, but that of the place where the function was *defined*. So a function value consists of two things: the **code** and the **environment** of its birth. This pair is called a **closure**.

```ember
fn counter_from(start: int) -> fn(int) -> int { |step| start + step }

let a = counter_from(10)
let b = counter_from(100)
print(a(1), b(1), a(2))
```

When `a` is called, `counter_from` has long finished; but its `start` lives on, because the closure holds it. A stack alone isn't enough for this: captured values must survive (Module 14).

**Copy or share?** If a captured variable changes later, what does the closure see? In JavaScript and Python: the new value (the *variable* is captured). In Ember: the old one (the *value* is copied), and assigning to it is forbidden. The first is more powerful, the second has fewer surprises; the classic trap:

```python
fs = []
for i in range(3): fs.append(lambda: i)
print([f() for f in fs], "in Python all three share one variable i")
```

:::quiz single
What does the Ember program `var n = 1` … `let f = |x: int| x + n` … `n = 100` … `print(f(1))` print inside a function?
- [x] 2, because the lambda copied n when it was made
- [ ] 101
- [ ] An error
- [ ] 100
> The copy is made when the lambda expression is evaluated, not when it's called.
:::

## 7.4 Return, break, continue

`return` in the middle of three nested loops must leave them all. Two ways:

- **Exceptions**: `raise Return(value)`, caught by the call. Simple, but slow in most languages.
- **Signals**: each `stmt` returns NEXT, BREAK, CONTINUE or RETURN; blocks and loops look at it. A block stops at the first signal that isn't NEXT and passes it on; a loop swallows BREAK and CONTINUE; a call swallows RETURN.

Ember uses signals, and exceptions only for the rare case of a `return` inside an expression.

:::exercise Signals
Statements are tuples: `("say", x)` appends x to `out`; `("if", f, block)`; `("loop", block)`: forever; `("break",)`, `("continue",)`, `("return", x)`. `f` is a Python function of the dictionary `env`; `("do", f)` calls f(env). Write `run(block, env, out)`: returns `("next",)`, `("break",)`, `("continue",)` or `("return", x)`.

```python starter
def run(block, env, out):
    for s in block:
        if s[0] == "say": out.append(s[1])
        elif s[0] == "do": s[1](env)
        elif s[0] == "if" and s[1](env): run(s[2], env, out)
        elif s[0] == "return": return s
    return ("next",)
```

```python solution
def run(block, env, out):
    for s in block:
        k, r = s[0], ("next",)
        if k == "say": out.append(s[1])
        elif k == "do": s[1](env)
        elif k == "if":
            if s[1](env): r = run(s[2], env, out)
        elif k == "loop":
            while True:
                r = run(s[1], env, out)
                if r[0] == "break": r = ("next",); break
                if r[0] == "return": break
        else: r = s                                         # break, continue and return are signals themselves
        if r[0] != "next": return r
    return ("next",)
```

```python tests
def up(e): e["n"] = e.get("n", 0) + 1
out = []
r = run([("loop", [("do", up), ("if", lambda e: e["n"] == 2, [("continue",)]), ("say", "x"), ("if", lambda e: e["n"] > 3, [("break",)])]), ("say", "end")], {}, out)
check(out == ["x", "x", "x", "end"] and r == ("next",), "break leaves the loop, continue only the round")
out = []
r = run([("loop", [("loop", [("return", 7)])]), ("say", "never")], {}, out)
check(r == ("return", 7) and out == [], "return leaves two loops and the block")
check(run([("break",)], {}, []) == ("break",), "outside of a loop the signal comes out: the parser or checker must forbid it")
```

**Line by line.** The key is the last line of the loop over the statements: *any* signal except "next" ends the block and is passed outwards. The starter calls `run` for the `if` but forgets its result: then a `return` inside an `if` would have no effect, the most common mistake in first interpreters.
:::

## 7.5 Recursion without end

`fn f(n: int) -> int { f(n + 1) }`: each call needs a new environment, and in our interpreter also several calls of Python functions. Count the depth and stop with a clear message before Python crashes. Ember's tree walker allows 1500 nested calls, its bytecode machine 100 000, because there calls don't use Python's own stack.

**Tail calls.** If the last thing a function does is a call, its environment isn't needed any more: one could reuse it, and the recursion becomes a loop. Scheme guarantees this; Ember leaves it to the C compiler, without a promise.

## 7.6 Why is this slow?

Compare for `a + b`: the machine needs one instruction of 0.3 ns. Our walker: look up the method for "Bin", call it, look up the operator, evaluate two names with a dictionary each, test the types, add, wrap to 64 bits: about 1 µs, 3000 times as much. Where does it go? Into *deciding again and again what's already known*: that this node is an addition, that a and b are whole numbers. All further engines are ways to decide it only **once**.

:::quiz multi
What belongs to a closure?
- [x] The code of the function
- [x] The values (or variables) from its surroundings that it uses
- [ ] The place from which it's called
- [ ] A copy of the whole program
> It needs exactly what it can't get in another way.
:::

## Challenge questions

1. **Order of evaluation.** `f(a(), b())`: Ember calculates a() first. C leaves the order open. What are the arguments for each choice?

:::answer Answer
Open order lets the compiler choose what's cheapest: on some machines arguments were pushed from right to left; registers can be used better. But if a() and b() both print or change the same variable, the result depends on the compiler: a source of bugs that appear years later with a new version. A modern optimiser can prove in most cases that two pieces don't influence each other, and exchange them anyway: so the freedom hardly gains anything. Java, C#, JavaScript, Go (mostly), Rust and Ember fix the order. The rule: undefined behaviour is a loan that the users pay back.
:::

2. **A debugger for free.** How can one build a debugger that steps *backwards* on a tree-walking interpreter in 30 lines?

:::answer Answer
Before every statement the interpreter calls a hook with the node and the environment. The debugger records the line, the names and values as text, the call stack and the amount of output so far. After the run (or 3000 steps) one simply leafs through this film, forwards and backwards. That's exactly how the debugger in [Ember Studio](../studio.html?tab=debug) works (`Debugger` in tools.py). It costs memory proportional to the steps; professional time-travel debuggers (rr) record only the inputs and run the program again up to the wanted place.
:::

## Plan your project: an interpreter with first-class functions

Use the parser from Module 4's project (here in a shortened form) and make Spark run.

**What to build.** (1) Environments. (2) All statements with signals. (3) Closures that capture *variables*, as in JavaScript: so a counter with memory is possible. (4) Built-in functions written in Python. (5) Error messages for unknown names, wrong numbers of arguments, and calls of things that aren't functions.

**Milestones.** Fibonacci works; a counter closure counts; `map` written in Spark itself works; a wrong call gives a clear message.

:::answer Full solution with line-by-line explanation
```python
import re, time

KEY = {"fn", "let", "if", "else", "while", "return"}
POWER = {"==": 4, "<": 4, ">": 4, "+": 9, "-": 9, "*": 10, "/": 10, "%": 10}

def lex(src):
    out = []
    for n, m in enumerate(src.split("\n"), 1):
        for num, name, text, op in re.findall(r'(\d+)|([A-Za-z_]\w*)|"([^"]*)"|(==|[-+*/%<>=(){}\[\],;])', m):
            out.append(("num", int(num), n) if num else (name if name in KEY else "name", name, n) if name else (op, op, n) if op else ("text", text, n))
    return out + [("eof", "", n)]

class Parser:
    def __init__(self, src): self.t, self.i = lex(src), 0
    def at(self, k): return self.t[self.i][0] == k
    def next(self): self.i += 1; return self.t[self.i - 1][1]
    def expect(self, k):
        if not self.at(k): raise SyntaxError(f"line {self.t[self.i][2]}: expected {k}, found {self.t[self.i][1]!r}")
        return self.next()
    def many(self, close, item):
        out = []
        while not self.at(close):
            out.append(item())
            if self.at(","): self.next()
        self.next(); return out
    def program(self):
        out = []
        while not self.at("eof"): out.append(self.stmt())
        return out
    def block(self): self.expect("{"); return self.many("}", self.stmt)
    def stmt(self):
        line = self.t[self.i][2]
        if self.at("while"): self.next(); return ("while", self.expr(), self.block())
        if self.at("if"):
            self.next(); c, a, b = self.expr(), self.block(), []
            if self.at("else"): self.next(); b = [self.stmt()] if self.at("if") else self.block()
            return ("if", c, a, b)
        if self.at("return"): self.next(); return ("return", self.expr())
        if self.at("let"): self.next(); n = self.next(); self.expect("="); return ("let", n, self.expr())
        if self.at("fn") and self.t[self.i + 1][0] == "name": self.next(); n = self.next(); return ("let", n, self.function(n))
        e = self.expr()
        if self.at("="): self.next(); return ("set", e, self.expr(), line)
        return ("do", e)
    def function(self, name): self.expect("("); return ("fn", name, self.many(")", lambda: self.expect("name")), self.block())
    def expr(self, least=0):
        a = self.operand()
        while POWER.get(self.t[self.i][0], -1) > least: line = self.t[self.i][2]; op = self.next(); a = ("bin", op, a, self.expr(POWER[op]), line)
        return a
    def operand(self):
        k, v, line = self.t[self.i]; self.i += 1
        if k == "num" or k == "text": a = ("const", v)
        elif k == "name": a = ("var", v, line)
        elif k == "(": a = self.expr(); self.expect(")")
        elif k == "[": a = ("list", self.many("]", self.expr))
        elif k == "fn": a = self.function("a lambda")
        else: raise SyntaxError(f"line {line}: did not expect {v!r}")
        while self.t[self.i][0] in ("(", "[") and self.t[self.i][2] == self.t[self.i - 1][2]:     # a call must begin in the same line
            line = self.t[self.i][2]
            if self.next() == "(": a = ("call", a, self.many(")", self.expr), line)
            else: a = ("index", a, self.expr(), line); self.expect("]")
        return a

class Env:
    def __init__(self, parent=None): self.vars, self.parent = {}, parent
    def find(self, name, line):
        e = self
        while e:
            if name in e.vars: return e.vars
            e = e.parent
        raise NameError(f"line {line}: '{name}' is unknown")

class Closure:
    def __init__(self, name, params, body, env): self.name, self.params, self.body, self.env = name, params, body, env

def expr(n, env):
    k = n[0]
    if k == "const": return n[1]
    if k == "var": return env.find(n[1], n[2])[n[1]]
    if k == "bin":
        a, b = expr(n[2], env), expr(n[3], env); op = n[1]
        if op == "==": return a == b
        if type(a) is not type(b): raise TypeError(f"line {n[4]}: '{op}' with {type(a).__name__} and {type(b).__name__}")
        return a + b if op == "+" else a - b if op == "-" else a * b if op == "*" else a // b if op == "/" else a % b if op == "%" else a < b if op == "<" else a > b
    if k == "list": return [expr(x, env) for x in n[1]]
    if k == "index": return expr(n[1], env)[expr(n[2], env)]
    if k == "fn": return Closure(n[1], n[2], n[3], env)                     # the closure: code and the environment of its birth
    f = expr(n[1], env); args = [expr(a, env) for a in n[2]]
    if callable(f): return f(*args)
    if not isinstance(f, Closure): raise TypeError(f"line {n[3]}: {f!r} is not a function")
    if len(args) != len(f.params): raise TypeError(f"line {n[3]}: {f.name} needs {len(f.params)} arguments, found {len(args)}")
    inner = Env(f.env); inner.vars.update(zip(f.params, args))              # child of the birth place, not of the caller
    r = block(f.body, inner)
    return r[1] if r else None

def block(ss, env):
    for s in ss:
        k = s[0]; r = None
        if k == "let": env.vars[s[1]] = expr(s[2], env)
        elif k == "set":
            v = expr(s[2], env); t = s[1]
            if t[0] == "var": env.find(t[1], s[3])[t[1]] = v
            else: expr(t[1], env)[expr(t[2], env)] = v
        elif k == "do": expr(s[1], env)
        elif k == "if": r = block(s[2] if expr(s[1], env) else s[3], Env(env))
        elif k == "while":
            while r is None and expr(s[1], env): r = block(s[2], Env(env))
        else: r = ("return", expr(s[1], env))
        if r: return r                                                       # the only signal of this language
    return None

def run(src):
    env = Env(); env.vars.update(print=lambda *a: print(*a), len=len, push=lambda l, x: l.append(x), text=str)
    try: block(Parser(src).program(), env)
    except (SyntaxError, NameError, TypeError) as e: print("error:", e)

run('''
fn fib(n) { if n < 2 { return n } return fib(n - 1) + fib(n - 2) }
print("fib(15) =", fib(15))

fn counter() { let n = 0  return fn() { n = n + 1  return n } }
let a = counter()  let b = counter()
a() a()
print("two counters:", a(), b())

fn map(xs, f) { let out = []  let i = 0  while i < len(xs) { push(out, f(xs[i]))  i = i + 1 }  return out }
let k = 10
print(map([1, 2, 3], fn(x) { return x * k }))
fn compose(f, g) { return fn(x) { return g(f(x)) } }
print("composed:", compose(fn(x) { return x + 1 }, fn(x) { return x * x })(4))
''')
run("let x = 3\nprint(x(1))"); run("fn f(a, b) { return a }\nf(1)"); run("print(1 + \"a\")"); run("fn f() { return zz }\nf()")
t = time.perf_counter(); run("fn fib(n) { if n < 2 { return n } return fib(n - 1) + fib(n - 2) }\nfib(18)"); print(f"fib(18): {(time.perf_counter() - t) * 1000:.0f} ms")
```

**`Closure`** is one line: name, parameters, body, and `env`, the environment in which the `fn` expression was evaluated.

**`inner = Env(f.env)`** is the most important line of the program. With `Env(env)` instead, the language would have dynamic scope, and the counter wouldn't work.

**The counters.** Each call of `counter` makes a new environment with its own `n`; the returned function keeps it alive. Two counters count independently: an object with a private field, made of nothing but functions.

**`block`** returns `None` or the signal `("return", value)`. The `while` loop checks it in its condition.

**The time**: some thousand calls take many milliseconds. Remember the number: Module 13 will do the same calculation a hundred times faster.
:::
