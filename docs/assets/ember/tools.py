"""The tools around the language: formatter, tests, profiler, debugger, documentation, interactive mode, language server. MIT License."""
from __future__ import annotations

import json
import re
import sys

from . import check, values as V
from .checker import show as show_type
from .interp import Interpreter
from .lexer import KEYWORDS, EmberError, lex
from .parser import BINARY, Node, parse

TIGHT = {"(", "[", ".", ")", "]", ",", ":", ";", "..", "~"}


def format_source(src: str) -> str:
    """One style for everybody: four spaces, one space around operators. Lines stay where the author broke them."""
    lines: dict[int, list] = {}
    toks = lex(src, comments=True)
    for t in toks:
        if t.kind not in ("NL", "EOF"): lines.setdefault(t.line, []).append(t)
    out, depth, blank, lams = [], 0, 0, 0
    for n in range(1, src.count("\n") + 2):
        ts = lines.get(n)
        if not ts: blank += 1; continue
        if blank and out: out.append("")
        blank = 0; s, prev, before = "", None, None; first = 0
        for t in ts:
            if t.kind in (")", "]", "}"): first += 1
            else: break
        pad = depth - first
        for t in ts:
            k = t.kind; bar = k == "|" and (prev is None or prev.kind in ("(", ",", "=", "=>", "return", "[", ":", "{", "else") or lams)
            if bar: lams = 0 if lams else 1
            unary = prev is not None and prev.kind == "-" and (before is None or before.kind in BINARY or before.kind in ("(", "[", ",", "=", "return", "{", ":", "=>", "..", "if", "while", "+=", "-=", "*=", "/=", ";", "in"))
            glue = prev is None or k in (")", "]", ",", ":", ";", ".", "..") or prev.kind in ("(", "[", ".", "..", "~") or unary or (k in ("(", "[") and (prev.kind in ("NAME", ")", "]") or prev.kind == "fn")) \
                or (bar and not lams) or (prev.kind == "|" and lams and not bar) or (k == "}" and prev.kind == "{")
            if k == "COMMENT" and prev is not None: glue = False
            s += ("" if glue else " ") + t.text; before, prev = prev, t
            depth += (k in ("(", "[", "{")) - (k in (")", "]", "}"))
        out.append("    " * max(0, pad) + s)
    return "\n".join(out) + "\n"


def run_tests(src: str, out=print, folder=None) -> tuple[int, int]:
    """Runs every function whose name begins with test_. A test fails if it panics."""
    if "main" not in src: src += "\nfn main() { }\n"
    c = check(src, folder=folder); good = bad = 0
    for f in [n for n in c.items if n.kind == "Fn" and n.name.startswith("test_") and not n.params]:
        i = Interpreter(c, lambda s: None)
        try:
            for n in c.script: i.stmt(n, {})
            from .interp import Function
            i.call(Function(f, {}), []); good += 1; out(f"  ok      {f.name}")
        except EmberError as e: bad += 1; out(f"  FAILED  {f.name}: {e.msg} (line {e.line})")
    out(f"{good} passed, {bad} failed"); return good, bad


def profile(src: str, out=print, dialect="ember"):
    c = check(src, dialect=dialect); i = Interpreter(c, lambda s: None); i.profile = {}; i.run(); total = max(1, i.steps)
    out(f"{'steps':>10} {'share':>6} {'calls':>8}  function (without the functions that it calls)")
    for name, (calls, steps) in sorted(i.profile.items(), key=lambda x: -x[1][1])[:15]: out(f"{steps:10d} {100 * steps / total:5.1f}% {calls:8d}  {name}")


class Stop(Exception): pass


