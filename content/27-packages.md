---
title: "Real Modules, Packages and Versions"
part: Part X · A Stronger Language
focus: ★ Core
time: 5 h
summary: How Ember got modules with names of their own and hidden parts - by a single walk over the tree, without a change in the checker or in any backend. Then other people's code - packages from the network, exact versions, a lock file, checksums, and the question which version is the right one if two packages disagree. With the safety rules that every package manager should have. Project - a package manager for a simulated network, with an attack that it detects.
---

## 27.1 Three files, one program

```text
geometry.em
    pub struct Point { x: float, y: float }
    pub fn dist(a: Point, b: Point) -> float { root(sq(a.x - b.x) + sq(a.y - b.y)) }
    fn sq(x: float) -> float { x * x }                    // no pub: hidden
    fn root(x: float) -> float { sqrt(x) }

main.em
    import geometry
    fn sq(x: int) -> int { x * x }                        // another sq: no conflict
    let a = geometry.Point(0.0, 0.0)
    print(geometry.dist(a, geometry.Point(3.0, 4.0)), sq(5))
```

If you ask for something hidden, or mistype a name, the compiler says so:

```text
error: 'sq' is private to the module geometry
 --> main.em:5:16
5 | print(geometry.sq(2.0))
  |                ^
hint: write 'pub' in front of it in geometry.em
```

**The rules**, in four lines: a module is a file. Names are hidden unless `pub` stands in front. From outside one writes `module.name`. `import geometry as g` gives a shorter name.

## 27.2 The trick: full names

How much of the compiler must change for this? One new pass, right after the parser. **Inside, each top-level name simply gets a longer name**: `sq` in geometry.em is called `geometry.sq` from then on, the one in main.em stays `sq`. After this walk the program is one long list of functions with different names, as before. The checker, the optimiser and all six backends notice nothing.

The dot is a stroke of luck: nobody can write `geometry.sq` as *one* name in the source code. So names from modules can never collide with the user's names. Compilers love this trick: C++ calls it **name mangling** (`_ZN8geometry2sqEd`).

The walk must know what is **local**:

```ember
let sq = 3
fn area(sq: int) -> int { sq * 2 }          // this sq is the parameter
print(area(5), sq)
```

Only a name that isn't a parameter, a `let`, a loop variable or a name in a pattern is a top-level name. So the pass carries a stack of scopes, exactly like the checker (Module 9), but without types.

:::exercise The walk
Expressions are tuples: `("name", x)`, `("num", n)`, `("call", f, args)` with `f` a name as text, `("dot", module, name, args)` for `geometry.dist(…)`, and `("let", x, value, body)`. Write `rename(e, prefix, own, imports, local=())`: every free name (also in `call`) that's in the set `own` gets `prefix` in front; `dot` becomes a `call` with the full name `module.name`. `imports` maps a module to the set of its *public* names; if the name isn't in there, raise `NameError("module.name")`. Local names stay as they are; `x` is local in the body of its `let`, not in the value.

```python starter
def rename(e, prefix, own, imports, local=()):
    if e[0] == "name":
        return ("name", prefix + e[1])
    return e
```

```python solution
def rename(e, prefix, own, imports, local=()):
    full = lambda x: prefix + x if x in own and x not in local else x
    go = lambda a, more=(): rename(a, prefix, own, imports, (*local, *more))
    if e[0] == "name": return ("name", full(e[1]))
    if e[0] == "num": return e
    if e[0] == "call": return ("call", full(e[1]), [go(a) for a in e[2]])
    if e[0] == "let": return ("let", e[1], go(e[2]), go(e[3], (e[1],)))
    _, module, name, args = e
    if name not in imports.get(module, ()): raise NameError(f"{module}.{name}")
    return ("call", f"{module}.{name}", [go(a) for a in args])
```

