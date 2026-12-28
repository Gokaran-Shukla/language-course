---
title: "Bytecode and a Virtual Machine"
part: Part V · A Machine of Your Own
focus: ★★ Core
time: 7 h
summary: Instead of walking over a tree again and again, translate it once into a flat list of small instructions for a machine that you invent yourself. Stack or registers, jumps, calls with frames, closures without environments, and combined instructions for what happens most often. Python, Java and Lua work like this. Project - a compiler and a machine for functions, loops and lists.
---

## 12.1 Why another form?

The tree walker decides anew in every round what kind of node it has before it. **Bytecode** is the tree after all decisions: a row of numbers, each an instruction with an argument. It's also compact, can be saved in a file, and lies in memory one behind the other, as processors like it.

```text
while i < n { s = s + i; i = i + 1 }

 4  get2  i, n         8  get2  s, i        11  inc  i +1
 5  jz_lt -> 14        9  addi              12  jmp  -> 4
                      10  set   s
```

See your own program in the [Studio, tab "Bytecode"](../studio.html?tab=bytecode).

## 12.2 In between: the core language

Ember has 30 kinds of nodes, some complicated (`match`, `for`, lambdas, text with `{ }`). It would be a pity to teach each back end all of them. So first a step called **lowering** translates into a tiny **core language**: only variables with numbers, simple operations, `if`, `loop`, calls. All types are known, all generic functions copied, all patterns turned into tests.

| Ember | Core |
|---|---|
| `for x in xs { … }` | a counter, a `loop`, an element access |
| `a and b` | `if a { b } else { false }` |
| `"n = {n}"` | concat("n = ", str(n)) |
| `match` | tests of the tag, nested `if`s |
| `xs[f()] += 1` | a helper variable for f(), then read and write |

Five back ends × 30 nodes would be 150 translations; with the core in the middle it's 30 + 5 × 12.

:::quiz single
In `xs[f()] += 1`, why does the lowering need a helper variable?
- [x] The index is needed twice, for reading and writing, but f() may run only once
- [ ] Because of the speed
- [ ] Lists can't be changed directly
- [ ] To please the type checker
> If f() prints something or counts, the double call would be visible. Such details separate a correct compiler from an almost correct one.
:::

## 12.3 Stack or registers?

**Stack machine**: operands lie on a pile. `get a; get b; add; set c`. Easy to generate (Module 1), short instructions, but many of them. Python, Java, WebAssembly, Ember.

**Register machine**: `add c, a, b`: one instruction, but longer. Fewer steps, so less decoding. Lua, Dalvik (Android), and all real processors.

Measurements usually show register machines faster by a third or so in interpreters. For compilers to machine code it doesn't matter, because the bytecode is only a means of transport.

## 12.4 Jumps and labels

`if` and `while` become jumps. While generating, the target often isn't known yet. Two ways: backpatching (Module 1), or **labels**: first write `jump L3` and a marker `L3:`, and at the end replace all labels by places in a second pass.

A classic little trick for loops: test at the *end*, then each round needs one jump instead of two:

```text
      test, if false goto end
top:  body
      test, if true goto top
end:
```

:::exercise Resolve the labels
The code is a list of `(op, argument)`; `("label", 3)` marks a place and disappears; the jumps `"jmp"`, `"jz"`, `"jnz"` have a label as argument. Write `resolve(code)`: the list without labels, with places as arguments. In addition: a jump to a `jmp` should go directly to its final target (**jump threading**); mind endless circles.

```python starter
def resolve(code):
    return [x for x in code if x[0] != "label"]
```

```python solution
def resolve(code):
    place, out = {}, []
    for op, a in code:
        if op == "label": place[a] = len(out)
        else: out.append((op, a))
    jumps = ("jmp", "jz", "jnz")
    def target(p):
        seen = set()
        while p < len(out) and out[p][0] == "jmp" and p not in seen: seen.add(p); p = place[out[p][1]]
        return p
    return [(op, target(place[a])) if op in jumps else (op, a) for op, a in out]
```

