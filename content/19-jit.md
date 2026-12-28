---
title: "Just in Time"
part: Part VII · Down to the Metal
focus: ★★ Going deeper
time: 6 h
summary: How can JavaScript be so fast although nobody writes types? By watching. A just-in-time compiler runs the program slowly at first, notices what's hot and which types really occur, bets on it, and writes special code with a guard. If the bet is lost, it goes back. Inline caches, hidden classes, tracing, deoptimisation. Project - a dynamic language that becomes many times faster while it's running.
---

## 19.1 The bet

In a dynamic language `a + b` can mean everything. But in *this* place of *this* program both have been ints a thousand times. A JIT compiler bets that it stays so:

```text
if a is an int and b is an int:   add directly          ← the guard: two cheap tests
else:                             the slow, general way
```

Three levels, as in V8, the JavaScript machine of Chrome (four levels nowadays) or in Java:

1. **Interpret**, and count: how often does this function run? Which types come?
2. **Hot** (say 1000 calls): compile quickly, with simple code.
3. **Very hot**: optimise strongly, with the collected knowledge.

90 % of the functions never get hot; compiling them would be a waste. That's the advantage over a compiler in advance: a JIT *knows* what matters.

## 19.2 Inline caches

`p.x` in JavaScript: an object is a dictionary, so every access would be a search. The idea from Smalltalk (Deutsch and Schiffman, 1984) and Self:

**Hidden classes** ("shapes"): objects that got the same fields in the same order share a description: x → place 0, y → place 1. The object itself is only a list of values plus a pointer to its shape.

**Inline cache**: each *place in the program* where `.x` stands remembers the last shape and the place found. Next time: same shape? Then take the value from there, without a search.

:::exercise Shapes and caches
Write the class `Shape` with `fields` (dictionary name → place) and `add(name)`: returns the shape with this additional field, the *same* object for the same name every time. `Obj` has `shape` and `slots`. Write `set_field(o, name, v)` and a class `Site` for a place in the program with `get(o, name)`: it uses a cache of one entry and counts `hits` and `misses`. An unknown field: `AttributeError`.

```python starter
class Shape:
    def __init__(self, fields=()): self.fields = {f: i for i, f in enumerate(fields)}
    def add(self, name): return Shape(list(self.fields) + [name])

class Obj:
    def __init__(self, shape): self.shape, self.slots = shape, []

def set_field(o, name, v):
    o.shape = o.shape.add(name); o.slots.append(v)

class Site:
    def __init__(self): self.hits = self.misses = 0
    def get(self, o, name): self.misses += 1; return o.slots[o.shape.fields[name]]
```

```python solution
class Shape:
    def __init__(self, fields=()): self.fields, self.next = {f: i for i, f in enumerate(fields)}, {}
    def add(self, name):
        if name not in self.next: self.next[name] = Shape(list(self.fields) + [name])
        return self.next[name]

class Obj:
    def __init__(self, shape): self.shape, self.slots = shape, []

def set_field(o, name, v):
    i = o.shape.fields.get(name)
    if i is None: o.shape = o.shape.add(name); o.slots.append(v)
    else: o.slots[i] = v

class Site:
    def __init__(self): self.hits = self.misses = 0; self.shape = None; self.place = 0
    def get(self, o, name):
        if o.shape is self.shape: self.hits += 1; return o.slots[self.place]
        self.misses += 1
        if name not in o.shape.fields: raise AttributeError(name)
        self.shape, self.place = o.shape, o.shape.fields[name]
        return o.slots[self.place]
```

```python tests
empty = Shape()
def point(x, y): o = Obj(empty); set_field(o, "x", x); set_field(o, "y", y); return o
ps = [point(i, -i) for i in range(100)]; s = Site()
check(sum(s.get(p, "y") for p in ps) == -4950, "right values")
check(ps[0].shape is ps[99].shape, "all points share one shape")
check((s.hits, s.misses) == (99, 1), "99 of 100 accesses without a search")
set_field(ps[0], "x", 7); check(ps[0].slots == [7, 0] and ps[0].shape is ps[1].shape, "changing a field keeps the shape")
q = Obj(empty); set_field(q, "y", 5); set_field(q, "x", 6)
check(q.shape is not ps[0].shape and s.get(q, "y") == 5 and s.misses == 2, "a different order gives another shape")
try: s.get(point(1, 2), "z") if Site().get(point(1, 2), "z") else 0; check(False, "unknown")
except AttributeError: check(True, "unknown field")
```

