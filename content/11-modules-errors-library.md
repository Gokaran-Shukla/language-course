---
title: "Modules, Errors and the Library"
part: Part IV · Types
focus: ★ Core
time: 5 h
summary: What turns a toy into a tool. Programs of many files - how names find each other, what's public, and why circles are a problem. Errors as values, with Option and Result, against exceptions. And the standard library - what belongs in it, how to write it in your own language, how to connect it with the outside world. Project - a module loader with a dependency graph and a library that tests itself.
---

## 11.1 Why modules?

Three jobs: **find** (where is `sqrt`?), **separate** (my `count` and yours don't disturb each other), **hide** (whoever only sees the outside can't depend on the inside, so I may change it).

Ember knows two ways. `import "shapes.em"` takes in a whole file (each only once), and all its names are visible: simple, and enough for small programs. `import geometry` reads a real **module**, with names of its own and hidden parts. The **prelude**, the library, is always there. In the project below you build a small version of the second way; [Module 27](27-packages.html) shows the real one, with packages from the network:

```text
import geometry            // reads geometry.em
print(geometry.area(2.0))
```

Decisions:

- **Name = file?** (Python, Go: folder = package.) Simple, everything can be found. Rust and OCaml allow several modules per file.
- **What's public?** `pub` in front (Rust), a capital letter (Go), everything (Python). Best: hidden, unless one says otherwise.
- **How to import?** Whole (`geometry.area`) or single names (`from geometry import area`). `import *` makes it impossible to see where a name comes from: leave it out.

## 11.2 The order, and circles

A module must be compiled after those that it imports. So: collect all imports, draw the graph, sort it **topologically**.

:::exercise The right order
`imports` maps each module to the list of those that it imports. Write `order(imports, start)`: the list of all needed modules, each after its imports, in the order in which a depth-first search finishes them. A circle raises `ValueError` with the path as its text, for example `"a -> b -> a"`. Unknown modules raise `KeyError`.

```python starter
def order(imports, start):
    return [start] + imports[start]
```

```python solution
def order(imports, start):
    done, path = [], []
    def visit(m):
        if m in done: return
        if m in path: raise ValueError(" -> ".join(path[path.index(m):] + [m]))
        path.append(m)
        for x in imports[m]: visit(x)
        path.pop(); done.append(m)
    visit(start)
    return done
```

```python tests
g = {"main": ["shop", "text"], "shop": ["money", "text"], "money": [], "text": ["chars"], "chars": [], "unused": []}
check(order(g, "main") == ["money", "chars", "text", "shop", "main"], "each after its imports, and 'unused' isn't there")
try: order({"m": ["a"], "a": ["b"], "b": ["c"], "c": ["a"]}, "m"); check(False, "a circle")
except ValueError as e: check(str(e) == "a -> b -> c -> a", "the circle is named, without the way to it")
try: order({"a": ["zz"]}, "a"); check(False, "unknown")
except KeyError: check(True, "unknown module")
```

**Line by line.** Two lists: `path` contains those that we're in the middle of, `done` those that are finished. Meeting one from `path` means a circle. Showing the circle itself makes the message useful. The same search with "white, grey, black" nodes appears again in the garbage collector.
:::

**Are circles bad?** Two modules that need each other are really one. Go forbids them; Python allows them and half-finished modules show up at run time; Java and Rust (inside a crate) resolve all names of all modules first. For your language: forbid, with a good message.

**Separate compilation.** Large programs aren't compiled anew each time. For each module one stores its **interface** (signatures) and its machine code. If only a body changes, not a signature, the importing modules needn't be compiled again.

:::quiz single
Generic functions (Module 10) by monomorphisation and separate compilation don't go well together. Why?
- [x] The copy for a type can only be made where the type is known: so the body, not only the signature, must be available to the importing module
- [ ] Generic functions can't be exported
- [ ] They're too slow
- [ ] There's no problem
> That's why C++ templates live in header files, and why Rust stores the bodies in its libraries.
:::