```python tests
c = [("get", 0), ("jz", 1), ("say", "yes"), ("jmp", 2), ("label", 1), ("say", "no"), ("label", 2), ("ret", None)]
check(resolve(c) == [("get", 0), ("jz", 4), ("say", "yes"), ("jmp", 5), ("say", "no"), ("ret", None)], "if with else")
c = [("jz", 1), ("say", 1), ("label", 1), ("jmp", 2), ("say", 2), ("label", 2), ("ret", None)]
check(resolve(c)[0] == ("jz", 4), "a jump to a jump goes straight to the end")
check(resolve([("label", 7), ("jmp", 7)]) == [("jmp", 0)], "an endless loop stays one, and the compiler doesn't hang")
check(resolve([("jmp", 1), ("say", 0), ("label", 1), ("label", 2)]) == [("jmp", 2), ("say", 0)], "a label at the very end")
```

**Line by line.** The first pass writes down where each label lands: the number of instructions so far. Two labels at the same place are no problem. `target` follows chains of jumps; `seen` protects against `L: jmp L`, which is legal code (`while true {}`).
:::

## 12.5 Calls: frames

At a call the machine must remember where to go on afterwards. It stores a **frame**: return place, the caller's variables. In Ember's machine all variables of all active functions lie on **one** stack; each function sees its own window:

```text
… | a  b | x  y  temp temp | n  m  temp …
    main    f                  g            ← the running function
                               ↑ s          s[0] = n, s[1] = m
```

The arguments that the caller pushed *become* the first variables of the callee: no copying. At the return the window disappears, and the result takes the place of the arguments.

**Closures** without environments: a function value is a small record: number of the code, then the captured values. The code receives the record itself as a hidden first parameter and reads the captured values from it. So `|x| x + n` becomes an ordinary function `f(self, x) = x + self[1]`. This step is called **closure conversion**.

:::exercise Calls
Write the machine for calls: `run(functions, name, args)`. `functions` maps names to `(number of parameters, number of variables, code)`. Instructions: `("const", v)`, `("get", i)`, `("set", i)`, `("add", 0)`, `("sub", 0)`, `("lt", 0)`, `("jz", place)`, `("jmp", place)`, `("call", name)`, `("ret", 0)`: returns the top of the stack. Don't use Python's recursion: a depth of 50 000 must work.

```python starter
def run(functions, name, args):
    n, size, code = functions[name]
    s = list(args) + [0] * (size - n); st = []; pc = 0
    while True:
        op, a = code[pc]; pc += 1
        if op == "const": st.append(a)
        elif op == "get": st.append(s[a])
        elif op == "call": st.append(run(functions, a, [st.pop()]))
        elif op == "ret": return st.pop()
```

```python solution
def run(functions, name, args):
    n, size, code = functions[name]
    s = list(args) + [0] * (size - n); st = []; pc = 0; frames = []
    while True:
        op, a = code[pc]; pc += 1
        if op == "const": st.append(a)
        elif op == "get": st.append(s[a])
        elif op == "set": s[a] = st.pop()
        elif op == "add": b = st.pop(); st[-1] += b
        elif op == "sub": b = st.pop(); st[-1] -= b
        elif op == "lt": b = st.pop(); st[-1] = int(st[-1] < b)
        elif op == "jmp": pc = a
        elif op == "jz":
            if not st.pop(): pc = a
        elif op == "call":
            frames.append((code, pc, s))
            n, size, code = functions[a]
            s = st[len(st) - n:] + [0] * (size - n); del st[len(st) - n:]; pc = 0
        elif op == "ret":
            if not frames: return st.pop()
            code, pc, s = frames.pop()
```

```python tests
fib = (1, 1, [("get", 0), ("const", 2), ("lt", 0), ("jz", 6), ("get", 0), ("ret", 0), ("get", 0), ("const", 1), ("sub", 0), ("call", "fib"), ("get", 0), ("const", 2), ("sub", 0), ("call", "fib"), ("add", 0), ("ret", 0)])
check(run({"fib": fib}, "fib", [15]) == 610, "fib(15)")
down = (1, 1, [("get", 0), ("jz", 7), ("get", 0), ("const", 1), ("sub", 0), ("call", "down"), ("ret", 0), ("const", 42), ("ret", 0)])
check(run({"down": down}, "down", [50000]) == 42, "50 000 nested calls")
diff = (2, 3, [("get", 0), ("get", 1), ("sub", 0), ("set", 2), ("get", 2), ("ret", 0)])
check(run({"diff": diff, "m": (0, 0, [("const", 9), ("const", 4), ("call", "diff"), ("ret", 0)])}, "m", []) == 5, "two arguments in the right order, and an extra variable")
```