**Line by line.** `next` makes the shapes a tree of transitions: whoever goes the same way arrives at the same object, so a comparison of two pointers (`is`) is enough. That's the guard: one machine instruction. A practical tip for JavaScript follows from it: always fill the fields of your objects in the same order.
:::

If a place sees up to four shapes ("polymorphic"), the cache has several entries; with more ("megamorphic") one gives up and searches.

## 19.3 Deoptimisation

The optimised code has bet on ints. Now a text comes. The guard fails; then:

1. Save the values of all variables.
2. Build the state that the *interpreter* would have at this place.
3. Go on there. Perhaps compile anew later, with the richer knowledge.

This is the most difficult part of a JIT, because the optimised code no longer has the variables where the interpreter expects them. For every guard there's a table: "x lies in rbx, y is the constant 3, s was never calculated: it is a + b".

And the reverse, **on-stack replacement**: a function is called only once, but contains a loop with a billion rounds: change from the interpreter into compiled code in the middle of the loop.

:::quiz single
Why must a guard be *before* the special operation and without side effects between it and the last saved state?
- [x] So that the interpreter can repeat the operation from the beginning, without anything having happened twice
- [ ] Because guards are slow
- [ ] So that the user sees the error
- [ ] It doesn't matter where it is
> If the special code had already printed something or written to memory, the interpreter would do it a second time.
:::

## 19.4 Methods or traces?

- **Method JIT** (V8, HotSpot, .NET): compile whole functions.
- **Tracing JIT** (LuaJIT, PyPy): record a *path*: what really happened in one round of a hot loop, through all calls. A straight line without branches, with a guard at every place where the path could have turned off. Wonderful for calculating loops, difficult for programs with many branches.
- **Copy-and-patch** (since Python 3.13, experimental): for each bytecode instruction there's a ready piece of machine code from a C compiler; the JIT copies the pieces one after the other and fills in the constants. Little effort, moderate gain.

## 19.5 Machine code at run time

How does one execute bytes that one has just written? In C: `mmap` with the permission to write, copy the bytes, change the permission to execute with `mprotect`, call it like a function. (Writable *and* executable at once is forbidden on many systems, for good reasons: it's an attacker's dream.)

```python norun
import ctypes, mmap                    # on Linux with an x86-64 processor, not in the browser
code = bytes.fromhex("48 89 f8 48 01 f0 c3")            # mov rax, rdi; add rax, rsi; ret
buf = mmap.mmap(-1, 4096, prot=mmap.PROT_READ | mmap.PROT_WRITE | mmap.PROT_EXEC)
buf.write(code)
add = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64, ctypes.c_int64)(ctypes.addressof(ctypes.c_char.from_buffer(buf)))
print(add(40, 2))                      # 42
```

Seven bytes, and you have a JIT.

:::exercise When is it worth it?
Interpreting a call costs `slow`, compiled `fast`, compiling once `cost`. (a) `break_even(slow, fast, cost)`: the smallest number of calls from which compiling *at the start* is at least as cheap as never compiling (`None` if never). (b) `total(n, threshold, slow, fast, cost)`: the time for n calls if one compiles after `threshold` interpreted calls. (c) With the threshold = break_even, the time is at most how many times the best possible one (which knows n in advance)? Write `worst(slow, fast, cost)`: the largest ratio over n = 1 … 10 · threshold.

```python starter
import math
def break_even(slow, fast, cost): return cost / slow
def total(n, threshold, slow, fast, cost): return n * fast + cost
def worst(slow, fast, cost): return 1
```

