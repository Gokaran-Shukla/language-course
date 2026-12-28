---
title: "Benchmarks and Trust"
part: Part VIII · A Complete Language
focus: ★★ Core
time: 7 h
summary: Is your language fast? Is your compiler correct? Both can be measured, but both are easy to get wrong. How to compare languages fairly, what noise does to numbers and how to handle it, which programs to choose, how to read the results - and the method that finds more compiler bugs than any other, random programs. With the real table of Ember against C, Rust, Go, Java, JavaScript, Julia and Python. Project - a benchmark laboratory and a fuzzer.
---

## 23.1 The table

These are measured numbers, not wishes: [Benchmarks](../benchmarks.html). Every program exists in every language with the same algorithm, and prints the same result; whoever prints something else is disqualified. You can repeat everything:

```text
git clone https://github.com/Gokaran-Shukla/language-course
cd language-course
python3 bench/run.py --rounds=5             (uses the languages that it finds on your computer)
```

In short: Ember through the C compiler plays in the league of C, Rust and Go; with its own back end from "just as fast" to some times slower than C; the bytecode machine beats Python in all eight tests. That's not witchcraft: static types, no numbers on the heap, and a good optimiser behind it.

## 23.2 Rules for a fair comparison

1. **The same algorithm.** Not a hash table here and a sorted array there. (But: idiomatic code in every language, not a translated C program.)
2. **The same result**, checked automatically.
3. **What's measured?** Whole process (with start: Java and Julia lose 0.05–0.2 s) or only the kernel? Say it.
4. **Optimisation switched on** for everybody: `-O2`, `--release`. A comparison with a debug build is worthless.
5. **State versions and machine.**
6. **Don't be fooled by the optimiser**: a calculation whose result nobody uses is removed. Print the result!
7. **Publish everything**, also the tests that you lose. (In ours "words" with WebAssembly is terribly slow. It's in the table.)

:::quiz single
A colleague shows: "My language: 0.00 s, C: 1.2 s" for a loop that adds 10⁹ numbers without printing the sum. What has probably happened?
- [x] His compiler has removed the loop, because the result isn't used
- [ ] His language is infinitely fast
- [ ] C is badly installed
- [ ] The clock is broken
> Many a sensational benchmark ends this way. Also suspicious: sums that the compiler replaces by a formula n(n+1)/2.
:::

## 23.3 Noise

Measure the same program twenty times: twenty different numbers. Other programs, changing clock rates, the state of the caches, even the length of your user name (it shifts the stack!) play a part. The disturbances are *one-sided*: a program is never faster than without a disturbance, only slower. Therefore:

- **Minimum** of several runs: good for "how fast can it be?"
- **Median**: good for "what does one typically experience?"
- **Mean**: bad, one outlier spoils it.
- Always give a measure of the **spread**.
- Alternate the candidates (A B A B …), instead of first all A, then all B: so slow drifts hit both.

:::exercise Is B really faster?
Write `median(xs)`, `interval(xs, rng, rounds=2000)`: a 95 % confidence interval of the median by **bootstrap** (draw samples with replacement of the same size, take their medians, cut off 2.5 % at both ends), and `verdict(a, b, rng)`: `"b is faster"`, `"a is faster"` or `"no difference shown"`: by the bootstrap of the *ratio* of the medians a/b: if the whole interval lies above 1, b is faster.

```python starter
def median(xs): return sum(xs) / len(xs)
def interval(xs, rng, rounds=2000): return min(xs), max(xs)
def verdict(a, b, rng): return "b is faster" if median(b) < median(a) else "a is faster"
```

```python solution
def median(xs):
    s = sorted(xs); n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2

def cut(ms):
    ms.sort(); k = int(0.025 * len(ms))
    return ms[k], ms[-k - 1]

def interval(xs, rng, rounds=2000):
    return cut([median(rng.choices(xs, k=len(xs))) for _ in range(rounds)])

def verdict(a, b, rng):
    lo, hi = cut([median(rng.choices(a, k=len(a))) / median(rng.choices(b, k=len(b))) for _ in range(2000)])
    return "b is faster" if lo > 1 else "a is faster" if hi < 1 else "no difference shown"
```

```python tests
import random; r = random.Random(1)
check(median([5, 1, 9]) == 5 and median([4, 1, 3, 2]) == 2.5, "median")
noise = lambda base, n: [base * (1 + r.expovariate(20)) for _ in range(n)]
a, b, c = noise(1.0, 20), noise(0.9, 20), noise(1.0, 20)
lo, hi = interval(a, r); check(1 < lo < median(a) < hi < 1.15, "the interval encloses the median")
check(verdict(a, b, r) == "b is faster" and verdict(b, a, r) == "a is faster", "10 % difference with 20 runs: visible")
check(verdict(a, c, r) == "no difference shown", "the same speed: no victory")
check(verdict([1.0, 1.0, 1.0, 9.0], [1.0, 1.0, 1.0, 1.0], r) != "a is faster", "an outlier proves nothing")
```

**Line by line.** The bootstrap (Efron, 1979) needs no assumption about the distribution: the sample itself plays the role of the world. "No difference shown" isn't "equal": perhaps there were too few runs.
:::

## 23.4 Many programs, one number?

Averages of *times* let the longest test decide. Averages of *ratios* depend on who is the reference: with the arithmetic mean A can be "faster than B" and B "faster than A". The **geometric mean** of the ratios has no such contradiction: $\sqrt[n]{r_1r_2\cdots r_n}$. But every single number hides something: look at the individual tests.

:::exercise The right mean
`times` maps a language to a list of times (same tests, same order). Write `geometric(times, ref)`: language → geometric mean of time/time of the reference. And `ranking(times)`: the languages sorted by it (independent of the reference; at equality by name).

```python starter
def geometric(times, ref):
    return {l: sum(a / b for a, b in zip(ts, times[ref])) / len(ts) for l, ts in times.items()}
def ranking(times): return sorted(times)
```

```python solution
import math

def geometric(times, ref):
    return {l: math.exp(sum(math.log(a / b) for a, b in zip(ts, times[ref])) / len(ts)) for l, ts in times.items()}

def ranking(times):
    g = geometric(times, next(iter(times)))
    return sorted(times, key=lambda l: (round(g[l], 12), l))
```

```python tests
t = {"A": [1, 10], "B": [2, 5], "C": [4, 40]}
g = geometric(t, "A"); check(abs(g["B"] - 1) < 1e-12 and abs(g["C"] - 4) < 1e-12, "B is twice as slow once and twice as fast once: equal")
check(abs(geometric(t, "B")["A"] * geometric(t, "A")["B"] - 1) < 1e-12, "no contradiction when the reference changes")
check(ranking(t) == ["A", "B", "C"] and ranking({"x": [3, 3], "y": [1, 2]}) == ["y", "x"], "ranking")
arith = lambda ref: {l: sum(a / b for a, b in zip(ts, t[ref])) / 2 for l, ts in t.items()}
check(arith("A")["B"] > 1 and arith("B")["A"] > 1, "with the arithmetic mean each would be slower than the other!")
```

**Line by line.** Logarithms turn ratios into differences; the mean of differences is harmless. The last test shows the paradox of the arithmetic mean on the same numbers: from A's view B is slower, from B's view A is.
:::

## 23.5 Is it *correct*?

Fast and wrong is worthless. Four levels of trust:

1. **Examples** with known results (`tests/all.em`).
2. **Comparison**: Ember has six ways of running a program. They must agree to the last byte. That's called *differential testing*.
3. **Random programs** (Csmith, 2011, found over 300 bugs in gcc and LLVM): a generator writes correct programs, all engines run them, a difference is a bug in one of them. This is how the error in Module 15 was found: after sixty innocent programs.
4. **Proof**: CompCert is a C compiler whose correctness was proved with a computer. Csmith found no bug in its proven part, in six years of computing time.

After a find: **shrink** it. Leave out pieces of the program as long as the error stays. From 200 lines remain five, and one sees the cause.

:::quiz multi
What must a generator of random test programs take care of?
- [x] The programs must be correct according to the rules of the language: no undefined behaviour
- [x] They must come to an end
- [x] They should print many intermediate results, so that differences become visible
- [ ] They should look like programs written by people
> On the contrary: strange combinations are just what no human tester would have tried.
:::

## Challenge questions

1. **Why is Ember through C faster than C itself in one of the tests?** In "fib" the table shows Ember (C back end) ahead of C, though gcc compiles both. How can that be?

:::answer Answer
gcc doesn't get the same program. Ember's optimiser has already inlined parts of the function into itself or arranged the code differently, and gcc unrolls the recursion in another way; with times of 0.01–0.02 s the start of the process and the resolution of the measurement also play a role. The correct conclusion isn't "Ember is faster than C", but "for this test both are equally fast within the uncertainty, and the test is too short". Whoever wants to know more makes n larger and looks at the machine code. Be most suspicious of results that please you.
:::

2. **Which tests are missing?** Our eight programs: recursion, floats, arrays, sorting, small objects, texts with maps. What do they *not* measure?

:::answer Answer
Input and output, network; many threads; large programs with cold code (instruction cache!); long-running programs with old and new objects mixed (pauses of the collector, fragmentation); large numbers, regular expressions, Unicode; memory use; time for *compiling* (Go is excellent, Rust and C++ slow); warm-up; and above all: the time a human needs to write the program and find its errors. A language isn't chosen by a table of eight numbers. Yet the table is useful: it shows where *your* implementation is weak: for Ember it was the matrix test that uncovered that each row took a block of 64 KB of its own.
:::

## Plan your project: laboratory and fuzzer

Measure Ember's engines right here, with statistics; then let random programs loose on them, with a deliberately built-in bug that has to be found and shrunk.

**What to build.** (1) A measuring function with alternating runs, median and spread. (2) A table with ratios and the geometric mean. (3) A growth test: doubling n shows the exponent. (4) A generator for random programs with loops. (5) Differential testing, with a mutant of the optimiser. (6) A shrinker.

**Milestones.** The outputs of all engines agree; the exponent of a triple loop is about 3; the mutant is found and reduced to a few lines.

:::answer Full solution with line-by-line explanation
```python
import io, math, random, time
import ember
from ember import ir, optimise as opt
from ember.bytecode import VM
from ember.interp import Interpreter
from ember.lower import lower

def tree(c): out = []; i = Interpreter(c, out.append); return lambda: (out.clear(), i.__init__(c, out.append), i.run(), "".join(out))[-1]
def vm(c): core = lower(c); return lambda: (o := [], VM(core, out=o.append).run(), "".join(o))[-1]
def ssa(level):
    def make(c): core = lower(c); funs = opt.optimise(ir.build(core), level); return lambda: (o := [], ir.run(core, funs, out=o.append), "".join(o))[-1]
    return make
ENGINES = {"tree walker": tree, "bytecode": vm, "SSA -O0": ssa(0), "SSA -O2": ssa(2)}

BENCH = {
"fib": ('fn fib(n: int) -> int { if n < 2 { n } else { fib(n - 1) + fib(n - 2) } }\nprint(fib(15))', "def f(n): return n if n < 2 else f(n - 1) + f(n - 2)\nprint(f(15))"),
"sieve": ('let s = [true; 2000]; var n = 0; for i in 2..2000 { if s[i] { n += 1; var k = i * i; while k < 2000 { s[k] = false; k += i } } }; print(n)', "s = [True] * 2000; n = 0\nfor i in range(2, 2000):\n if s[i]:\n  n += 1; k = i * i\n  while k < 2000: s[k] = False; k += i\nprint(n)"),
"floats": ('var x = 0.5; for i in 0..3000 { x = 3.7 * x * (1.0 - x) }; print(floor(x * 1000000.0))', "x = 0.5\nfor i in range(3000): x = 3.7 * x * (1.0 - x)\nprint(float(int(x * 1000000.0)))")}

def python(src): code = compile(src, "b", "exec"); return lambda: (o := io.StringIO(), exec(code, {"print": lambda *a: o.write(" ".join(map(str, a)) + "\n")}), o.getvalue())[-1]
def measure(cands, rounds=7):
    times = {n: [] for n in cands}; outs = {}
    for _ in range(rounds):
        for n, f in cands.items(): t = time.perf_counter(); outs[n] = f(); times[n].append(time.perf_counter() - t)      # alternating: A B C A B C ...
    return times, outs
med = lambda xs: sorted(xs)[len(xs) // 2]
names = list(ENGINES) + ["Python"]; ratios = {n: [] for n in names}
print(f"{'milliseconds':13s}" + "".join(f"{n:>17s}" for n in names))
for b, (src, py) in BENCH.items():
    c = ember.check(src); times, outs = measure({**{n: e(c) for n, e in ENGINES.items()}, "Python": python(py)}); assert len(set(outs.values())) == 1, outs
    base = med(times["bytecode"]); [ratios[n].append(med(t) / base) for n, t in times.items()]
    print(f"{b:13s}" + "".join(f"{1000 * med(times[n]):10.2f} ±{100 * (sorted(times[n])[5] - sorted(times[n])[1]) / med(times[n]):3.0f} %" for n in names))
print(f"{'geom. mean':13s}" + "".join(f"{math.exp(sum(map(math.log, ratios[n])) / len(BENCH)):15.2f} ×" for n in names), "  (bytecode = 1)")

steps = []
for n in (8, 16, 32):
    c = lower(ember.check(f"var s = 0; for i in 0..{n} {{ for j in 0..{n} {{ for k in 0..{n} {{ s += i ^ j ^ k }} }} }}; print(s)")); m = VM(c, out=lambda s: None); steps.append(ir.run(c, ir.build(c), out=lambda s: None))
print("instructions for n = 8, 16, 32:", steps, " exponents:", [round(math.log2(b / a), 2) for a, b in zip(steps, steps[1:])])

class Writer:
    """Writes correct programs that always end. A statement is a list of lines or [head, body, end]."""
    def __init__(self, rng): self.r, self.vars, self.n = rng, ["a", "b", "c"], 0
    def expr(self, d):
        r = self.r
        if d == 0 or r.random() < 0.2: return r.choice(self.vars) if r.random() < 0.6 else str(r.choice([0, 1, 2, -1, 7, 100, 2**62]))
        k = r.random()
        if k < 0.7: return f"({self.expr(d - 1)} {r.choice('+-*&|^')} {self.expr(d - 1)})"
        if k < 0.85: return f"({self.expr(d - 1)} {r.choice('/%')} {r.choice([3, 8, -5, 16])})"
        return f"if {self.expr(d - 1)} {r.choice(['<', '==', '>='])} {self.expr(d - 1)} {{ {self.expr(d - 1)} }} else {{ {self.expr(d - 1)} }}"
    def block(self, d):
        out = []
        for _ in range(self.r.randint(2, 4)):
            k = self.r.random()
            if k < 0.45 or d == 0: out.append(f"{self.r.choice('abc')} = {self.expr(2)}")
            elif k < 0.6: out.append(f"print({self.expr(1)})")
            elif k < 0.8: out.append((f"if {self.expr(1)} < {self.expr(1)} {{", self.block(d - 1), "}"))
            else: self.n += 1; i = f"i{self.n}"; self.vars.append(i); out.append((f"for {i} in 0..{self.r.randint(1, 5)} {{", self.block(d - 1), "}")); self.vars.remove(i)
        return out
def text(b, pad="  "): return "".join(f"{pad}{s}\n" if isinstance(s, str) else f"{pad}{s[0]}\n{text(s[1], pad + '  ')}{pad}{s[2]}\n" for s in b)
def program(b): return "fn main() {\n  var a = 1; var b = 2; var c = 3\n" + text(b) + "  print(a, b, c)\n}\n"

def mutant(f):
    """A bug as it really happens: x / 8 is replaced by x >> 3. For negative x that rounds down instead of towards zero."""
    for b in f.blocks:
        for v in list(b.ins):
            if v.op == "div.i" and v.args[1].op == "const" and v.args[1].imm in (8, 16):
                k = ir.Ins("const", (), "i", {8: 3, 16: 4}[v.args[1].imm]); k.block = b; b.ins.insert(b.ins.index(v), k); v.op, v.imm, v.args = "shr.i", None, [v.args[0], k]

def results(b, broken):
    c = ember.check(program(b)); core = lower(c); outs = []
    o = []; VM(core, out=o.append).run(limit=100000); outs.append("".join(o)); funs = ir.build(core)
    if broken: [mutant(f) for f in funs.values()]
    o = []; ir.run(core, opt.optimise(funs, 2), out=o.append); outs.append("".join(o)); return outs
def differs(b, broken): x, y = results(b, broken); return x != y

good = sum(not differs(Writer(random.Random(s)).block(2), False) for s in range(40)); print(f"\nfuzzing the real optimiser: {good} of 40 programs agree")
seed = next(s for s in range(300) if differs(Writer(random.Random(s)).block(2), True)); b = Writer(random.Random(seed)).block(2)
print(f"the mutant is found by program {seed}, with {len(program(b).splitlines())} lines")

def smaller(b):
    """All programs that are one step simpler."""
    for i, s in enumerate(b):
        yield b[:i] + b[i + 1:]
        if not isinstance(s, str):
            if "{" in s[0] and s[0][0] == "i": yield b[:i] + s[1] + b[i + 1:]
            for t in smaller(s[1]): yield b[:i] + [(s[0], t, s[2])] + b[i + 1:]
        elif " = " in s:
            name, e = s.split(" = ", 1)
            for k, ch in enumerate(e):                                # replace an expression in brackets by one of its sides
                if ch == "(":
                    depth, j = 1, k + 1; mid = None
                    while depth: depth += (e[j] == "(") - (e[j] == ")"); mid = j if depth == 1 and mid is None and e[j] == " " else mid; j += 1
                    for part in (e[k + 1:mid], e[mid + 3:j - 1]) if mid else (): yield b[:i] + [f"{name} = {e[:k]}{part}{e[j:]}"] + b[i + 1:]
again = True
while again:
    again = False
    for t in smaller(b):
        try:
            if differs(t, True): b = t; again = True; break
        except Exception: pass                                        # the simpler text isn't a correct program: ignore
x, y = results(b, True); print("shrunk to:\n" + program(b) + f"right: {x.strip()}   mutant: {y.strip()}")
```

**`measure`** alternates the candidates and checks that all print the same. The ± is the range between the second-smallest and the second-largest of seven runs: a simple, robust measure.

**The first table** compares engines that are all written *in Python*, so of course they're many times slower than Python itself: an interpreter on top of an interpreter. They're for understanding and testing; the speed lives in the back ends that you find in the [big table](../benchmarks.html). Surprise: the tree walker is often as fast as the bytecode here, or faster, because it uses Python's own operations in larger bites. A good example that "bytecode is faster" depends on what lies underneath.

**The exponent**: when n doubles and the number of steps grows eightfold, log₂ 8 = 3. Counting instructions instead of seconds makes the result exact and repeatable: for your own optimisations the better measure.

**`Writer`** produces only programs that are correct and end: loops with fixed limits, divisions only by constants other than 0.

**`mutant`** contains a classic bug: the shift is right for all positive numbers, so every friendly test passes. A test suite *has to* find such a mutant; if it doesn't, the suite is too weak. (**Mutation testing**: check your tests by building in bugs.)

**`smaller`** and the loop below it are a shrinker: as long as a simpler program still shows the difference, go on with it. What remains fits on a postcard, and the cause is plain to see.
:::