class Debugger:
    """Records the run: for every statement the line, the call stack and the variables. So one can step backwards too."""
    def __init__(self, src: str, limit=5000, dialect="ember"):
        self.frames, self.output, self.error = [], [], ""
        c = check(src, dialect=dialect); names = {}
        def visit(n):
            if isinstance(n, Node):
                for l in getattr(n, "locals", []): names[l.id] = l.name
                if hasattr(n, "local"): names[n.local.id] = n.local.name
                for v in n.fields().values(): visit(v)
            elif isinstance(n, (list, tuple)): [visit(x) for x in n]
        visit(c.items); lib = c.lib; prelude_lines = {id(n) for n in c.items if id(n) in lib}
        def hook(i, n, env):
            if any(s in i.c.fns and id(i.c.fns[s]) in prelude_lines for s in i.stack): return                    # don't walk through the library
            if len(self.frames) >= limit: raise Stop
            self.frames.append({"line": n.line, "stack": list(i.stack), "vars": {names.get(k, "?"): V.show(v, True) for k, v in env.items() if k in names}, "globals": {k: V.show(v, True) for k, v in i.globals.items()}, "out": len(self.output)})
        i = Interpreter(c, self.output.append); i.hook = hook
        try: i.run()
        except Stop: self.error = f"stopped after {limit} steps"
        except EmberError as e: self.error = f"panic in line {e.line}: {e.msg}"


def documentation(src: str) -> str:
    """Markdown from the comments in front of functions and types."""
    lines, o = src.split("\n"), []
    for n in parse(src):
        if n.kind not in ("Fn", "Struct", "Enum"): continue
        k, text = n.line - 2, []
        while k >= 0 and lines[k].strip().startswith("//"): text.insert(0, lines[k].strip()[2:].strip()); k -= 1
        o.append(f"### `{lines[n.line - 1].split('{')[0].strip()}`\n\n" + (" ".join(text) or "*no description*") + "\n")
    return "\n".join(o)


class Repl:
    """The interactive mode. Everything entered so far is checked again together with the new line; only the new part runs."""
    def __init__(self, out=sys.stdout.write): self.src, self.globals, self.out = [], {}, out

    def enter(self, text: str):
        items = parse(text)
        if len(items) == 1 and items[0].kind == "Expr" and items[0].value.kind not in ("If", "Match"):
            c = check("\n".join(self.src + [text])); t = c.script[-1].value.ty
            if show_type(t) != "unit": text = f"print({text})"
        names = {n.name for n in items if n.kind in ("Fn", "Struct", "Enum", "Let")}
        keep = [s for s in self.src if not names & {n.name for n in parse(s) if n.kind in ("Fn", "Struct", "Enum", "Let")}]               # a new definition replaces the old one
        c = check("\n".join(keep + [text] + ([] if any(n.kind == "Expr" for n in items) else ["print()"])))
        i = Interpreter(c, self.out); i.globals = self.globals; old = len(parse("\n".join(keep))) if keep else 0
        for n in c.script[len([n for s in keep for n in parse(s) if n.kind == "Let"]):]:
            if n.kind == "Expr" and not any(x.kind == "Expr" for x in items): break
            i.stmt(n, {})
        del old
        if any(n.kind in ("Fn", "Struct", "Enum", "Let") for n in items): self.src = keep + [text]

    def loop(self):
        print("Ember. An empty line runs an open block; :quit ends.")
        buf = ""
        while True:
            try: line = input("... " if buf else "> ")
            except EOFError: print(); return
            if line.strip() in (":quit", ":q"): return
            buf += line + "\n"
            if buf.count("{") > buf.count("}") and line.strip(): continue
            if buf.strip():
                try: self.enter(buf.strip())
                except EmberError as e: print(e.show(buf))
            buf = ""