```python tests
r = lambda e, **k: rename(e, "m.", {"sq", "one"}, {"geo": {"dist"}}, **k)
check(r(("call", "sq", [("name", "one")])) == ("call", "m.sq", [("name", "m.one")]), "own names get the prefix")
check(r(("call", "print", [("num", 3)])) == ("call", "print", [("num", 3)]), "the library stays")
check(r(("let", "one", ("name", "one"), ("name", "one"))) == ("let", "one", ("name", "m.one"), ("name", "one")), "let one = one: the right one is the global")
check(r(("let", "sq", ("num", 1), ("call", "sq", [("num", 2)]))) == ("let", "sq", ("num", 1), ("call", "sq", [("num", 2)])), "a local function value")
check(r(("dot", "geo", "dist", [("name", "one")])) == ("call", "geo.dist", [("name", "m.one")]), "another module")
for bad in (("dot", "geo", "hidden", []), ("dot", "nowhere", "f", [])):
    try: r(bad); check(False, "not public or unknown")
    except NameError as e: check(str(e) == f"{bad[1]}.{bad[2]}", "a message for " + str(e))
```

**Line by line.** `full` contains the whole rule in one line: own, and not hidden by something local. In `let` the value is walked *before* the name becomes local, the body afterwards. The check of `pub` happens here too: later stages see only full names and can't know any more who asked.
:::

:::quiz multi
Which statements about this pass are right?
- [x] The backends needn't know that modules exist
- [x] It must run before type checking, since the checker looks names up
- [ ] It makes programs slower, because names are longer
- [x] Messages should still show the short name and the right file
> Names are gone in the finished program. The line number of each node says which file it comes from: Ember stores `file number × 2²⁰ + line` in one integer.
:::

## 27.3 Other people's code

```text
./ember.sh add https://example.org/anna/matrix.git#v1.2
```

This fetches a git repository into the folder `packages/matrix`, and writes one line into `packages.txt`:

```text
matrix https://example.org/anna/matrix.git 9f2c51d0b7…(40 digits)
```

**Not `v1.2`, but the commit.** A tag can be moved: tomorrow `v1.2` may be something else. The hash of a commit is calculated from the content; whoever changes a single letter gets another hash. So the same line gives the same program today, in five years, and on your colleague's computer. This is called a **lock file** (`Cargo.lock`, `package-lock.json`, `go.sum`).

`ember get` then fetches exactly these commits. Packages may need packages: their `packages.txt` is read as well.

**There's no central index** in Ember: any git address will do. Go began the same way. Large languages have a register (crates.io, PyPI, npm): it makes finding easier, but somebody must run it, guard it and settle quarrels about names.

:::quiz single
Why does a lock file belong into the repository of a *program*?
- [x] So that everybody builds the program from exactly the same sources, and an error can be reproduced
- [ ] Because the compiler can't read the network
- [ ] To save disk space
- [ ] It doesn't: it should be ignored
> For a *library* it matters less: there the program that uses it decides.
:::

## 27.4 Which version?

Your program needs `text` from 1.2 on, and `web`; `web` needs `text` from 1.4 on. Which `text` is taken? **Semantic versioning** gives numbers a meaning: 1.4.2 = *major* (something breaks), *minor* (something new, nothing breaks), *patch* (repairs). Then every 1.x from 1.4 on fits both.

Three schools:

- **The newest that fits** (npm, Cargo, pip). You get repairs at once, and new errors as well. The lock file freezes the choice.
- **The oldest that fits** (Go): of all demands "at least …" the largest one. The answer depends only on the files at hand, not on what was published this morning. No search, no solver.
- **Exactly this one, otherwise a message** (Ember): simplest, and fine for small projects.

And if one package needs 1.x and another 2.x? npm and Cargo take *both*; then a `Point` of version 1 isn't a `Point` of version 2, with puzzling messages. Go forces a new name for each major version (`text/v2`).

:::exercise The oldest version that fits all
`net` maps `(name, version)` to a dictionary of demands `{name: at least this version}`. Versions are tuples like `(1, 4)`. Write `choose(net, wishes)`: for each package that's needed (also indirectly) the largest demanded version. A version that's raised later brings its *own* demands along; the demands of lower versions seen on the way count too (as in Go). Missing versions raise `KeyError`.

```python starter
def choose(net, wishes):
    return dict(wishes)
```

```python solution
def choose(net, wishes):
    seen, todo, best = set(), list(wishes.items()), {}
    while todo:
        p = todo.pop()
        if p in seen: continue
        seen.add(p); name, version = p
        best[name] = max(version, best.get(name, version))
        todo += net[p].items()
    return best
```