```python solution
import math

def break_even(slow, fast, cost):
    return None if fast >= slow else max(1, math.ceil(cost / (slow - fast) - 1e-9))

def total(n, threshold, slow, fast, cost):
    if n <= threshold: return n * slow
    return threshold * slow + cost + (n - threshold) * fast

def worst(slow, fast, cost):
    t = break_even(slow, fast, cost)
    return max(total(n, t, slow, fast, cost) / min(n * slow, cost + n * fast) for n in range(1, 10 * t + 1))
```

```python tests
check(break_even(10, 1, 900) == 100, "900 / 9 saved per call")
check(break_even(1, 2, 5) is None, "never")
check(total(50, 100, 10, 1, 900) == 500 and total(200, 100, 10, 1, 900) == 2000, "before and after the threshold")
check(1.7 < worst(10, 1, 900) < 2, "never worse than twice the best possible")
check(worst(5, 1, 4000) < 2, "and that holds for other numbers too")
```

**Line by line.** The rule "wait until you've lost as much as compiling costs" is called the *ski rental* argument: rent until the rent equals the price, then buy. Without knowing the future one pays at most double. The thresholds of real JITs lie near that, adjusted by experience.
:::

## 19.6 Is a JIT worth it for your language?

With static types: hardly; a compiler in advance is simpler and its speed is predictable. For a dynamic language: yes, it's the only way to be fast. Costs: memory for code and profiles, a warm-up of some tenths of a second, and a lot of work: V8 has some hundred person-years in it. A clever short cut: write your interpreter in RPython or for Truffle/GraalVM: they make a JIT from an *interpreter* automatically (the "first Futamura projection").

:::quiz multi
What can a JIT do that a compiler in advance can't?
- [x] Use the types that really occurred
- [x] Inline a function that was loaded only at run time
- [ ] Do without memory for code
- [x] Use the special instructions of exactly this processor
> The first point is the decisive one for dynamic languages.
:::

## Challenge questions

1. **Benchmarks and JITs.** Why is a measurement of 0.1 s unfair for Java, and one of 60 s perhaps misleading?

:::answer Answer
In the first tenths of a second the interpreter and the first compiler level are running, and the compiler threads take time too. Short programs show the *warm-up*, long ones the *peak*. Which matters depends on the use: a command that runs a thousand times a day for 0.1 s will never see the peak; a server that runs for weeks will. State both, or at least say which. Studies have also shown that some programs never reach a steady state: they get slower again, or jump between speeds, since the decisions of the JIT depend on chance. So: many runs, many processes, show the distribution (Module 23).
:::

2. **Security.** In 2018 "Spectre" showed that a wrong guess of the *processor* leaves traces. What does that have to do with JITs?

:::answer Answer
A JIT executes foreign code (from a web page) in the same process as secrets (passwords of other pages). A bounds check in the code protects logically, but the processor speculatively executes the access behind it already before the check is finished; the value read illegally is discarded, yet it determines which cache line was loaded; the attacker measures the time and learns it. The JIT can insert barriers or mask the index (`i & mask`) so that even speculatively nothing outside is read; browsers mainly took the thorough way: every website gets its own process, and exact clocks were made coarser. A lesson: "correct" according to the definition of the language isn't the same as "safe" on real hardware.
:::

## Plan your project: a language that speeds itself up

