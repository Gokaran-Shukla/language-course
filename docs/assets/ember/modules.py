"""Step 2b of Ember: programs of several files. Every module gets its own names: inside of geometry.em the function area is really called geometry.area.
This pass walks once over the tree of each file, knows which names are local, and writes the full names in. MIT License."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from .lexer import FILES, KEYWORDS, EmberError
from .parser import Node, Parser, head

LIB = Path(__file__).resolve().parent / "lib"


def find(name: str, folder) -> Path | None:
    """Beside the program, then among its packages, then in the library."""
    here = Path(folder or ".")
    return next((p for p in (here / f"{name}.em", here / "packages" / name / f"{name}.em", LIB / f"{name}.em") if p.exists()), None)


def load(src: str, keywords=None, folder=None, parser=Parser) -> list:
    """Source text -> the declarations of the whole program, those of its modules first."""
    FILES[:] = [None]; done, path, out = {}, [], []
    def read(p: Path, by):
        text = p.read_text(encoding="utf-8"); FILES.append((p.name, text)); return parser(text, by, line=1 + ((len(FILES) - 1) << 20)).program()
    def whole(items, where, seen):                                        # import "file.em": as if the text stood here
        for n in items:
            if n.kind != "Import" or not n.text: yield n; continue
            p = (Path(where or ".") / n.name).resolve()
            if p in seen: continue
            seen.add(p)
            if not p.exists(): raise EmberError(f"the file '{n.name}' doesn't exist", n.line, n.col)
            yield from whole(read(p, keywords), p.parent, seen)
    def module(items, where, prefix):
        items = list(whole(items, where, set())); known = {}
        for n in items:
            if n.kind == "Import": known[n.alias] = visit(n, where)
        Rename(items, prefix, known); out.extend(n for n in items if n.kind != "Import")
        return {n.short: (n.name, n.public, n) for n in items if hasattr(n, "short")} | {v: (f"{prefix}{v}", n.public, n) for n in items if n.kind == "Enum" for v in n.shorts}
    def visit(n, where):
        p = find(n.name, where)
        if not p: raise EmberError(f"there's no module '{n.name}'", n.line, n.col, f"looked for {n.name}.em beside the program, in packages/{n.name}/ and in the library", len(n.name))
        p = p.resolve()
        if p in path: raise EmberError("modules import each other in a circle: " + " → ".join(x.stem for x in path[path.index(p):] + [p]), n.line, n.col)
        if p not in done: path.append(p); done[p] = module(read(p, KEYWORDS), p.parent, n.name + "."); path.pop()
        return n.name, done[p]
    module(parser(src, keywords).program(), folder, ""); return out


def library(p: Path, parser=Parser):
    """The part of the library that's always there. Its lines get numbers of their own, so that messages can say where they are."""
    text = p.read_text(encoding="utf-8"); FILES.append((f"the library ({p.name})", text)); return parser(text, KEYWORDS, line=1 + ((len(FILES) - 1) << 20)).program()