```python tests
net = {("text", (1, 2)): {}, ("text", (1, 4)): {"chars": (1, 0)}, ("text", (1, 9)): {}, ("web", (2, 0)): {"text": (1, 4), "net": (1, 1)}, ("net", (1, 1)): {"text": (1, 2)}, ("chars", (1, 0)): {}}
check(choose(net, {"text": (1, 2)}) == {"text": (1, 2)}, "1.9 exists, but nobody asks for it")
check(choose(net, {"text": (1, 2), "web": (2, 0)}) == {"text": (1, 4), "web": (2, 0), "net": (1, 1), "chars": (1, 0)}, "the largest demand wins, and brings chars along")
circle = {("a", (1,)): {"b": (1,)}, ("b", (1,)): {"a": (2,)}, ("a", (2,)): {"b": (1,)}}
check(choose(circle, {"a": (1,)}) == {"a": (2,), "b": (1,)}, "packages may need each other")
try: choose(net, {"text": (3, 0)}); check(False, "unknown version")
except KeyError: check(True, "a version that doesn't exist")
check((1, 10) > (1, 9), "tuples, not texts: 1.10 comes after 1.9")
```

**Line by line.** A plain search through a graph: nodes are *package and version*, so `text 1.2` and `text 1.4` are visited separately. For each name the largest version is kept. There's no backtracking, because a demand can only push upwards; that's the whole beauty of the method.
:::

## 27.5 Safety

A package is a program by a stranger that runs with your rights. Rules that cost little:

- **Fixed content**: commit hash or checksum in the lock file, checked at every fetch.
- **Nothing runs while installing.** npm and pip may start scripts of a package during installation; many attacks used this. Ember only copies files.
- **No surprises in addresses.** A line such as `--upload-pack=…` in place of an address would be taken by git for an *option* and could start a program. So Ember accepts only `https://` or a folder, and puts `--` before the address. Data from files must never become options or commands.
- **Similar names**: `reqeusts` instead of `requests`. Read the name twice before you type `add`.
- **Fewer packages.** In 2016 an eleven-line package called left-pad disappeared from npm, and thousands of builds broke. A good standard library is a safety measure.

## Challenge questions

1. **Incremental.** With modules one could compile only what has changed. What must be known about a module so that the others needn't be compiled again?

:::answer Answer
Its *interface*: the names and types of everything that's `pub`. If the hash of the interface stays the same, users needn't be checked again. For the machine code more is needed: if the optimiser has inlined a function of the module, its *body* is part of the interface too, likewise the bodies of generic functions, because each user makes his own copies. So there's a choice: either no inlining across modules (fast builds, slower programs), or note for each compiled function which bodies went into it. Rust's incremental compiler goes further and asks for each single result which other results it used ("queries"); then it recalculates only those whose inputs have really changed.
:::

2. **Two versions at once.** A program contains `text 1` and `text 2`. What does our renaming pass need so that this works, and what remains confusing?

:::answer Answer
Only another prefix: `text@1.split` and `text@2.split` instead of `text.split`; each module knows from its own list which one it means. Functions work at once. Types are the trouble: `text@1.Word` and `text@2.Word` are different types, even if they look the same. A value from the one can't be passed to a function of the other, and the message "expected Word, found Word" is one of the most hated of all. The message must show the full names here. Global state exists twice as well: two caches, two settings.
:::

## Plan your project: a package manager

A network in memory, with packages, versions and an attacker. Your manager chooses versions, fetches, checks, and writes a lock file.

**What to build.** (1) Reading a list of wishes such as `web 2.0`. (2) The choice of versions as in the exercise, with an explanation *why* a version was taken. (3) A checksum over all files of a package. (4) A lock file; a second installation that takes it and compares. (5) Finally the program made of all modules, run by the real Ember.

**Milestones.** The same wishes give the same lock file; a changed file on the server is noticed; a circle in the imports is reported by Ember, not by the manager.