**Line by line.** `call` saves three things (code, place, variables) and switches; `ret` restores them. The result simply stays on the common stack: there the caller expects it. So the depth is limited only by memory, not by Python's own stack.
:::

## 12.6 Peephole and superinstructions

Look at the generated code through a small window of two or three instructions and replace what can be shorter:

| Before | After |
|---|---|
| `get a; get b` | `get2 a, b` |
| `get i; const 1; addi; set i` | `inc i +1` |
| `lti; jz L` | `jz_lt L` |
| `const 5; addi` | `addc 5` |

These **superinstructions** save the most expensive part of an interpreter, the way from one instruction to the next. Ember's machine becomes about twice as fast by a dozen of them. Which ones are worth it? Count the most frequent pairs in real programs; don't guess.

:::quiz multi
What's true of bytecode?
- [x] It's independent of the processor
- [x] A loop body is decoded again in each round, but no longer searched for names
- [ ] It's always faster than machine code
- [x] It can be checked before running, so that it does nothing forbidden
> Java and WebAssembly *verify* foreign code first: does every instruction find the right types on the stack?
:::

## Challenge questions

1. **How deep is the stack?** Before the call the machine wants to know how much room a function needs. How can the compiler calculate it?

:::answer Answer
Every instruction changes the height by a known number: `get` +1, `add` −1, `call f` with n arguments −n + 1. Follow the code and note the maximum. At jumps the height must be the same on all ways to a place: with a compiler from expressions that's automatically so; a verifier for foreign code checks it by storing the height for each place at the first visit and comparing it at each further one. With the maximum known a single test at the call suffices ("is there still room?"), instead of one at every push.
:::

2. **An if inside of an expression.** `f(1, if a { return 5 } else { 2 })`: at the `return` a 1 is still lying on the stack. Is that a problem?

:::answer Answer
Not for `return`: the frame is given up as a whole, including what lies on it. But `break` inside of an argument would be one: `loop { g(1, break) }`: the 1 would stay, and in every round the stack would grow. Solutions: the compiler knows the height at the loop's beginning and inserts `pop`s before the jump; or the lowering makes sure that control flow never happens in the middle of an expression, by putting operands into variables first. Ember does the second (`exprs` in lower.py): as soon as one operand contains statements, all before it are saved in helper variables; that also keeps the order of evaluation right.
:::

## Plan your project: compiler and machine

From a tree to bytecode to a running machine, for functions, loops, lists and closures, with superinstructions and a counter that shows their benefit.

