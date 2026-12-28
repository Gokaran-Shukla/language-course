---
title: "Your Own Language"
part: Part IX · Your Own Language
focus: ★★ Core
time: 10 h
summary: Now it's your turn. Three ways to your own language, from ten minutes to a year. Where exactly in Ember you have to change something for a new operator, statement, function or type. A plan of twelve weeks, a checklist for the first release, ideas for languages that the world still lacks, and how to test and measure yours against the others. Project - a new language with four features of its own, tests, documentation and benchmark.
---

## 25.1 Three ways

**Ten minutes: the [Language Designer](../designer.html).** Choose a name and your own words, for example in your mother tongue; try it at once; download *one* file that contains the complete compiler. It runs with Python on every computer: `python3 mylang.py run hello.ml`.

**A weekend: change Ember.** Copy the repository, add operators, statements and functions (next section). All engines, tools and benchmarks keep working.

**A few months: from scratch.** With this course as a map. Begin with Module 1's hundred lines and let them grow. Everything in the repository is under the MIT licence: take what you need.

## 25.2 Where do I change what?

| I want … | Files | How much |
|---|---|---|
| other words | `lexer.py` (`ACTIVE`) | nothing but a dictionary |
| a new operator that means a known operation (`\|>`, `<>`) | `lexer.py`, `parser.py` | 5 lines |
| a new statement as sugar (`repeat`, `unless`) | `parser.py` | 5–10 lines |
| a library function | `prelude.em` | written in Ember |
| a built-in function (`sha256`) | `checker.py` (type), `interp.py`, `lower.py`, `bytecode.py`, `runtime.c`, for the web `ember-host.js` | 1–3 lines each |
| a new basic type (complex numbers) | everywhere from the checker on | days |
| a new kind of thing (traits, coroutines) | everywhere | weeks |

The table teaches something about design too: sugar and library functions are cheap; a new basic type is expensive. So always ask: can it be sugar or library?

:::quiz single
You'd like to have `xs |> map(f) |> sum()` for `sum(map(xs, f))`. What is the cheapest implementation?
- [x] In the parser: build the call directly, with the left side as its first argument
- [ ] A new instruction in the virtual machine
- [ ] A new type "pipeline"
- [ ] A special optimisation
> After the parser nobody notices that there was a pipeline. Type checking, error messages and all engines come for free.
:::

## 25.3 Ideas

General languages there are many. **Small languages for one field** are often more useful, and your knowledge of the field is worth more than any compiler trick:

- **Physics**: units in the types: `5 m / 2 s` is a speed, `m + s` a type error.
- **Tensors**: `C[i,k] = A[i,j] * B[j,k]`, translated into fast loops.
- **Laboratory**: descriptions of measurements that control devices.
- **School**: all words in one's own language; steps shown on the screen.
- **Games**: rules of card and board games, with an automatic opponent.
- **Music, knitting patterns, robots, tax rules, contracts, chemical reactions …**
- **Quantum circuits**: gates as functions, a simulator as the back end.

:::exercise Units in types
A checker for units. A unit is a dictionary such as `{"m": 1, "s": -2}`; numbers without unit `{}`. Expressions: a number; `("unit", 5, {"m": 1})`; names (units in `env`); `("+", a, b)`, `("-", a, b)`, `("*", a, b)`, `("/", a, b)`, `("**", a, n)` with a whole number n, `("sqrt", a)`. Write `unit(e, env)`: the unit of the result (without zero exponents), or a `TypeError` for additions of different units and for roots of odd exponents.

```python starter
def unit(e, env):
    if isinstance(e, (int, float)): return {}
    if isinstance(e, str): return env[e]
    if e[0] == "unit": return e[2]
    return unit(e[1], env)
```