class Rename:
    """Gives all top-level names of one file their full name, and resolves geometry.area."""
    def __init__(self, items, prefix, known):
        self.known, self.own, self.types, self.scopes = known, {}, {}, []
        for n in items:
            if n.kind in ("Fn", "Struct", "Enum", "Let") and " " not in n.name:
                (self.types if n.kind in ("Struct", "Enum") else self.own)[n.name] = prefix + n.name
                if n.kind == "Struct": self.own[n.name] = prefix + n.name
                if n.kind == "Enum": self.own |= {v: prefix + v for v, _ in n.variants}
        for n in items:
            k = n.kind
            if k == "Import": continue
            if k in ("Fn", "Struct", "Enum", "Let"): n.short = n.name; n.public = getattr(n, "public", False)
            g = {a for a, _ in getattr(n, "generics", [])}
            if k == "Struct":
                for _, t in n.fieldlist: self.type(t, g)
            if k == "Enum": n.shorts = [v for v, _ in n.variants]; [self.type(t, g) for _, ts in n.variants for t in ts]; n.variants = [(prefix + v, ts) for v, ts in n.variants]
            if k == "Fn":
                for _, t in n.params: self.type(t, g)
                if n.ret: self.type(n.ret, g)
                self.g = g; self.scopes = [{p for p, _ in n.params}]; self.walk(n.body)
                n.name = " ".join([n.name.split()[0]] + [head(t) for _, t in n.params]) if " " in n.name else prefix + n.name; continue
            self.g = g; self.scopes = []
            if k == "Let":
                if n.type: self.type(n.type, g)
                self.walk(n.value)
            if k not in ("Struct", "Enum", "Let"): self.walk(n)
            if k in ("Struct", "Enum", "Let"): n.name = prefix + n.name

    def local(self, name): return any(name in s for s in self.scopes)

    def full(self, alias, name, n):
        """geometry.area: is there such a name, and may one use it?"""
        module, names = self.known[alias]
        if name not in names:
            from .checker import distance
            near = min(names, key=lambda x: distance(x, name), default=""); raise EmberError(f"the module {module} has no '{name}'", n.line, n.col, f"did you mean '{near}'?" if near and distance(near, name) <= max(1, len(name) // 3) else "")
        f, public, d = names[name]
        if not public: raise EmberError(f"'{name}' is private to the module {module}", n.line, n.col, f"write 'pub' in front of it in {module}.em")
        return f

    def type(self, t, g):
        a, dot, b = t.name.partition(".")
        if dot:
            if a not in self.known: raise EmberError(f"unknown module '{a}'", t.line, t.col, f"write 'import {a}' at the top")
            t.name = self.full(a, b, t)
        elif t.name not in g and t.name in self.types: t.name = self.types[t.name]
        for x in t.args: self.type(x, g)

    def inner(self, f, names=()): self.scopes.append(set(names)); f(); self.scopes.pop()

    def walk(self, n):
        if isinstance(n, (list, tuple)):
            for x in n: self.walk(x)
            return
        if not isinstance(n, Node): return
        k = n.kind
        if k == "Name":
            if not self.local(n.name) and n.name in self.own: n.name = self.own[n.name]
        elif k == "Call" and getattr(n, "method", False) and self.module(n.args[0]):
            n.f.name = self.full(n.args[0].name, n.f.name, n.f); del n.args[0]; n.method = False; self.walk(n.args)
        elif k == "Field" and self.module(n.a): f = self.full(n.a.name, n.name, n); n.kind = "Name"; del n.a; n.name = f
        elif k == "Block": self.inner(lambda: self.walk(n.body))
        elif k == "Let":
            if n.type: self.type(n.type, self.g)
            self.walk(n.value)
            if self.scopes: self.scopes[-1].add(n.name)
        elif k == "For": self.walk(n.start); self.walk(n.stop); self.inner(lambda: self.walk(n.body), [n.name])
        elif k == "Lambda":
            for _, t in n.params:
                if t: self.type(t, self.g)
            if n.ret: self.type(n.ret, self.g)
            self.inner(lambda: self.walk(n.body), [p for p, _ in n.params])
        elif k == "Match":
            self.walk(n.value)
            for p, g, b, _ in n.arms: self.inner(lambda: (self.pattern(p), self.walk(g), self.walk(b)))
        else: self.walk(list(n.fields().values()))

    def module(self, n): return n.kind == "Name" and n.name in self.known and not self.local(n.name)

    def pattern(self, p):
        if p.kind != "PCon": return
        a, dot, b = p.name.partition(".")
        if dot:
            if a not in self.known: raise EmberError(f"unknown module '{a}'", p.line, p.col)
            p.name = self.full(a, b, p)
        elif p.name in self.own and (p.args is not None or p.name[0].isupper()): p.name = self.own[p.name]
        elif p.args is None: self.scopes[-1].add(p.name)
        for q in p.args or []: self.pattern(q)


# ---------------------------------------------------------------- packages: other people's modules, one folder each, fixed to one exact version
def git(*args, cwd=None):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode: raise EmberError(f"git {args[0]} failed: {r.stderr.strip()[-300:]}")
    return r.stdout.strip()


def packages(folder: Path, add: str | None = None) -> list[str]:
    """packages.txt holds one line for each package: name, address, commit. It's the list of wishes and the exact record at the same time."""
    table = folder / "packages.txt"; rows = [ln.split() for ln in table.read_text().splitlines() if ln.strip() and ln[0] != "#"] if table.exists() else []; new = []
    if add:
        url, _, tag = add.partition("#"); name = re.sub(r"\.git$", "", url.rstrip("/").split("/")[-1]).replace("-", "_")
        if not re.fullmatch(r"[A-Za-z_]\w*", name): raise EmberError(f"'{name}' can't be the name of a module")
        if url.startswith("-") or tag.startswith("-") or not (re.match(r"https://", url) or Path(url).exists()): raise EmberError("the address must begin with https:// or be a folder on this computer")
        rows = [r for r in rows if r[0] != name] + [[name, url, tag or "HEAD"]]; shutil.rmtree(folder / "packages" / name, ignore_errors=True)
    todo, fixed = [(r, "this program") for r in rows], {}
    while todo:
        (name, url, commit), by = todo.pop(0)
        if name in fixed:
            if fixed[name][0][2] != commit: raise EmberError(f"{by} needs {name} at {commit[:10]}, but {fixed[name][1]} needs {fixed[name][0][2][:10]}")
            continue
        home = folder / "packages" / name
        if not home.exists(): git("clone", "--quiet", "--", url, str(home))
        git("checkout", "--quiet", commit if commit == "HEAD" or re.fullmatch(r"[0-9a-f]{40}", commit) else f"tags/{commit}", cwd=home); commit = git("rev-parse", "HEAD", cwd=home)
        if not (home / f"{name}.em").exists(): raise EmberError(f"the package {name} has no file {name}.em")
        fixed[name] = ([name, url, commit], by); new.append(f"{name} {commit[:10]}"); inner = home / "packages.txt"
        if inner.exists(): todo += [(ln.split(), name) for ln in inner.read_text().splitlines() if ln.strip() and ln[0] != "#"]
    table.write_text("# name, address, commit. Made by 'ember add'; 'ember get' fetches exactly these.\n" + "".join(" ".join(r) + "\n" for r, _ in fixed.values())); return new