:::answer Full solution with line-by-line explanation
```python
import contextlib, hashlib, io, tempfile
from pathlib import Path
import ember
from ember.bytecode import VM
from ember.lower import lower

NET = {                                                                     # name → version → (demands, files)
    "text": {"1.0": ("", {"text.em": 'pub fn line(n: int) -> str { join(["-"; n], "") }'}),
             "1.3": ("", {"text.em": 'pub fn line(n: int) -> str { join(["-"; n], "") }\npub fn frame(s: str) -> str { line(len(s) + 2) + "\\n " + s + "\\n" + line(len(s) + 2) }'})},
    "stats": {"0.9": ("text 1.0", {"stats.em": 'import text\npub fn mean(xs: [float]) -> float { sum(xs) / float(len(xs)) }\npub fn report(xs: [float]) -> str { text.line(20) + "\\nmean: {mean(xs)}" }'})},
    "poster": {"2.0": ("text 1.3", {"poster.em": 'import text\npub fn show(s: str) { print(text.frame(s)) }'})},
}
version = lambda s: tuple(int(p) for p in s.split("."))
demands = lambda s: [tuple(w.split()) for w in s.split(",") if w.strip()]

def choose(wishes):
    """Name → (version, who asked for it). The largest of all demands 'at least'."""
    best, seen, todo = {}, set(), [(n, v, "you") for n, v in demands(wishes)]
    while todo:
        name, v, by = todo.pop(0)
        if name not in NET: raise LookupError(f"{by} need{'' if by == 'you' else 's'} '{name}', which doesn't exist")
        if v not in NET[name]: raise LookupError(f"{name} has no version {v}; there are {', '.join(NET[name])}")
        if name not in best or version(v) > version(best[name][0]): best[name] = (v, by)
        if (name, v) not in seen: seen.add((name, v)); todo += [(n, w, f"{name} {v}") for n, w in demands(NET[name][v][0])]
    return best

def checksum(files):
    h = hashlib.sha256()
    for name in sorted(files): h.update(f"{name}\0{len(files[name])}\0{files[name]}".encode())
    return h.hexdigest()

def install(wishes, folder, lock=None):
    """Without a lock: choose and write one. With a lock: exactly that, or an error."""
    if lock is None: plan = {n: (v, None) for n, (v, _) in sorted(choose(wishes).items())}
    else: plan = {n: (v, h) for n, v, h in (ln.split() for ln in lock.splitlines())}
    out = []
    for name, (v, want) in plan.items():
        files = NET[name][v][1]; have = checksum(files)
        if want and have != want: raise ValueError(f"{name} {v} isn't the same any more: expected {want[:10]}…, got {have[:10]}…. Nothing was installed.")
        out.append((name, v, have, files))
    for name, _, _, files in out:                                           # only now, after all checks, anything is written
        home = folder / "packages" / name; home.mkdir(parents=True, exist_ok=True)
        for f, text in files.items():
            if "/" in f or f.startswith("."): raise ValueError(f"the file name {f!r} leaves the folder of the package")
            (home / f).write_text(text)
    return "".join(f"{n} {v} {h}\n" for n, v, h, _ in out)

wishes = "stats 0.9, poster 2.0"
for n, (v, by) in choose(wishes).items(): print(f"{n} {v}   (needed by {by})")
with tempfile.TemporaryDirectory() as d:
    d = Path(d); lock = install(wishes, d); print(lock[:70], "...")
    main = 'import stats\nimport poster\nposter.show("three numbers")\nprint(stats.report([1.0, 2.0, 6.0]))'
    VM(lower(ember.check(main, folder=d))).run()
    try: ember.check('import text\nprint(text.lines(3))', folder=d)
    except ember.EmberError as e: print("the compiler:", e.msg, "|", e.hint)
    print("again with the lock:", install(wishes, d, lock) == lock)
    NET["text"]["1.3"][1]["text.em"] += '\nfn steal() { print("your password, please") }'        # an attacker changes a published version
    try: install(wishes, d, lock)
    except ValueError as e: print("alarm:", e)
for bad in ("text 9.9", "stats 0.9, magic 1.0"):
    try: choose(bad)
    except LookupError as e: print("problem:", e)
```

**`choose`** remembers *who* demanded the version: the question "why do I have text 1.3?" comes up daily in real projects (`npm explain`, `go mod why`).

**`checksum`** goes over name, length and content of each file, in a fixed order. Without the lengths two different sets of files could give the same text: `("a", "bc")` and `("ab", "c")`.

**`install`** checks *everything* before it writes *anything*. A half-finished installation is worse than none.

**File names from the network** are data of a stranger too: `../../.bashrc` would leave the folder. That's a classic error of unpacking programs ("zip slip").

**The compiler** finds the packages by itself: `find` in modules.py looks beside the program, then in `packages/name/`. The manager and the compiler only share this agreement about folders.
:::