```python solution
def unit(e, env):
    if isinstance(e, (int, float)): return {}
    if isinstance(e, str): return env[e]
    if e[0] == "unit": return e[2]
    a = unit(e[1], env)
    if e[0] == "**": return {u: p * e[2] for u, p in a.items() if p * e[2]}
    if e[0] == "sqrt":
        if any(p % 2 for p in a.values()): raise TypeError("the root of an odd power")
        return {u: p // 2 for u, p in a.items()}
    b = unit(e[2], env)
    if e[0] in "+-":
        if a != b: raise TypeError(f"{a} {e[0]} {b}")
        return a
    s = 1 if e[0] == "*" else -1
    out = {u: a.get(u, 0) + s * b.get(u, 0) for u in {**a, **b}}
    return {u: p for u, p in out.items() if p}
```

```python tests
env = {"d": {"m": 1}, "t": {"s": 1}, "g": {"m": 1, "s": -2}, "m0": {"kg": 1}}
check(unit(("/", "d", "t"), env) == {"m": 1, "s": -1}, "a speed")
check(unit(("*", 0.5, ("*", "g", ("**", "t", 2))), env) == {"m": 1}, "½ g t² is a length")
check(unit(("sqrt", ("/", ("*", 2, "d"), "g")), env) == {"s": 1}, "√(2d/g) is a time")
check(unit(("*", "m0", ("*", "g", "d")), env) == {"kg": 1, "m": 2, "s": -2}, "m g h is an energy")
for name, bad in (("metres plus seconds", ("+", "d", "t")), ("the root of a length", ("sqrt", "d")), ("1 + d", ("+", 1, "d"))):
    try: unit(bad, env); check(False, name)
    except TypeError: check(True, name)
```

**Line by line.** It's the checker of Module 9 with another kind of type: multiplication adds exponents, addition demands equality. In 1999 a Mars probe was lost because one program delivered pound-seconds and another expected newton-seconds. Such a checker needs twenty lines and costs nothing at run time, since the units disappear after checking.
:::

## 25.4 Twelve weeks

| Week | Goal | Modules |
|---|---|---|
| 1 | One sentence: for whom, for what? Ten example programs *on paper*. Grammar. | 1, 2 |
| 2 | Lexer and parser; all ten programs become trees | 3, 4 |
| 3 | Good error messages | 5 |
| 4 | Interpreter: the ten programs run! | 7, 8 |
| 5–6 | Types | 9, 10 |
| 7 | Library in your own language, tests, formatter | 11, 22 |
| 8 | Bytecode and machine | 12, 13 |
| 9 | Garbage collection, or a back end that writes C | 14 |
| 10 | Optimiser or WebAssembly | 16, 18 |
| 11 | Fuzzer, benchmarks | 23 |
| 12 | Page to try it, documentation, release | 22, 25 |

After week 4 you have a language that works. Everything after it can be left out or exchanged: a language doesn't need machine code to be useful. **The cheapest fast back end is C**: `cgen.py` has 76 lines, and gcc does the rest.

:::exercise The version number
Rules (semantic versioning): a change that can break existing programs raises the first number; a new feature the second; a correction the third; the lower ones become 0. Before 1.0.0 breaking changes raise only the second number. Write `next_version(v, changes)` for a list of the words `"break"`, `"feature"`, `"fix"`; and `breaks(old, new)`: the set of the programs' names affected: `old` and `new` are sets of keywords, `programs` a dictionary name → set of the names used in it.

```python starter
def next_version(v, changes):
    a, b, c = map(int, v.split("."))
    return f"{a}.{b}.{c + 1}"

def breaks(old, new, programs):
    return set()
```

```python solution
def next_version(v, changes):
    a, b, c = map(int, v.split("."))
    if not changes: return v
    if "break" in changes: return f"{a + 1}.0.0" if a else f"0.{b + 1}.0"
    if "feature" in changes: return f"{a}.{b + 1}.0"
    return f"{a}.{b}.{c + 1}"

def breaks(old, new, programs):
    return {p for p, names in programs.items() if names & (new - old)}
```