**What to build.** (1) A compiler from tuples (the tree of Module 4's project) to instructions with labels. (2) The machine with frames. (3) Closures by conversion. (4) A peephole pass. (5) Count the steps with and without it.

**Milestones.** The sieve of Eratosthenes, Fibonacci, and a `map` with a closure run; the pass saves about a quarter of the steps.

:::answer Full solution with line-by-line explanation
```python
from collections import Counter

def free(e, bound, out):
    """Names that a lambda uses but doesn't define itself."""
    if isinstance(e, tuple):
        if e[0] == "var" and e[1] not in bound: out.append(e[1])
        elif e[0] == "lambda": free(e[2], bound | set(e[1]), out)
        else: [free(x, bound, out) for x in e[1:]]
    elif isinstance(e, list): [free(x, bound, out) for x in e]
    return list(dict.fromkeys(out))

class Compiler:
    def __init__(self, program, fuse):
        self.names = {f[1]: f for f in program}; self.done, self.fuse, self.more = {}, fuse, 0
        for _, name, params, body in program: self.function(name, params, body)
    def function(self, name, params, body, captured=()):
        old = getattr(self, "state", None); self.state = ({p: i for i, p in enumerate(params)}, [], {c: i + 1 for i, c in enumerate(captured)}, []); self.labels = 0
        self.block(body); self.emit("const", 0); self.emit("ret")
        slots, code = self.state[:2]; self.done[name] = (len(params), len(slots), resolve(peephole(code) if self.fuse else code)); self.state = old
    def emit(self, op, a=0): self.state[1].append((op, a))
    def label(self): self.more += 1; return self.more
    def block(self, ss):
        for s in ss: self.stmt(s)
    def stmt(self, s):
        k = s[0]
        if k == "let": self.expr(s[2]); self.emit("set", self.state[0].setdefault(s[1], len(self.state[0])))
        elif k == "put": self.expr(s[1]); self.expr(s[2]); self.expr(s[3]); self.emit("put")
        elif k == "do": self.expr(s[1]); self.emit("pop")
        elif k == "return": self.expr(s[1]); self.emit("ret")
        elif k == "if":
            no, end = self.label(), self.label(); self.expr(s[1]); self.emit("jz", no); self.block(s[2]); self.emit("jmp", end); self.emit("label", no); self.block(s[3]); self.emit("label", end)
        elif k == "while":
            top, end = self.label(), self.label(); self.expr(s[1]); self.emit("jz", end); self.emit("label", top); self.block(s[2]); self.expr(s[1]); self.emit("jnz", top); self.emit("label", end)
    def expr(self, e):
        if isinstance(e, int): return self.emit("const", e)
        k = e[0]
        if k == "var":
            slots, _, captured, _ = self.state
            if e[1] in slots: self.emit("get", slots[e[1]])
            elif e[1] in captured: self.emit("get", 0); self.emit("const", captured[e[1]]); self.emit("at")       # from the closure record
            elif e[1] in self.names: self.emit("const", e[1]); self.emit("list", 1)
            else: raise NameError(e[1])
        elif k == "list": [self.expr(x) for x in e[1]]; self.emit("list", len(e[1]))
        elif k == "lambda":
            slots, _, captured, _ = self.state; cap = [n for n in free(e[2], set(e[1]), []) if n in slots or n in captured]
            self.more += 1; name = f"lambda{self.more}"; self.function(name, ["(self)"] + e[1], [("return", e[2])], cap)
            self.emit("const", name); [self.expr(("var", c)) for c in cap]; self.emit("list", len(cap) + 1)       # [code, captured values ...]
        elif k == "call":
            if e[1][0] == "var" and e[1][1] in self.names: [self.expr(a) for a in e[2]]; self.emit("call", (e[1][1], len(e[2])))
            elif e[1][0] == "var" and e[1][1] in ("len", "push", "print"): [self.expr(a) for a in e[2]]; self.emit(e[1][1])
            else: self.expr(e[1]); [self.expr(a) for a in e[2]]; self.emit("callv", len(e[2]))
        else: self.expr(e[1]); self.expr(e[2]); self.emit(k)

def peephole(code):
    out = []
    for op, a in code:
        out.append((op, a))
        while True:
            o = [x[0] for x in out[-4:]]
            if o[-2:] == ["get", "get"]: out[-2:] = [("get2", (out[-2][1], out[-1][1]))]
            elif o[-2:] == ["const", "add"] : out[-2:] = [("addc", out[-2][1])]
            elif o[-2:] == ["const", "sub"]: out[-2:] = [("addc", -out[-2][1])]
            elif o[-3:] == ["get", "addc", "set"] and out[-3][1] == out[-1][1]: out[-3:] = [("inc", (out[-1][1], out[-2][1]))]
            elif o[-2:] in (["lt", "jz"], ["lt", "jnz"]): out[-2:] = [("jge" if op == "jz" else "jlt", a)]
            else: break
    return out

def resolve(code):
    place, out = {}, []
    for op, a in code:
        if op == "label": place[a] = len(out)
        else: out.append((op, a))
    return [(op, place[a]) if op in ("jmp", "jz", "jnz", "jge", "jlt") else (op, a) for op, a in out]

def run(funs, count=None):
    _, size, code = funs["main"]; s, st, frames, pc, steps, out = [0] * size, [], [], 0, 0, []
    push, pop = st.append, st.pop
    while True:
        op, a = code[pc]; pc += 1; steps += 1
        if count is not None: count[op] += 1
        if op == "get": push(s[a])
        elif op == "get2": push(s[a[0]]); push(s[a[1]])
        elif op == "const": push(a)
        elif op == "set": s[a] = pop()
        elif op == "inc": s[a[0]] += a[1]
        elif op == "addc": st[-1] += a
        elif op == "add": b = pop(); st[-1] += b
        elif op == "sub": b = pop(); st[-1] -= b
        elif op == "mul": b = pop(); st[-1] *= b
        elif op == "mod": b = pop(); st[-1] %= b
        elif op == "lt": b = pop(); st[-1] = int(st[-1] < b)
        elif op == "at": b = pop(); st[-1] = st[-1][b]
        elif op == "jge":
            b = pop()
            if not pop() < b: pc = a
        elif op == "jlt":
            b = pop()
            if pop() < b: pc = a
        elif op == "jz":
            if not pop(): pc = a
        elif op == "jnz":
            if pop(): pc = a
        elif op == "jmp": pc = a
        elif op == "put": v = pop(); i = pop(); pop()[i] = v
        elif op == "pop": pop()
        elif op == "list": xs = st[len(st) - a:]; del st[len(st) - a:]; push(xs)
        elif op == "len": st[-1] = len(st[-1])
        elif op == "push": v = pop(); st[-1].append(v)
        elif op == "print": out.append(st[-1])
        elif op in ("call", "callv"):
            frames.append((code, pc, s))
            if op == "call": name, n = a
            else: f = st[len(st) - a - 1]; name = f[0]; n = a + (name[:6] == "lambda")
            np, size, code = funs[name]; s = st[len(st) - n:] + [0] * (size - np); del st[len(st) - (n if op == "call" else a + 1):]; pc = 0
        elif op == "ret":
            if not frames: return out, steps
            code, pc, s = frames.pop()

V = lambda n: ("var", n); C = lambda f, *a: ("call", V(f), list(a))
program = [
 ("fn", "fib", ["n"], [("if", ("lt", V("n"), 2), [("return", V("n"))], []), ("return", ("add", C("fib", ("sub", V("n"), 1)), C("fib", ("sub", V("n"), 2))))]),
 ("fn", "primes", ["n"], [("let", "s", ("list", [])), ("let", "i", 0), ("while", ("lt", V("i"), V("n")), [("do", C("push", V("s"), 1)), ("let", "i", ("add", V("i"), 1))]), ("let", "out", ("list", [])), ("let", "i", 2),
   ("while", ("lt", V("i"), V("n")), [("if", ("at", V("s"), V("i")), [("do", C("push", V("out"), V("i"))), ("let", "k", ("mul", V("i"), V("i"))), ("while", ("lt", V("k"), V("n")), [("put", V("s"), V("k"), 0), ("let", "k", ("add", V("k"), V("i")))])], []), ("let", "i", ("add", V("i"), 1))]), ("return", V("out"))]),
 ("fn", "map", ["xs", "f"], [("let", "out", ("list", [])), ("let", "i", 0), ("while", ("lt", V("i"), C("len", V("xs"))), [("do", C("push", V("out"), C("f", ("at", V("xs"), V("i"))))), ("let", "i", ("add", V("i"), 1))]), ("return", V("out"))]),
 ("fn", "scale", ["k"], [("return", ("lambda", ["x"], ("mul", V("x"), V("k"))))]),
 ("fn", "main", [], [("do", C("print", C("fib", 15))), ("do", C("print", C("primes", 60))), ("do", C("print", C("map", C("primes", 12), C("scale", 100)))), ("do", C("print", C("map", ("list", [4, 5]), V("fib"))))])]

simple, fused = Compiler(program, False).done, Compiler(program, True).done
print("scale:", simple["scale"][2][:3], "\nits lambda:", next(c for n, c in simple.items() if n[:6] == "lambda")[2][:6])
out1, n1 = run(simple); count = Counter(); out2, n2 = run(fused, count)
for x in out1: print("  ", x)
print(f"same output: {out1 == out2};  {n1} steps, with superinstructions {n2} ({100 - 100 * n2 // n1} % fewer)")
pairs = Counter(); c = fused["fib"][2]
print("most frequent:", ", ".join(f"{o} {n}" for o, n in count.most_common(6)))
```

**`function`** works with a state (variables, code, captured names) that's saved and restored, because a lambda in the middle of a function begins a new function.

**`lambda`**: `free` finds the names used from outside. The new function gets `(self)` as its first parameter; inside it, `k` becomes "get 0, const 1, at": read from the record. Where the lambda stands, the record is built: name of the code, then the values. That's the whole of closure conversion.

**A named function as a value** (`map([4, 5], fib)`) is a record without captured values. It has no `(self)` parameter: therefore the distinction in `callv`. (Ember avoids this by making a small wrapper function with `self`.)

**`peephole`** looks at the end of the output after each instruction, repeatedly: `const, add` becomes `addc`, which then together with its neighbours becomes `inc`. Attention: a label in between prevents joining, and that's right: somebody could jump there.

**Counting** tells what's worth improving next.
:::
