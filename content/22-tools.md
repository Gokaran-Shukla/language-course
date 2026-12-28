---
title: "Tools: What Makes a Language Pleasant"
part: Part VIII · A Complete Language
focus: ★★ Core
time: 6 h
summary: People don't choose a language for its grammar but for the experience of working with it. Interactive mode, formatter, debugger that can go backwards, profiler, tests, documentation, and one server that brings errors, completion and "go to definition" to every editor. And packages. How each works, and how little code it needs when the compiler is built well. Project - renaming, unused code and coverage for real Ember programs.
---

## 22.1 The compiler as a library

A compiler that only reads a file and writes a file can do nothing else. If its stages are *functions*, the tools almost fall out by themselves:

| Tool | Uses |
|---|---|
| Formatter | lexer (with comments) |
| Documentation | parser |
| Editor: errors, types, jump to definition | checker |
| Tests, debugger, profiler, REPL | checker + interpreter |

Ember's tools together have [200 lines](https://github.com/Gokaran-Shukla/language-course/blob/main/ember/tools.py). On your computer:

```text
./ember.sh run  program.em        ./ember.sh fmt   program.em       ./ember.sh repl
./ember.sh test program.em        ./ember.sh doc   program.em       ./ember.sh lsp
./ember.sh build program.em -o program       ./ember.sh profile program.em
```

## 22.2 The interactive mode

**R**ead, **E**val, **P**rint, **L**oop. For beginners the most important tool of all. In an interpreted language simple; with static types there are questions: what if a function is defined anew with another type? Ember keeps the source of all inputs and checks everything together with the new line; only the new part is executed. Slow for a thousand inputs, but simple and always right.

A detail that matters: recognise when an input isn't finished (more `{` than `}`), and continue asking.

## 22.3 The formatter

`gofmt` (2009) ended the discussions about spaces: *one* style, no options. Since then every new language has a formatter.

- Work on **tokens** (Ember): keep the author's line breaks, set only indentation and spaces. Simple, comments are no problem.
- Work on the **tree**: also break lines anew. For that there's a beautiful theory (Oppen 1980, Wadler 1998): a document consists of texts, *possible* line breaks, and groups; a group stays on one line if it fits.

Two properties to test: **the meaning stays** (same tokens before and after), and **twice = once** (idempotent).

:::exercise A pretty printer
Documents: a text; `("line",)`: a space, or a line break if the group is broken; `("nest", n, doc)`: indentation n deeper for the line breaks inside; `("cat", [docs])`; `("group", doc)`: on one line if it fits. Write `pretty(doc, width)`. A group fits if the group itself (up to its end) fits into the rest of the line. Outermost `line`s that aren't in a group are line breaks.

```python starter
def pretty(doc, width):
    if isinstance(doc, str): return doc
    if doc[0] == "line": return " "
    if doc[0] == "cat": return "".join(pretty(d, width) for d in doc[1])
    return pretty(doc[-1], width)
```

```python solution
def pretty(doc, width):
    def flat(d):
        if isinstance(d, str): return len(d)
        if d[0] == "line": return 1
        if d[0] == "cat": return sum(map(flat, d[1]))
        return flat(d[-1])
    out, col = [], 0
    def go(d, indent, broken):
        nonlocal col
        if isinstance(d, str): out.append(d); col += len(d)
        elif d[0] == "line":
            if broken: out.append("\n" + " " * indent); col = indent
            else: out.append(" "); col += 1
        elif d[0] == "nest": go(d[2], indent + d[1], broken)
        elif d[0] == "group": go(d[1], indent, broken and col + flat(d[1]) > width)
        else:
            for x in d[1]: go(x, indent, broken)
    go(doc, 0, True)
    return "".join(out)
```

```python tests
L = ("line",)
def call(f, *args):
    inner = []
    for i, a in enumerate(args): inner += [L, a] if i == 0 else [",", L, a]
    return ("group", ("cat", [f + "(", ("nest", 4, ("cat", inner)), L, ")"]))
d = call("draw", "circle", call("point", "100", "200"), "red")
check(pretty(d, 80) == "draw( circle, point( 100, 200 ), red )", "everything fits")
check(pretty(d, 30) == "draw(\n    circle,\n    point( 100, 200 ),\n    red\n)", "the outer group is broken, the inner one fits")
check(pretty(d, 14) == "draw(\n    circle,\n    point(\n        100,\n        200\n    ),\n    red\n)", "both broken")
check(pretty(("cat", ["a", L, "b"]), 80) == "a\nb", "outside of groups lines are real line breaks")
```