```python tests
check(next_version("1.4.2", ["fix"]) == "1.4.3", "a correction")
check(next_version("1.4.2", ["fix", "feature"]) == "1.5.0", "a feature")
check(next_version("1.4.2", ["feature", "break"]) == "2.0.0", "a break")
check(next_version("0.3.1", ["break"]) == "0.4.0", "before 1.0 everything may still change")
check(next_version("1.0.0", []) == "1.0.0", "nothing")
check(breaks({"if"}, {"if", "async"}, {"a": {"x", "async"}, "b": {"y"}}) == {"a"}, "a new keyword breaks programs that use it as a name")
```

**Line by line.** The second function is a reminder of Module 2: even a harmless new keyword is a breaking change. Python's `async` broke real packages in 2018. Reserve words early, or make new ones valid only at places where a name can't stand.
:::

## 25.5 Checklist for the first release

- A page with *one* sentence, *one* example, and a possibility to try it immediately.
- Installation in one line; or a single file.
- "Learn X in fifteen minutes" with programs that a test really executes.
- The grammar, and the table of decisions (Section 2.5).
- Tests that run automatically at every change.
- Benchmarks with sources, including the ones that you lose.
- A licence (MIT or Apache-2.0), a version number, a file with the changes.
- Honesty: "experimental", what's missing, what may still change.

And then: find *one* user who isn't you. Watch over their shoulder without explaining. You'll learn more in half an hour than in a month of programming.

:::quiz multi
What's a good reason to develop your own language?
- [x] To understand how all the others work
- [x] A field in which existing languages force people into roundabout ways
- [ ] To replace all other languages within a year
- [x] Because it's a great pleasure
> The first reason alone is enough. Almost all famous languages began as a tool or a hobby of one or two people.
:::

## Challenge questions

1. **The sentence.** Write the sentence "It makes ___ easy for ___" for your language, then three programs that would be clumsy in Python and are natural in your language. If you don't find three: change the sentence.

:::answer Answer
There's no model solution, but a test. Give the three programs to somebody from the target group *without* explanation and ask what they do. If they can say it, your syntax is right. An example for units: `let v = 100 km / 2 h`, `print(v in m/s)`, `let e = v + 3 kg  // error: speed + mass`. In Python with a library this is `Q(100, "km")`, `Q(2, "hour")`, `v.to("m/s")`, and the error comes only during the run. So: checking before the run and a natural way of writing are the gain. Weak examples would be things that a small Python function solves just as well: then write the function.
:::

2. **When is a language finished?** C has hardly changed for decades; C++ grows every three years; Go added generics after ten years. What would you decide?

:::answer Answer
Think of three forces: users want stability (old programs must run), users want new features, and the language must stay comprehensible as a whole. C chose stability; the price is that errors of design are never corrected. C++ chose both without removing anything; the price is size: nobody knows all of it. Go put off features until they had understood them, and promises since 1.0 that old programs keep running. Rust has "editions": every module says which year's rules it follows, and the compiler knows them all. For a small language of your own: change freely up to 1.0, and say so clearly; then freeze the core and let only the library grow. "No" is the most important word of a language designer.
:::

## Plan your project: Raga, a language of your own

A complete language on the basis of Ember with four additions: the pipeline `|>`, `unless`, `repeat n { }`, and `check` for tests in the text; its own words; its own library functions; tests, documentation, and a benchmark on all engines.

**What to build.** (1) Extend lexer and parser without changing Ember's files. (2) A prelude of your own in the new language. (3) Tests: every feature on every engine; error messages. (4) Examples that are executed by the test. (5) A benchmark against Python, and the generated C code as evidence that the back ends work too.

**Milestones.** All tests pass on four engines; a wrong pipeline gives a sensible message; the table of the benchmark is honest.