class LanguageServer:
    """The part of the Language Server Protocol that makes an editor useful: errors while typing, types on hover, jump to the definition, completion."""
    def __init__(self): self.docs = {}

    def position(self, uri, pos):
        line = self.docs[uri].split("\n")[pos["line"]] if uri in self.docs else ""
        for m in re.finditer(r"\w+", line):
            if m.start() <= pos["character"] <= m.end(): return m.group(), m.start()
        return "", 0

    def diagnostics(self, uri):
        out = []
        def add(e, level): out.append({"range": {"start": {"line": max(0, e.line - 1), "character": max(0, e.col - 1)}, "end": {"line": max(0, e.line - 1), "character": max(0, e.col - 1) + e.width}}, "severity": level, "source": "ember", "message": e.msg + (f"\n{e.hint}" if e.hint else "")})
        try: self.last = c = check(self.docs[uri]); [add(w, 2) for w in c.warnings]
        except EmberError as e: add(e, 1)
        return {"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics", "params": {"uri": uri, "diagnostics": out}}

    def names(self, uri):
        """Every name with its type: (line, column, name, type, line of the definition)"""
        try: c = check(self.docs[uri])
        except EmberError: return []
        out = []
        def visit(n):
            if isinstance(n, Node):
                if n.kind == "Name" and n.ty is not None: r = n.ref; d = r[1].line if r[0] in ("local", "fn") else c.globals[n.name].line if r[0] == "global" else c.enums[r[1]].line; out.append((n.line, n.col, n.name, show_type(n.ty), d))
                elif n.kind == "Let": out.append((n.line, n.col, n.name, show_type(n.local.ty if hasattr(n, "local") else n.gty), n.line))
                for v in n.fields().values(): visit(v)
            elif isinstance(n, (list, tuple)): [visit(x) for x in n]
        visit([n for n in c.items if id(n) not in c.lib]); return out

    def handle(self, m) -> list:
        k, p = m.get("method"), m.get("params", {}); reply = lambda r: [{"jsonrpc": "2.0", "id": m["id"], "result": r}]
        if k == "initialize": return reply({"capabilities": {"textDocumentSync": 1, "hoverProvider": True, "definitionProvider": True, "completionProvider": {}, "documentFormattingProvider": True}})
        if k == "shutdown": return reply(None)
        if k in ("textDocument/didOpen", "textDocument/didChange"):
            uri = p["textDocument"]["uri"]; self.docs[uri] = p["textDocument"]["text"] if k.endswith("Open") else p["contentChanges"][-1]["text"]; return [self.diagnostics(uri)]
        if k in ("textDocument/hover", "textDocument/definition"):
            uri = p["textDocument"]["uri"]; w, col = self.position(uri, p["position"])
            for line, c, name, t, d in self.names(uri):
                if line == p["position"]["line"] + 1 and name == w and abs(c - 1 - col) < 1:
                    if k.endswith("hover"): return reply({"contents": {"kind": "markdown", "value": f"```ember\n{name}: {t}\n```"}})
                    return reply({"uri": uri, "range": {"start": {"line": d - 1, "character": 0}, "end": {"line": d - 1, "character": 0}}})
            return reply(None)
        if k == "textDocument/completion": words = set(re.findall(r"[A-Za-z_]\w+", self.docs.get(p["textDocument"]["uri"], ""))) | set(KEYWORDS); return reply([{"label": w} for w in sorted(words)])
        if k == "textDocument/formatting":
            uri = p["textDocument"]["uri"]
            try: new = format_source(self.docs[uri])
            except EmberError: return reply([])
            return reply([{"range": {"start": {"line": 0, "character": 0}, "end": {"line": 10 ** 6, "character": 0}}, "newText": new}])
        return reply(None) if "id" in m else []

    def serve(self, inp=None, out=None):
        inp, out = inp or sys.stdin.buffer, out or sys.stdout.buffer
        while True:
            n = 0
            while (h := inp.readline().strip()):
                if h.lower().startswith(b"content-length:"): n = int(h.split(b":")[1])
            if not n: return
            m = json.loads(inp.read(n))
            if m.get("method") == "exit": return
            for r in self.handle(m): b = json.dumps(r).encode(); out.write(b"Content-Length: %d\r\n\r\n" % len(b) + b); out.flush()