## 11.3 Errors as values

Two kinds of problems: **mistakes in the program** (index outside: stop, `panic`) and **things that happen** (file missing, input isn't a number: the program must go on). For the second kind Ember has two enums in its prelude:

```ember
fn safe_div(a: int, b: int) -> Result[int, str] {
    if b == 0 { Err("division by zero") } else { Ok(a / b) }
}
fn show(r: Result[int, str]) { match r { Ok(v) => print("result:", v), Err(e) => print("problem:", e) } }

show(safe_div(10, 3))
show(safe_div(1, 0))
print(or_else(parse_int("42"), 0) + or_else(parse_int("4x"), 100))
```

Compare with **exceptions**: they need no writing between the source and the handler, but the signature is silent about them, and every line is a possible exit. Error values are visible, but need a little writing. Languages with error values therefore have a shortcut like Rust's `?`: "if Err, return it from here; otherwise give me the value".

:::exercise A chain of errors
Results are tuples `("Ok", value)` or `("Err", text)`. Write `then(r, f)`: with Ok it calls `f(value)`, which again gives a Result; an Err passes through. `collect(rs)`: from a list of Results a Result with the list, or the *first* Err. And with them `total(text)`: adds the numbers of a text like `"3, 4,5"`; result `("Ok", 12)`, or `("Err", "'x' is not a number")`.

```python starter
def then(r, f):
    return f(r[1])

def collect(rs):
    return ("Ok", [v for _, v in rs])

def total(text):
    return ("Ok", sum(int(w) for w in text.split(",")))
```

```python solution
def then(r, f):
    return f(r[1]) if r[0] == "Ok" else r

def collect(rs):
    for r in rs:
        if r[0] == "Err": return r
    return ("Ok", [v for _, v in rs])

def total(text):
    number = lambda w: ("Ok", int(w)) if w.lstrip("-").isdigit() else ("Err", f"{w!r} is not a number")
    return then(collect([number(w.strip()) for w in text.split(",")]), lambda xs: ("Ok", sum(xs)))
```

```python tests
half = lambda v: ("Ok", v // 2) if v % 2 == 0 else ("Err", f"{v} is odd")
check(then(then(("Ok", 12), half), half) == ("Ok", 3), "two steps")
check(then(then(("Ok", 6), half), half) == ("Err", "3 is odd"), "the second fails")
check(then(then(("Ok", 7), half), half) == ("Err", "7 is odd"), "the first fails, the second isn't even called")
check(collect([("Ok", 1), ("Err", "a"), ("Err", "b")]) == ("Err", "a"), "the first error counts")
check(total("3, 4,5") == ("Ok", 12), "a sum")
check(total("3, x") == ("Err", "'x' is not a number"), "and a problem")
```

**Line by line.** `then` contains the decision "go on or pass through" once; all chains use it. Mathematicians call this pattern a **monad**; you've just used one, and nothing bad happened.
:::

## 11.4 The standard library

What belongs in it? What *everybody* needs and where a common choice helps: lists, texts, maps, numbers, files. What changes quickly (web formats, databases) belongs into packages.

**Write it in your own language**: Ember's [prelude.em](https://github.com/Gokaran-Shukla/language-course/blob/main/ember/prelude.em) contains `map`, `filter`, `fold`, `sort_by`, `join` and others as normal Ember code. That's the best test of the language (if `sort` is ugly to write, the *language* is at fault), it runs on all engines, and the optimiser can inline it.

Only what can't be expressed is **built in**: `print`, `len`, `push`, `sqrt`, reading bytes of a text: 40 functions in Ember.

**Details matter.** Is `sort` stable (do equal elements keep their order)? What does `split("", ",")` give: an empty list or one empty text? Does `sort` change the list, or make a new one? Decide it, write it down, test it.

:::quiz multi
Which are good reasons to write the library in the language itself?
- [x] One test for the language on real tasks
- [x] It works on every engine without extra effort
- [ ] It can't contain mistakes then
- [x] The compiler can optimise calls into it
> A stable merge sort in Ember has 15 lines, and with the native engine it's nearly as fast as in C.
:::

## 11.5 To the outside world

Files, clocks, the network: only the operating system can do that, and only by **system calls**. The runtime (in C) wraps them. In the browser there are no files at all: a host function takes their place (Module 18). A wise language keeps this border small and explicit, so that it can move to new places.

**Text from outside** is never trustworthy: numbers with letters, broken UTF-8, endless lines. Functions that read should give a Result.

## Challenge questions

1. **Versions.** Module A needs `text` in version 1.2 or newer, B needs exactly 1.4, C needs below 1.6. How does a package manager find a solution, and why can this be hard?

:::answer Answer
Here: 1.4. In general every package has several versions, each with its own demands: a logic puzzle, and indeed NP-complete (one can encode any satisfiability problem in version constraints). Practical ways: search with backtracking (pip, Cargo), a real SAT solver (dnf, conda), or simplify the question: Go takes for each module the *smallest* version that satisfies all minimum demands, and forbids upper bounds: then one pass over the graph suffices. The rule of semantic versions (a new first number may break things) helps, as long as authors keep to it. A lock file stores the solution found so that everybody gets the same.
:::

2. **Exceptions inside.** You want exceptions in Ember. What would have to be done in the machine at `throw`?

:::answer Answer
The stack must be unwound up to the next handler, and on the way things may have to be cleaned up (`finally`). In a bytecode machine: a stack of handlers (depth of the frames, height of the value stack, place of the handler); `throw` restores the topmost one: 20 lines. In native code: tables that say for each region of the code which handler belongs to it ("zero cost": free as long as nothing is thrown, slow when it is), or a hidden return value that's tested after every call. The type checker should also say which functions can throw, otherwise nobody knows. That's exactly Result with other clothes.
:::

## Plan your project: modules for Ember

A loader that puts several files together to one program, with qualified names, hidden names, and tests in the library itself.

**What to build.** (1) Read `import name` lines and `pub fn`. (2) Order the modules. (3) Give each function its full name `module__name`, and replace the uses, with the right message for hidden or unknown names. (4) Run the result with the real Ember. (5) Run the test functions of every module (in Ember: every function whose name begins with `test_`).

**Milestones.** Three modules work together; two modules have a function with the same name; access to a hidden function is reported; a circle too.

:::answer Full solution with line-by-line explanation
```python
import contextlib, io
import ember
from ember.lexer import lex, EmberError
from ember.lower import lower
from ember.bytecode import VM
from ember.tools import run_tests

FILES = {
"main": '''
import stats
import text
fn scale(x: float) -> float { x * 10.0 }          // the same name as in stats
let xs = [3.0, 1.0, 2.0, 10.0]
print("mean:", stats.mean(xs), " middle:", stats.median(xs))
print(text.frame("scaled {scale(1.5)}"))
''',
"stats": '''
import checks
fn scale(x: float, n: int) -> float { x / float(n) }
pub fn mean(xs: [float]) -> float { checks.not_empty(len(xs)); scale(sum(xs), len(xs)) }
pub fn median(xs: [float]) -> float { let s = sort(xs); let m = len(s) / 2; if len(s) % 2 == 1 { s[m] } else { scale(s[m - 1] + s[m], 2) } }
fn test_mean() { assert(mean([1.0, 2.0, 6.0]) == 3.0, "mean of three") }
fn test_median_of_an_even_number() { assert(median([4.0, 1.0, 3.0, 2.0]) == 2.5, "between the two in the middle") }
''',
"checks": '''
pub fn not_empty(n: int) { if n == 0 { panic("this needs at least one value") } }
''',
"text": '''
fn line(n: int) -> str { repeat("-", n) }
pub fn frame(s: str) -> str { line(len(s)) + "\\n" + s + "\\n" + line(len(s)) }
fn test_frame() { assert(frame("ab") == "--\\nab\\n--", "two letters") }
'''}

class Module:
    def __init__(self, name, src):
        self.name = name; rows = src.split("\n"); self.imports, self.public, self.all = [], set(), set()
        for i, row in enumerate(rows):
            w = row.split()
            if w[:1] == ["import"]: self.imports.append(w[1]); rows[i] = ""
            if w[:2] == ["pub", "fn"]: rows[i] = row.replace("pub ", "", 1); self.public.add(w[2].split("(")[0].split("[")[0]); w = w[1:]
            if w[:1] == ["fn"]: self.all.add(w[1].split("(")[0].split("[")[0])
        self.src = "\n".join(rows)

def order(files, start):
    done, path = {}, []
    def visit(m, by):
        if m in done: return
        if m in path: raise EmberError("circular import: " + " -> ".join(path[path.index(m):] + [m]), 1, 1)
        if m not in files: raise EmberError(f"module '{m}' (imported by {by}) was not found", 1, 1)
        path.append(m); mod = Module(m, files[m])
        for x in mod.imports: visit(x, m)
        path.pop(); done[m] = mod
    visit(start, None); return done

def rename(mod, mods):
    """Replace names by full names. The lexer gives the places, so texts and comments stay untouched - except programs inside texts."""
    rows = mod.src.split("\n"); full = lambda m, n: n if m == "main" else f"test_{m}__{n[5:]}" if n[:5] == "test_" else f"{m}__{n}"; edits = []
    def walk(tokens):
        for i, t in enumerate(tokens):
            if t.kind != "NAME": continue
            before = tokens[i - 1].kind if i else ""; after = tokens[i + 1].kind if i + 1 < len(tokens) else ""
            if t.text in mod.imports and after == ".":
                n = tokens[i + 2]; other = mods[t.text]
                if n.text not in other.public:
                    raise EmberError(f"{mod.name}: '{n.text}' of module {t.text} is " + ("hidden; write pub in front of it" if n.text in other.all else "unknown"), n.line, n.col)
                edits.append((t.line, t.col, len(t.text) + 1 + len(n.text), full(t.text, n.text)))
            elif t.text in mod.all and before != ".": edits.append((t.line, t.col, len(t.text), full(mod.name, t.text)))
    walk(lex(mod.src))
    for line, col, length, new in sorted(edits, reverse=True):               # from the back: earlier places stay right
        r = rows[line - 1]; rows[line - 1] = r[:col - 1] + new + r[col - 1 + length:]
    return "\n".join(rows)

def link(files, start="main"):
    mods = order(files, start); return mods, "\n".join(rename(m, mods) for m in mods.values())

mods, program = link(FILES)
print("order:", " → ".join(mods)); VM(lower(ember.check(program))).run()
print("names in the result:", [w.split("(")[0] for w in program.split("fn ")[1:]])
out = io.StringIO()
with contextlib.redirect_stdout(out): run_tests(program)
print(out.getvalue().strip())
for change in ({"main": "import stats\nprint(stats.scale(1.0, 2))"}, {"main": "import stats\nprint(stats.maen([1.0]))"}, {"checks": "import stats\npub fn not_empty(n: int) {}"}, {"text": None}):
    files = {k: v for k, v in {**FILES, **change}.items() if v is not None}
    try: link(files); print("no error?")
    except EmberError as e: print("error:", e.msg)
```

**`Module`** reads the header lines with simple text operations; everything else is left to the real lexer.

**`order`** is the exercise from above; the exception carries the circle.

**`rename`** is a miniature *linker*: every definition gets a unique name (`stats__scale`), every use is directed to it. We work on the *text*, but with the places from the lexer: therefore a text like `"scale"` isn't changed. Editing from the back to the front keeps the remaining columns valid. (A complete solution would do this in the checker, on symbols. Then a local variable called `line` wouldn't be renamed by mistake either: here it would be, but consistently.)

**Hidden names** give a message that says what to do.

**The result** is a single program for the unchanged compiler. Many languages began exactly like this, and "bundlers" for JavaScript still work this way.
:::