**Line by line.** `flat` measures a group as if it were on one line. The decision "broken or not" is made once per group and holds for all its lines; inner groups decide anew, but only if the outer one is broken. All modern formatters (Prettier, rustfmt, Black's relatives) work on this principle.
:::

## 22.4 The debugger

For the tree walker: a hook before each statement (Module 7). Ember records everything, so that one can also step *back*: try it with the [Studio's debugger](../studio.html?tab=debug).

For machine code: the compiler writes tables from addresses to lines and variables (DWARF, Module 20), and the debugger (gdb, lldb) sets **breakpoints** by overwriting an instruction with `int3` (one byte, `CC`): the processor stops there and calls the operating system.

## 22.5 The profiler

Where does the time go? Our intuition is almost always wrong. Two ways:

- **Counting** (Ember's `profile`): exact numbers of calls and steps, but the counting itself slows the program and distorts.
- **Sampling** (perf): look a thousand times a second where the program is. Hardly disturbs; what appears in 40 % of the samples takes about 40 % of the time.

:::quiz single
A profiler took 100 samples; a function appears in 4 of them. How much of the time does it take?
- [ ] Exactly 4 %
- [x] Probably somewhere between 1 and 10 %: so few samples are uncertain
- [ ] 4 seconds
- [ ] Nothing can be said at all
> With n samples and share p the uncertainty is about √(p(1−p)/n), here 2 %, so roughly 0–8 % at 95 %. Take more samples before optimising.
:::

## 22.6 One server for all editors

Formerly every language needed a plug-in for every editor: m × n. In 2016 Microsoft published the **Language Server Protocol** (LSP): the editor starts your program and exchanges JSON messages over standard input and output: m + n.

```json
→ {"id": 7, "method": "textDocument/definition", "params": {"textDocument": {"uri": "file:///a.em"}, "position": {"line": 4, "character": 11}}}
← {"id": 7, "result": {"uri": "file:///a.em", "range": {"start": {"line": 1, "character": 0}, "end": {"line": 1, "character": 0}}}}
```

Every editor that knows LSP (VS Code, Neovim, Emacs, Zed …) then shows errors while typing, types on hovering, jumps to definitions, completes and formats. Ember's server has 60 lines. With an AI assistant the same information (types, errors) helps to check generated code.

The difficulty: while someone is typing, the program is *always* broken. A good server uses the last valid state for the rest, and a parser that recovers from errors (Module 5).

## 22.7 Packages

A manifest (name, version, dependencies), a registry, a solver for versions (Module 11), a lock file with checksums. More important than technology is trust: who may publish? Can a version be removed? (npm, 2016: one author withdrew eleven lines called `left-pad`, and thousands of projects broke.) To begin with, "a package is a git repository with a tag" is enough; Go lives well with it.

:::exercise Go to definition
A simplified program: a list of tuples `(line, kind, name)`, in the order of the text; kinds: `"open"` and `"close"` (scopes, name `None`), `"def"`, `"use"`. A definition holds from its line to the end of its scope; inner ones hide outer ones. Write `definition(program, line, name)`: the line of the definition that the use of `name` in `line` refers to, or `None`. And `references(program, line, name)`: all lines (definition and uses, sorted) that belong to the same variable as the one used or defined in `line`.

```python starter
def definition(program, line, name):
    for l, kind, n in program:
        if kind == "def" and n == name: return l

def references(program, line, name):
    return [l for l, kind, n in program if n == name]
```

```python solution
def resolve(program):
    """(line, name) → line of its definition, for definitions and uses"""
    scopes, out = [{}], {}
    for l, kind, n in program:
        if kind == "open": scopes.append({})
        elif kind == "close": scopes.pop()
        elif kind == "def": scopes[-1][n] = l; out[l, n] = l
        else: out[l, n] = next((s[n] for s in reversed(scopes) if n in s), None)
    return out

def definition(program, line, name):
    return resolve(program).get((line, name))

def references(program, line, name):
    r = resolve(program); d = r.get((line, name))
    return [] if d is None else sorted(l for (l, n), to in r.items() if n == name and to == d)
```

```python tests
p = [(1, "def", "x"), (2, "use", "x"), (3, "open", None), (4, "use", "x"), (5, "def", "x"), (6, "use", "x"), (7, "close", None), (8, "use", "x"), (9, "use", "y")]
check(definition(p, 4, "x") == 1, "before the inner definition the outer one counts")
check(definition(p, 6, "x") == 5, "then the inner one")
check(definition(p, 8, "x") == 1, "after the block the outer one again")
check(definition(p, 9, "y") is None, "unknown")
check(references(p, 8, "x") == [1, 2, 4, 8] and references(p, 5, "x") == [5, 6], "two different variables of the same name")
```

**Line by line.** `resolve` is the checker of Module 9, reduced to names. "Rename variable" is now trivial: change exactly the lines of `references`. A text search would have changed all six, and the program.
:::

:::quiz multi
What belongs to a good first release of a language?
- [x] A formatter without options
- [x] Error messages with places and hints
- [ ] A graphical user interface of its own
- [x] Something to try in the browser, without installation
> Whoever has to install something first, mostly doesn't.
:::

## Challenge questions

1. **Time travel.** Ember's debugger stores all variables at every step. How do professional tools (rr, UndoDB) manage with programs of billions of steps?

:::answer Answer
They record only what comes from outside: results of system calls, times, the order of threads. Everything else is deterministic and can be calculated again. "One step back" = go to the last snapshot (made every few seconds, cheap with fork and copy-on-write) and run forward until one instruction before. A hardware counter of executed branches tells exactly where that is. Cost of recording: often below a factor of 2. For a language runtime of your own the idea is easy to copy: record the results of `read_line`, `clock` and random numbers; then every run can be repeated exactly.
:::

2. **Warnings in the editor or in the compiler?** Go reports an unused import as an *error*. Why, and why do many hate it?

:::answer Answer
Reason: unused imports slow down compilation, and warnings are ignored in large projects until there are thousands; an error can't be ignored. The annoyance: when trying things out one comments out a line, and suddenly the program doesn't compile because of an import. The solution in practice was a *tool*: `goimports` adds and removes imports when saving. The lesson: strictness is bearable if a tool does the work. For unused variables Ember only warns; a strict mode for the build server, a tolerant one for experiments would be a good compromise.
:::

## Plan your project: rename, dead code, coverage

Three tools for *real* Ember programs, built on Ember's checker and interpreter.

**What to build.** (1) An index: which name at which place belongs to which definition? The checker has already written it into the tree (`node.ref`). (2) *Rename* that changes only the right places, and refuses if the new name would change the meaning. (3) *Dead code*: functions that can't be reached from the main program. (4) *Coverage*: which lines did the run never touch? (5) A test for the renaming: the program must behave the same afterwards.

**Milestones.** Three different `x` are kept apart; the renamed program prints the same; coverage shows the branch that's never taken.

:::answer Full solution with line-by-line explanation
```python
import re
import ember
from ember.interp import Interpreter
from ember.lexer import EmberError
from ember.parser import Node

SRC = '''let x = 10
fn area(w: int, h: int) -> int { w * h }
fn unused(x: int) -> int { helper(x) }
fn helper(x: int) -> int { x + 1 }
fn grade(p: int) -> str {
    if p > 90 { "very good" }
    else if p > 50 { "passed" }
    else { "failed" }
}
fn show(x: int) {
    let area2 = area(x, 3)
    print("x = {x}, area {area2}")
    if x > 5 {
        let x = area2 - 1
        print(x, grade(x * 3))
    } else {
        print("small", x)
    }
}
for i in 0..3 { show(x + i) }
'''

def walk(n):
    if isinstance(n, Node):
        yield n
        for v in list(n.fields().values()): yield from walk(v)
    elif isinstance(n, (list, tuple)):
        for v in n: yield from walk(v)

class Index:
    def __init__(self, src):
        self.src = src; self.c = ember.check(src); self.items = [n for n in self.c.items if id(n) not in self.c.lib]; self.places = {}
        mine = {n.name: n for n in self.items if n.kind == "Fn"}
        for n in walk(self.items):
            r = getattr(n, "ref", None)
            if n.kind == "Name" and r:
                if r[0] == "local": self.places[n.line, n.col] = ("local", r[1].line, r[1].col, n.name)        # its place of definition identifies a variable
                elif r[0] == "global" or r[0] == "fn" and n.name in mine: self.places[n.line, n.col] = (r[0], n.name)
        self.globals = {n.name for n in self.items if n.kind == "Let"}; self.fns = mine
    def symbol(self, line, word):
        """What does the first occurrence of this word in this line mean?"""
        col = re.search(rf"\b{word}\b", self.src.split("\n")[line - 1]).start() + 1
        return self.places.get((line, col)) or next((s for s in self.places.values() if s[0] == "local" and s[1] == line and s[3] == word), None) or (("fn", word) if word in self.fns else ("global", word))
    def all_places(self, sym):
        out = {p for p, s in self.places.items() if s == sym}
        for i, row in enumerate(self.src.split("\n"), 1):                             # the definition itself
            for m in re.finditer(rf"\b{sym[-1]}\b", row):
                before = row[:m.start()]
                if sym[0] == "local" and i == sym[1] and m.start() + 1 >= sym[2] and not any(p[0] == i and p[1] == m.start() + 1 for p in self.places): out.add((i, m.start() + 1)); break
                if sym[0] == "fn" and before.endswith("fn ") or sym[0] == "global" and re.search(r"^(let|var) $", before): out.add((i, m.start() + 1))
        return sorted(out)

def output(src): o = []; Interpreter(ember.check(src), o.append).run(); return "".join(o)

def rename(src, line, old, new):
    ix = Index(src); sym = ix.symbol(line, old); places = ix.all_places(sym); rows = src.split("\n")
    for l, c in reversed(places):
        assert rows[l - 1][c - 1:c - 1 + len(old)] == old, (l, c)
        rows[l - 1] = rows[l - 1][:c - 1] + new + rows[l - 1][c - 1 + len(old):]
    out = "\n".join(rows)
    try: again = Index(out)
    except EmberError as e: return None, f"refused: {e.msg}"
    shape = lambda ix: [(s[0], s[1]) if s[0] == "local" else (s[0], "*" if s[-1] in (old, new) else s[-1]) for _, s in sorted(ix.places.items())]      # who refers to which definition?
    if shape(ix) != shape(again): return None, f"refused: '{new}' would change the meaning of another place"
    return out, f"{len(places)} places in the lines {sorted({l for l, _ in places})}"

before = output(SRC); print(before)
for line, old, new in ((1, "x", "start"), (10, "x", "width"), (14, "x", "rest"), (2, "area", "surface"), (10, "x", "area2")):
    out, msg = rename(SRC, line, old, new); print(f"rename {old} (line {line}) → {new}: {msg}" + ("" if out is None else f"; same output: {output(out) == before}"))
    if (line, new) == (14, "rest"): print("   " + "\n   ".join(out.split("\n")[12:16]))

ix = Index(SRC); calls = {name: {s[1] for n in walk(f) for s in [ix.places.get((n.line, n.col))] if s and s[0] == "fn"} for name, f in ix.fns.items()}
start = {s[1] for n in walk([n for n in ix.items if n.kind != "Fn"]) for s in [ix.places.get((n.line, n.col))] if s and s[0] == "fn"} | {"main"} & set(ix.fns)
alive, work = set(), list(start)
while work:
    f = work.pop()
    if f not in alive: alive.add(f); work += calls[f]
print("never called:", sorted(set(ix.fns) - alive), "(helper is called only by unused)")

seen = {}
i = Interpreter(ix.c, lambda s: None); i.hook = lambda it, n, env: seen.__setitem__(n.line, seen.get(n.line, 0) + 1); i.run()
want = {n.line for n in walk(ix.items) if n.kind in ("Expr", "Let", "Assign", "Return", "For", "While")}
hit = {l for l in want if seen.get(l)}; print(f"coverage: {len(hit)} of {len(want)} lines")
for l, row in enumerate(SRC.split("\n")[:-1], 1): print(f"{seen.get(l, 0) if l in want else '':>4} {'!' if l in want - hit else ' '} {row}")
```

**`Index`** collects from the tree what the checker has found out: every name knows its definition. For the inner programs in texts (`"x = {x}"`) it works too, because the parser has given them their real places.

**`rename`** changes from the back to the front, so that the places stay valid. Then the clever part: the new program is checked *again*, and the "shape" of all references (who points to which definition?) must be the same as before. So capturing is discovered: renaming x to `area2` would suddenly let two variables collide.

**Dead code** is the marking phase of a garbage collector: roots are the calls of the main program; what isn't reached is dead, also functions that are called only by dead ones.

**Coverage** uses the hook of the debugger. The marked lines show what your tests have never tried: here the branches "very good" or "failed", the small case, and the dead functions.
:::