A dynamic language with an interpreter that counts and watches; hot functions are translated to *Python source code* (that's our "machine code") with guards; if a guard fails, it falls back.

**What to build.** (1) An interpreter for functions with dynamic types. (2) Counters and type profiles. (3) A compiler that writes specialised code for the types seen. (4) Guards at the entrance, a fallback with a limit ("after three failures never again"). (5) A diagram of the time per call during warm-up.

**Milestones.** Same results as the pure interpreter; more than ten times faster on hot loops; a text instead of a number leads to a fallback, not to a crash.

:::answer Full solution with line-by-line explanation
```python
import time

class Fn:
    def __init__(self, name, params, body): self.name, self.params, self.body, self.calls, self.seen, self.fast, self.guard, self.failed, self.log = name, params, body, 0, set(), None, None, 0, []

class Machine:
    """Expressions: numbers, ("text", s), names, (op, a, b), ("call", f, args). Statements: let, while, if, return. '+' joins texts; '*' repeats them."""
    def __init__(self, funs, jit=True, hot=30): self.funs, self.jit, self.hot, self.events = {f[0]: Fn(*f) for f in funs}, jit, hot, []
    # --- level 1: the interpreter, which looks at every type again and again
    def call(self, name, args):
        f = self.funs[name]
        if f.fast:
            if tuple(map(type, args)) == f.guard: return f.fast(*args)                    # the guard
            f.failed += 1; self.events.append(f"{name}: guard failed for {tuple(type(a).__name__ for a in args)}, back to the interpreter")
            if f.failed >= 3: f.fast = None; f.calls = -10**9; self.events.append(f"{name}: too many surprises, never again")
        elif self.jit:
            f.calls += 1; f.seen.add(tuple(map(type, args)))
            if f.calls >= self.hot and len(f.seen) == 1: self.compile(f)
        env = dict(zip(f.params, args)); r = self.block(f.body, env); return r[0] if r else 0
    def block(self, ss, env):
        for s in ss:
            k = s[0]
            if k == "let": env[s[1]] = self.expr(s[2], env)
            elif k == "return": return (self.expr(s[1], env),)
            elif k == "if":
                r = self.block(s[2] if self.expr(s[1], env) else s[3], env)
                if r: return r
            else:
                while self.expr(s[1], env):
                    r = self.block(s[2], env)
                    if r: return r
    def expr(self, e, env):
        if isinstance(e, (int, float)): return e
        if isinstance(e, str): return env[e]
        if e[0] == "text": return e[1]
        if e[0] == "call": return self.call(e[1], [self.expr(a, env) for a in e[2]])
        return self.operate(e[0], self.expr(e[1], env), self.expr(e[2], env))
    def operate(self, op, a, b):
        ta, tb = type(a), type(b)
        if op == "+" and (ta is str or tb is str): return str(a) + str(b)                 # the convenience of a dynamic language: "a" + 1
        if op == "*" and ta is str: return a * b
        if ta is str or tb is str: raise TypeError(f"{op} with a text")
        return {"+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b, "%": lambda: a % b, "<": lambda: a < b, "==": lambda: a == b}[op]()
    # --- level 2: special code for the types that were seen
    def compile(self, f):
        types = dict(zip(f.params, next(iter(f.seen)))); out = []
        class GiveUp(Exception): pass
        def ex(e):
            """Source text and type; a type that isn't certain means: no special code."""
            if isinstance(e, (int, float)): return repr(e), type(e)
            if isinstance(e, str):
                if e not in types: raise GiveUp(f"{e} has no certain type")
                return e, types[e]
            if e[0] == "text": return repr(e[1]), str
            if e[0] == "call":
                args = [ex(a) for a in e[2]]; g = self.funs[e[1]]
                if g is f and tuple(t for _, t in args) == guard: return f"{f.name}({', '.join(a for a, _ in args)})", result[0] or int      # recursion: directly, without a guard
                raise GiveUp(f"calls {e[1]}")
            (a, ta), (b, tb) = ex(e[1]), ex(e[2]); op = e[0]
            if ta is str or tb is str:
                if op == "+": return (f"({a if ta is str else f'str({a})'} + {b if tb is str else f'str({b})'})"), str
                raise GiveUp("texts")
            if ta is not tb: raise GiveUp("mixed numbers")
            return f"({a} {op} {b})", bool if op in ("<", "==") else ta
        def st(ss, pad):
            for s in ss:
                if s[0] == "let":
                    t, ty = ex(s[2])
                    if types.setdefault(s[1], ty) is not ty: raise GiveUp(f"{s[1]} changes its type")
                    out.append(f"{pad}{s[1]} = {t}")
                elif s[0] == "return":
                    t, ty = ex(s[1])
                    if (result[0] or ty) is not ty: raise GiveUp("different types of results")
                    result[0] = ty; out.append(f"{pad}return {t}")
                elif s[0] == "if":
                    out.append(f"{pad}if {ex(s[1])[0]}:"); st(s[2], pad + " "); out.append(f"{pad}else:"); st(s[3], pad + " ")
                else: out.append(f"{pad}while {ex(s[1])[0]}:"); st(s[2], pad + " ")
            if not ss: out.append(pad + "pass")
        guard, result = next(iter(f.seen)), [None]
        try: st(f.body, " ")
        except GiveUp as why: f.calls = -10**9; self.events.append(f"{f.name}: hot, but stays interpreted ({why})"); return
        box = {}; src = f"def {f.name}({', '.join(f.params)}):\n" + "\n".join(out) + "\n return 0"; exec(src, box); f.fast, f.guard, f.source = box[f.name], guard, src
        self.events.append(f"{f.name}: hot after {f.calls} calls, compiled for ({', '.join(t.__name__ for t in guard)})")

funs = [("work", ["n", "k"], [("let", "s", 0), ("let", "i", 0), ("while", ("<", "i", "n"), [("if", ("==", ("%", "i", 3), 0), [("let", "s", ("+", "s", ("*", "i", "k")))], [("let", "s", ("-", "s", 1))]), ("let", "i", ("+", "i", 1))]), ("return", "s")]),
        ("fib", ["n"], [("if", ("<", "n", 2), [("return", "n")], []), ("return", ("+", ("call", "fib", [("-", "n", 1)]), ("call", "fib", [("-", "n", 2)])))]),
        ("join", ["a", "b"], [("return", ("+", ("+", "a", "b"), "a"))]),
        ("odd", ["n"], [("let", "x", 1), ("let", "x", ("text", "now a text")), ("return", ("+", "x", "n"))])]
slow, fast = Machine(funs, jit=False), Machine(funs)
print("time per call of work(200, 7) during the warm-up:")
clock = time.perf_counter; bars = []
for i in range(60):
    t = clock(); r = fast.call("work", [200, 7]); bars.append((clock() - t) * 1e6); assert r == slow.call("work", [200, 7])
for i in range(0, 60, 10): m = sorted(bars[i:i + 10])[5]; print(f"  calls {i:2d}–{i + 9}: {m:7.0f} µs  " + "#" * max(1, int(40 * m / max(bars[5:15]))))
def measure(m, name, args, n):
    t = clock()
    for _ in range(n): r = m.call(name, args)
    return r, (clock() - t) / n
for name, args in (("work", [2000, 3]), ("fib", [17])):
    [fast.call(name, args[:1] and [5] + args[1:]) for _ in range(40)]; (a, ta), (b, tb) = measure(slow, name, args, 2), measure(fast, name, args, 2); print(f"{name}: same result {a == b}, {ta / tb:.0f} times faster")
for _ in range(40): fast.call("join", [1, 2])
print("join:", fast.call("join", [1, 2]), fast.call("join", ["a", 2]), fast.call("join", ["x", "y"]), fast.call("join", [0.5, 1]), fast.call("join", [1, 1]))
for _ in range(40): r = fast.call("odd", [5])
print("odd:", r); print("diary of the machine:"); [print("  ", e) for e in fast.events]
print("the code written for fib:\n" + fast.funs["fib"].source)
```

**The interpreter** looks up the kind of every node and the types in `operate` each time: the slow, general way that always works.

**`call`** is the switchboard: is there special code, and does the guard fit? Otherwise count and note types. Because we only guard at the *entrance*, falling back is trivial: nothing has happened yet, the interpreter begins from the start. Guards in the middle would need the reconstruction of Section 19.3.

**`compile`** walks over the tree like a type checker (Module 9), but with types that it has *seen*. In the text that it writes there's not a single test of types any more. Whenever a type is uncertain, it gives up honestly.

**Recursion** calls the special code directly: the types are proved, so no guard is needed; that's why fib gains so much.

**The diary** shows the life of a JIT: three functions become hot; `join` gets surprises and is given up after the third; `odd` changes the type of a variable and stays interpreted.
:::