:::answer Full solution with line-by-line explanation
```python
import math, time
import ember
from ember import ir, lexer, optimise, parser
from ember.bytecode import VM
from ember.cgen import generate as to_c
from ember.interp import Interpreter
from ember.lexer import EmberError
from ember.lower import lower
from ember.parser import Node

NAME, VERSION = "Raga", "0.1.0"
WORDS = {"task": "fn", "keep": "let", "mut": "var", "give": "return", "show": "print"}            # new words, beside the usual ones
NEW = ("unless", "repeat", "check")

class RagaParser(parser.Parser):
    """Everything new is translated into trees that Ember already knows."""
    def statement(self):
        t = self.t
        if t.kind == "NAME" and t.text in NEW and self.toks[self.p + 1].kind not in ("=", "(", ".", "["):
            self.next()
            if t.text == "unless": c = self.expr(); b = self.block(); return Node("Expr", t, value=Node("If", t, cond=Node("Un", t, op="not", a=c), a=b, b=None))
            if t.text == "repeat": n = self.expr(); b = self.block(); return Node("For", t, name="_", start=Node("Int", t, value=0), stop=n, body=b)
            e = self.expr(); return Node("Expr", t, value=Node("Call", t, f=Node("Name", t, name="assert"), args=[e, Node("Str", t, value=f"check in line {t.line}")]))
        return super().statement()
    def expr(self, least=0):
        a = super().expr(least)
        while least == 0 and self.at("|>"):                                          # weakest of all: a + b |> f means f(a + b)
            t = self.next(); b = self.postfix(self.atom())
            while self.at("NL") and self.toks[self.p + 1].kind == "|>": self.next()
            if b.kind == "Name": b = Node("Call", t, f=b, args=[a])                  # x |> f
            elif b.kind == "Call": b.args.insert(0, a)                               # x |> f(y)  means f(x, y)
            elif b.kind == "Lambda": b = Node("Call", t, f=b, args=[a])
            else: raise EmberError("behind |> a function must follow", t.line, t.col, "for example: xs |> map(f)")
            a = b
        return a

PRELUDE = """
fn average(xs: [float]) -> float { sum(xs) / float(len(xs)) }
fn squares(n: int) -> [int] { range(0, n) |> map(|x| x * x) }
fn every[T](xs: [T], step: int) -> [T] { let out: [T] = []; for i in 0..len(xs) { if i % step == 0 { push(out, xs[i]) } }; out }
"""
def compile_(src):
    old = parser.Parser, lexer.ACTIVE, list(lexer.OPERATORS)
    try:
        lexer.OPERATORS.insert(0, "|>"); parser.Parser = RagaParser; lib = parser.Parser(PRELUDE).program()
        lexer.ACTIVE = {**lexer.KEYWORDS, **WORDS}; mine = parser.Parser(src).program(); lexer.ACTIVE = None
        return ember.Checker(lib + mine, parser.parse((ember._HERE / "prelude.em").read_text(), lexer.KEYWORDS))
    finally: parser.Parser, lexer.ACTIVE = old[:2]; lexer.OPERATORS[:] = old[2]

def tree(c): o = []; Interpreter(c, o.append).run(); return "".join(o)
def vm(c): o = []; VM(lower(c), out=o.append).run(); return "".join(o)
def ssa(level): return lambda c: (o := [], core := lower(c), ir.run(core, optimise.optimise(ir.build(core), level), out=o.append), "".join(o))[-1]
ENGINES = {"tree": tree, "bytecode": vm, "SSA -O0": ssa(0), "SSA -O2": ssa(2)}

# ---- documentation with examples; the test below really runs them
DOCS = [("Pipelines read from left to right", 'show([3, 1, 2] |> sort |> map(|x| x * 10))', "[10, 20, 30]\n"),
        ("They take further arguments", '10 |> squares |> filter(|x| x % 2 == 0) |> sum |> show', "120\n"),
        ("Lines may begin with a pipeline inside brackets", 'keep n = ([1.5, 2.5]\n   |> average)\nshow(n)', "2.0\n"),
        ("unless is the opposite of if", 'task sign(x: int) -> str { unless x >= 0 { give "minus" }; "plus" }\nshow(sign(-3), sign(3))', "minus plus\n"),
        ("repeat needs no counter", 'mut s = 1\nrepeat 10 { s *= 2 }\nshow(s)', "1024\n"),
        ("check stops if something isn't true", 'check 2 + 2 == 4\nshow([1, 2, 3, 4, 5] |> every(2))', "[1, 3, 5]\n"),
        ("A variable may still be called repeat", 'keep repeat = 5\nshow(repeat + 1)', "6\n")]
good = 0
for title, code, want in DOCS:
    for name, run in ENGINES.items():
        got = run(compile_(code)); good += got == want
        if got != want: print("FAILED:", title, "on", name, repr(got))
print(f"{NAME} {VERSION}: {good} of {len(DOCS) * len(ENGINES)} tests passed")
for bad in ("[1, 2] |> 5", "[1, 2] |> average", "check 1 + 1", "unles true { }"):
    try: compile_(bad); print("no error?", bad)
    except EmberError as e: print("  " + e.show(bad, "x.raga").replace("\n", "\n  "))
try: vm(compile_("show(1)\ncheck 1 > 2"))
except EmberError as e: print("   panic:", e.msg)

BENCH = {"collatz": ('task steps(n: int) -> int { mut x = n; mut k = 0; while x != 1 { x = if x % 2 == 0 { x / 2 } else { 3 * x + 1 }; k += 1 }; k }\nrange(1, 150) |> map(steps) |> sum |> show',
                     "def steps(n):\n x, k = n, 0\n while x != 1: x = x // 2 if x % 2 == 0 else 3 * x + 1; k += 1\n return k\nr = sum(map(steps, range(1, 150)))"),
         "pipeline": ('squares(1500) |> filter(|x| x % 3 == 1) |> map(|x| x & 255) |> sum |> show', "r = sum(map(lambda x: x & 255, filter(lambda x: x % 3 == 1, [x * x for x in range(1500)])))")}
print(f"\n{'ms':10s}" + "".join(f"{n:>10s}" for n in list(ENGINES) + ["Python"]))
for name, (code, py) in BENCH.items():
    c = compile_(code); row = []; outs = set()
    for run in ENGINES.values(): t = time.perf_counter(); outs.add(run(c)); row.append(time.perf_counter() - t)
    t = time.perf_counter(); box = {}; exec(py, box); row.append(time.perf_counter() - t); assert outs == {f"{box['r']}\n"}, outs
    print(f"{name:10s}" + "".join(f"{1000 * x:10.2f}" for x in row))
core = lower(compile_(BENCH["pipeline"][0])); c = to_c(core, optimise.optimise(ir.build(core))); print(f"\nC code for the pipeline: {len(c.splitlines())} lines; on your computer gcc -O2 makes a program from it that's about as fast as handwritten C")
```

**`RagaParser`** inherits everything and adds two methods. `unless`, `repeat` and `check` are only recognised at the beginning of a statement and if no `=` or `(` follows: so old programs with a variable `repeat` still work (**contextual keywords**).

**`|>`** is processed only at the outermost level (`least == 0`): it binds most weakly. The left side becomes the first argument: exactly the same tree as with an ordinary call.

**`compile_`** changes Ember's tables for a moment and restores them in `finally`: so both languages can live side by side in one process. For a real language of your own you'd simply change the files.

**The documentation is the test.** Every example runs on four engines. Documentation that a machine checks doesn't become out of date.

**The benchmark** is honest: here everything runs on engines written *in Python*, so Raga is slower than Python itself. The speed comes with `ember build` on your computer, through C or machine code: there the same program plays in the league of C.

**And now**: change the name. Change the words. Take away what you don't like. Write to one friend: "I've made a programming language." It will be true.
:::
