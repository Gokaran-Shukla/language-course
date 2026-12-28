#!/usr/bin/env python3
"""Static-site builder for the Build Your Own Programming Language course.

Reads content/NN-slug.md and produces a self-contained website in docs/ (GitHub Pages).

Custom syntax on top of Markdown
--------------------------------
Math        $...$ inline and $$...$$ display (KaTeX, rendered at build time; macros \\ket \\bra \\braket \\expval \\Tr …)
Code fences
    ```python          runnable Python (Pyodide in the browser, NumPy + the language Ember as a library)
    ```python norun    display only
    ```qasm            OpenQASM 2.0 shown with an "Open in composer" button
    ```text / bash …   display only
Blocks
    :::quiz single|multi       - [ ] wrong / - [x] right / > explanation
    :::answer [summary]        collapsible full solution
    :::note|warn|deep|tip [title]
    :::exercise Title          prompt, ```python starter, ```python solution, ```python tests, then the walkthrough
    :::composer key=value …    interactive circuit composer; the body is OpenQASM (header optional)
                               keys: n, panels, panel, readonly, gates, noise, presets, maxq
    :::challenge Title         auto-graded circuit puzzle: "target: state:|00>+|11>" | "target: qasm:…", "gates: h,cx",
                               "max: 3", "n: 2", "locked: <qasm>"; then the goal text, ```qasm solution, walkthrough
    :::bloch key=value …       the Bloch-sphere lab (theta, phi, gates)
    :::widget name [args]      a topic widget from assets/widgets.js
    :::figure [caption]        raw SVG/HTML figure
"""
from __future__ import annotations

import hashlib
import html
import json
_ISCH = lambda e: re.search(r"-ch\d+$", e) is not None
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import booklayer  # noqa: E402
from problems import load as load_problems  # noqa: E402

import markdown
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
ASSETS = ROOT / "assets"
OUT = ROOT / "docs"
LAYER = booklayer.Layer(CONTENT)          # twenty books, start cards, glossary
TOOLS = ROOT / "tools"
NODE = shutil.which("node") or "/opt/node22/bin/node"


def _asset_version() -> str:
    h = hashlib.sha1()
    for f in sorted(list(ASSETS.glob("*")) + [p for p in (ROOT / "ember").rglob("*") if p.is_file() and p.suffix != ".pyc"] + list(CONTENT.glob("*.md"))):
        if f.is_file():
            h.update(f.read_bytes())
    return h.hexdigest()[:10]


ASSET_VER = _asset_version()
SITE_TITLE = "Build Your Own Programming Language"
SITE_TAGLINE = ("Design a programming language and build everything around it: lexer, parser, types, virtual machine, garbage collector, optimiser, native "
                "compiler, WebAssembly, tools and benchmarks. With a complete language, Ember, that runs in your browser")
MD_EXT = ["tables", "sane_lists", "attr_list", "md_in_html"]
esc = html.escape
ALL_EXERCISES: list = []
ALL_CHALLENGES: list = []


def parse_frontmatter(text: str) -> tuple[dict, str]:
    meta: dict = {}
    if text.startswith("---"):
        _, fm, body = text.split("---", 2)
        for line in fm.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                    v = v[1:-1]
                meta[k.strip()] = v
        return meta, body
    return meta, text


def slugify(s: str) -> str:
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"[^\w\s.-]", "", s).strip().lower()
    return re.sub(r"[\s.]+", "-", s)


def kv_args(s: str) -> dict:
    return {k: v for k, v in re.findall(r"(\w+)=(\S+)", s)}


# --------------------------------------------------------------------------- math (KaTeX at build time)
class Math:
    CACHE_FILE = TOOLS / ".katex-cache.json"

    def __init__(self):
        try:
            self.cache = json.loads(self.CACHE_FILE.read_text())
        except Exception:
            self.cache = {}
        self.items: list[tuple[str, bool]] = []

    def key(self, i: int) -> str:
        return f"MATHX{i:06d}X"

    def extract(self, text: str) -> str:
        """Replace $$…$$ and $…$ outside code fences with placeholders."""
        parts = re.split(r"(^```.*?^```[ \t]*$)", text, flags=re.M | re.S)
        out = []
        for k, part in enumerate(parts):
            if k % 2:
                out.append(part)
                continue
            # inline code spans keep their dollars
            segs = re.split(r"(`[^`\n]+`)", part)
            for j, seg in enumerate(segs):
                if j % 2:
                    out.append(seg)
                    continue
                seg = re.sub(r"\$\$(.+?)\$\$", lambda m: self._add(m.group(1), True), seg, flags=re.S)
                seg = re.sub(r"(?<![\\$\w])\$(?!\s)([^$\n]+?)(?<![\s\\])\$(?![\w$])", lambda m: self._add(m.group(1), False), seg)
                out.append(seg.replace("\\$", "$"))
        return "".join(out)

    def _add(self, tex: str, display: bool) -> str:
        self.items.append((tex.strip(), display))
        k = self.key(len(self.items) - 1)
        return f"\n\n{k}\n\n" if display else k

    def render_all(self) -> dict:
        todo = [(t, d) for t, d in set(self.items) if f"{int(d)}{t}" not in self.cache]
        if todo:
            res = subprocess.run([NODE, str(TOOLS / "katex_render.js")], input=json.dumps([{"t": t, "d": d} for t, d in todo]),
                                 capture_output=True, text=True, check=True)
            for (t, d), h in zip(todo, json.loads(res.stdout)):
                if isinstance(h, dict):
                    raise SyntaxError(f"KaTeX error in ${t}$: {h['err']}")
                self.cache[f"{int(d)}{t}"] = h
            self.CACHE_FILE.write_text(json.dumps(self.cache))
        return {self.key(i): self.cache[f"{int(d)}{t}"] for i, (t, d) in enumerate(self.items)}


MATH = Math()


def fill_math(s: str, table: dict) -> str:
    s = re.sub(r"<p>(MATHX\d{6}X)</p>", lambda m: f'<div class="math-display">{table[m.group(1)]}</div>', s)
    return re.sub(r"MATHX\d{6}X", lambda m: table[m.group(0)], s)


def md_inline(s: str) -> str:
    out = markdown.markdown(s, extensions=MD_EXT)
    if out.startswith("<p>") and out.endswith("</p>") and out.count("<p>") == 1:
        out = out[3:-4]
    return out


# --------------------------------------------------------------------------- renderer
class Renderer:
    def __init__(self, module_id: str):
        self.module_id = module_id
        self.placeholders: dict[str, str] = {}
        self.quiz_count = 0
        self.code_count = 0
        self.quizzes: list[dict] = []
        self.exercises: list[str] = []
        self.n_widgets = 0
        self.current_concept = ""

    def ph(self, html_str: str) -> str:
        key = f"PHX{len(self.placeholders):05d}X"
        self.placeholders[key] = html_str
        return f"\n\n{key}\n\n"

    def render(self, body: str) -> str:
        text = self.process(MATH.extract(body).splitlines())
        out = markdown.markdown(text, extensions=MD_EXT)
        for _ in range(8):
            changed = False
            for k, v in self.placeholders.items():
                if k in out:
                    out = out.replace(f"<p>{k}</p>", v).replace(k, v)
                    changed = True
            if not changed:
                break
        return out

    def process(self, lines: list[str]) -> str:
        out: list[str] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            m = re.match(r"^##\s+(.*)$", line)
            if m:
                self.current_concept = m.group(1).strip()
            fm = re.match(r"^```(\w+)?\s*(\w+)?\s*$", line)
            if fm:
                lang, mode = fm.group(1) or "text", fm.group(2) or ""
                j = i + 1
                code_lines = []
                while j < len(lines) and not lines[j].startswith("```"):
                    code_lines.append(lines[j])
                    j += 1
                i = j + 1
                out.append(self.ph(self.code_block("\n".join(code_lines), lang, mode)))
                continue
            bm = re.match(r"^:::(\w+)\s*(.*)$", line)
            if bm:
                kind, arg = bm.group(1), bm.group(2).strip()
                depth, j, inner, in_code = 1, i + 1, [], False
                while j < len(lines):
                    l2 = lines[j]
                    if l2.startswith("```"):
                        in_code = not in_code
                    elif not in_code:
                        if re.match(r"^:::\w+", l2):
                            depth += 1
                        elif l2.strip() == ":::":
                            depth -= 1
                            if depth == 0:
                                break
                    inner.append(l2)
                    j += 1
                if depth != 0:
                    raise SyntaxError(f"{self.module_id}: unclosed :::{kind} at line {i + 1}")
                out.append(self.ph(self.block(kind, arg, inner)))
                i = j + 1
                continue
            out.append(line)
            i += 1
        return "\n".join(out)

    def sub_render(self, lines: list[str]) -> str:
        return markdown.markdown(self.process(lines), extensions=MD_EXT)

    def code_block(self, code: str, lang: str, mode: str) -> str:
        self.code_count += 1
        lex = {"python": "python", "text": "text", "bash": "bash", "qasm": "text", "json": "json", "c": "c", "cpp": "cpp", "julia": "julia", "ember": "rust", "bloch": "rust", "asm": "nasm"}.get(lang, lang)
        try:
            lexer = get_lexer_by_name(lex)
        except Exception:
            lexer = TextLexer()
        hl = highlight(code, lexer, HtmlFormatter(nowrap=True)).replace('<span class="err">', "<span>")
        body = "".join(f'<span class="ln">{l}\n</span>' for l in hl.rstrip("\n").split("\n"))
        runnable = lang == "python" and mode in ("", "error")
        label = {"python": "Python", "text": "Text", "bash": "Shell", "qasm": "OpenQASM 2.0", "json": "JSON", "c": "C", "cpp": "C++", "ember": "Ember", "bloch": "Bloch", "asm": "Assembly", "nasm": "Assembly", "javascript": "JavaScript"}.get(lang, lang)
        if lang == "python" and mode == "norun":
            label += " · display only" if "qiskit" not in code and "cirq" not in code and "pennylane" not in code else " · run it on your own computer"
        if mode == "error":
            label += " · raises an error on purpose"
        return (f'<div class="code{" runnable" if runnable else ""}" data-lang="{lang}" data-mode="{mode}">'
                f'<div class="code-head"><span class="code-label">{label}</span><span class="code-actions"></span></div>'
                f'<pre><code>{body}</code></pre><textarea class="raw" hidden>{esc(code)}</textarea></div>')

    def block(self, kind: str, arg: str, inner: list[str]) -> str:
        if kind == "quiz":
            return self.quiz(arg or "single", inner)
        if kind == "exercise":
            return self.exercise(arg, inner)
        if kind == "challenge":
            return self.challenge(arg, inner)
        if kind == "answer":
            summary = esc(arg) if arg else "Show the full answer (line by line)"
            return (f'<details class="answer"><summary>{summary}</summary>'
                    f'<div class="answer-body">{self.sub_render(inner)}</div></details>')
        if kind in ("note", "warn", "deep", "tip"):
            titles = {"note": "Note", "warn": "Watch out", "deep": "Going deeper", "tip": "Pro tip"}
            return (f'<aside class="callout {kind}"><div class="callout-title">{md_inline(arg) if arg else titles[kind]}</div>'
                    f'{self.sub_render(inner)}</aside>')
        if kind == "figure":
            return f'<figure class="diagram custom"><div class="svgbox">{chr(10).join(inner)}</div>' + (
                f"<figcaption>{md_inline(arg)}</figcaption>" if arg else "") + "</figure>"
        if kind == "composer":
            self.n_widgets += 1
            a = kv_args(arg)
            qasm = "\n".join(inner).strip()
            if "qreg" not in qasm and "qubit" not in qasm:
                qasm = f"qreg q[{a.get('n', 2)}];\n" + ("" if "measure" not in qasm or "creg" in qasm else f"creg c[{a.get('n', 2)}];\n") + qasm
            attrs = "".join(f' data-{k}="{esc(v)}"' for k, v in a.items())
            title = a.get("title", "").replace("_", " ")
            return (f'<div class="composer"{attrs}>' + (f'<div class="cm-title">{esc(title)}</div>' if title else "") +
                    f'<textarea class="qasm" hidden>{esc(qasm)}</textarea><div class="muted">Loading the circuit composer…</div></div>')
        if kind == "bloch":
            self.n_widgets += 1
            a = kv_args(arg)
            attrs = "".join(f' data-{k}="{esc(v)}"' for k, v in a.items())
            return f'<div class="bloch-lab"{attrs}><div class="muted">Loading the Bloch sphere…</div></div>'
        if kind == "widget":
            self.n_widgets += 1
            parts = arg.split(None, 1)
            return (f'<div class="widget" data-widget="{esc(parts[0])}" data-args="{esc(parts[1] if len(parts) > 1 else "")}">'
                    f'<div class="widget-loading muted">Loading interactive widget…</div></div>')
        raise SyntaxError(f"{self.module_id}: unknown block :::{kind}")

    def _fenced(self, lines, pattern):
        parts, rest, i = {}, [], 0
        order = []
        while i < len(lines):
            m = re.match(pattern, lines[i])
            if m:
                j = i + 1
                body = []
                while not lines[j].startswith("```"):
                    body.append(lines[j])
                    j += 1
                parts[m.group(m.lastindex)] = body
                order.append(m.group(m.lastindex))
                i = j + 1
                continue
            rest.append((order[-1] if order else None, lines[i]))
            i += 1
        return parts, rest

    def exercise(self, title: str, lines: list[str]) -> str:
        eid = f"{self.module_id}-ex{len(self.exercises) + 1}"
        self.exercises.append(eid)
        parts, rest = self._fenced(lines, r"^```python\s+(starter|solution|tests)\s*$")
        for need in ("starter", "solution", "tests"):
            if need not in parts:
                raise SyntaxError(f"{eid}: exercise missing ```python {need} block")
        prompt = [l for k, l in rest if k is None]
        walk = [l for k, l in rest if k is not None]
        ALL_EXERCISES.append({"id": eid, "title": title, "solution": "\n".join(parts["solution"]),
                              "starter": "\n".join(parts["starter"]), "tests": "\n".join(parts["tests"])})
        checks = [re.sub(r"^\s*check\w*\(", "", l).strip() for l in parts["tests"] if re.match(r"^\s*check\w*\(", l)]
        labels = []
        for l in parts["tests"]:
            m = re.search(r"check\w*\(.*,\s*[\"'](.+?)[\"']\s*(,\s*[^)]*)?\)\s*$", l)
            if m:
                labels.append(m.group(1))
        check_label = "The check your code must pass" if len(labels) == 1 else f"The {len(labels)} checks your code must pass"
        sol = self.code_block("\n".join(parts["solution"]), "python", "norun")
        walk_html = self.sub_render(walk) if any(l.strip() for l in walk) else ""
        return (f'<div class="exercise" data-eid="{eid}">'
                f'<div class="ex-head"><span class="ex-tag">Exercise · auto-graded</span>'
                f'<span class="ex-title">{md_inline(title)}</span><span class="ex-status">not solved yet</span></div>'
                f'<div class="ex-prompt">{self.sub_render(prompt)}</div>'
                f'<textarea class="ex-starter" hidden>{esc(chr(10).join(parts["starter"]))}</textarea>'
                f'<textarea class="ex-tests" hidden>{esc(chr(10).join(parts["tests"]))}</textarea>'
                f'<div class="ex-editor-wrap"></div>'
                f'<div class="ex-actions"><button class="btn ex-run">▶ Run tests</button>'
                f'<button class="btn ghost ex-reset">↺ Reset</button>'
                f'<span class="hint">Ctrl+Enter runs the tests · Python runs in your browser, with <code>import ember</code> if you like · your code is saved in this browser</span></div>'
                f'<div class="ex-results" hidden></div>'
                f'<details class="answer"><summary>{check_label}</summary>'
                f'<div class="answer-body"><ul>{"".join(f"<li>{esc(x)}</li>" for x in labels)}</ul>'
                f'{self.code_block(chr(10).join(parts["tests"]), "python", "norun")}</div></details>'
                f'<details class="answer"><summary>Solution with line-by-line explanation (try first!)</summary>'
                f'<div class="answer-body">{sol}{walk_html}</div></details></div>')

    def challenge(self, title: str, lines: list[str]) -> str:
        cid = f"{self.module_id}-ch{sum(1 for e in self.exercises if _ISCH(e)) + 1}"
        self.exercises.append(cid)
        meta, body, i = {}, [], 0
        while i < len(lines) and (m := re.match(r"^(target|gates|max|n|locked|start|panels|coupling):\s*(.*)$", lines[i])):
            meta[m.group(1)] = m.group(2).strip()
            i += 1
        parts, rest = self._fenced(lines[i:], r"^```qasm\s+(solution)\s*$")
        if "solution" not in parts or "target" not in meta:
            raise SyntaxError(f"{cid}: a challenge needs 'target:' and a ```qasm solution block")
        n = int(meta.get("n", 2))
        goal = [l for k, l in rest if k is None]
        walk = [l for k, l in rest if k is not None]
        sol_q = "\n".join(parts["solution"])
        ALL_CHALLENGES.append({"id": cid, "n": n, "target": meta["target"], "gates": meta.get("gates", ""),
                               "max": int(meta.get("max", 0)), "locked": meta.get("locked", ""), "solution": sol_q,
                               "coupling": meta.get("coupling", "")})
        start = meta.get("start", "")
        attrs = (f' data-challenge="{cid}" data-target="{esc(meta["target"])}" data-n="{n}"'
                 + (f' data-gates="{esc(meta["gates"])}"' if meta.get("gates") else "")
                 + (f' data-maxgates="{meta["max"]}"' if meta.get("max") else "")
                 + (f' data-coupling="{esc(meta["coupling"])}"' if meta.get("coupling") else "")
                 + f' data-panels="{esc(meta.get("panels", "state,probs,bloch,matrix,code"))}"'
                 )
        goal_html = f'<div class="cm-goal-src" hidden>{self.sub_render(goal)}</div>'
        locked = f'<textarea class="locked" hidden>{esc(f"qreg q[{n}];" + meta["locked"])}</textarea>' if meta.get("locked") else ""
        return (f'<div class="challenge-wrap"><h4 class="ch-title">⚛ Challenge: {md_inline(title)}</h4>'
                f'<div class="composer"{attrs}>{goal_html}<textarea class="qasm" hidden>{esc(f"qreg q[{n}];" + start)}</textarea>{locked}'
                f'<div class="muted">Loading the circuit composer…</div></div>'
                f'<details class="answer"><summary>A solution with explanation (try first!)</summary><div class="answer-body">'
                f'{self.code_block(sol_q, "qasm", "")}{self.sub_render(walk)}</div></details></div>')

    def quiz(self, qtype: str, lines: list[str]) -> str:
        if qtype not in ("single", "multi"):
            raise SyntaxError(f"{self.module_id}: quiz type must be single|multi")
        self.quiz_count += 1
        qid = f"{self.module_id}-q{self.quiz_count}"
        q_lines, opts, expl, in_code = [], [], [], False
        for l in lines:
            if l.startswith("```"):
                in_code = not in_code
            m = re.match(r"^- \[([ xX])\]\s+(.*)$", l) if not in_code else None
            if m:
                opts.append((m.group(1).lower() == "x", m.group(2)))
            elif not in_code and l.startswith(">"):
                expl.append(l[1:].lstrip())
            elif opts and not in_code and l.strip() == "":
                continue
            elif not opts:
                q_lines.append(l)
            else:
                expl.append(l)
        n_correct = sum(c for c, _ in opts)
        if len(opts) < 2:
            raise SyntaxError(f"{qid}: needs >=2 options")
        if qtype == "single" and n_correct != 1:
            raise SyntaxError(f"{qid}: single quiz must have exactly one [x] (has {n_correct})")
        if qtype == "multi" and n_correct < 1:
            raise SyntaxError(f"{qid}: multi quiz needs >=1 [x]")
        if not expl:
            raise SyntaxError(f"{qid}: every quiz needs an explanation (> lines)")
        q_html = self.sub_render(q_lines)
        e_html = self.sub_render(expl)
        inp = "radio" if qtype == "single" else "checkbox"
        badge = "Single answer" if qtype == "single" else "Multiple answers — select all that apply"
        opt_html = "".join(f'<label class="opt" data-correct="{int(c)}"><input type="{inp}" name="{qid}">'
                           f'<span class="opt-text">{md_inline(t)}</span></label>' for c, t in opts)
        self.quizzes.append({"id": qid, "type": qtype, "concept": self.current_concept, "q": q_html,
                             "options": [md_inline(t) for _, t in opts],
                             "correct": [k for k, (c, _) in enumerate(opts) if c], "explain": e_html})
        return (f'<div class="quiz" data-qid="{qid}" data-type="{qtype}">'
                f'<div class="quiz-head"><span class="quiz-tag">Quiz</span><span class="quiz-badge {qtype}">{badge}</span></div>'
                f'<div class="quiz-q">{q_html}</div><div class="opts">{opt_html}</div>'
                f'<div class="quiz-actions"><button class="btn check">Check answer</button>'
                f'<button class="btn ghost retry" hidden>Try again</button><span class="verdict" aria-live="polite"></span></div>'
                f'<div class="explain" hidden>{e_html}</div></div>')


# --------------------------------------------------------------------------- page shell
LOGO = "T"


def page(title: str, body: str, nav: str, depth: str = "", extra_head: str = "", page_id: str = "") -> str:
    v = ASSET_VER
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · {SITE_TITLE}</title>
<meta name="description" content="{SITE_TAGLINE}">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><rect width='100' height='100' rx='22' fill='%23b4431b'/><text x='50' y='68' text-anchor='middle' fill='white' font-family='serif' font-weight='bold' font-size='54'>E</text></svg>">
<script>try{{var t=localStorage.getItem('language-theme');if(t)document.documentElement.dataset.theme=t;else if(matchMedia('(prefers-color-scheme: dark)').matches)document.documentElement.dataset.theme='dark';}}catch(e){{}}</script>
<link rel="stylesheet" href="{depth}assets/katex/katex.min.css?v={v}">
<link rel="stylesheet" href="{depth}assets/style.css?v={v}">
<link rel="stylesheet" href="{depth}assets/pygments.css?v={v}">
<link rel="stylesheet" href="{depth}assets/booklayer.css?v={v}">
{extra_head}
</head>
<body data-page="{page_id}" data-root="{depth}">
<div class="progress-bar" id="readbar"></div>
<header class="topbar">
  <button class="icon-btn" id="menu-btn" aria-label="Open navigation">☰</button>
  <a class="brand" href="{depth}index.html"><span class="logo">🔥</span> <span>{SITE_TITLE}</span></a>
  <div class="search-wrap">
    <input id="search" type="search" placeholder="Search the course…  ( / )" autocomplete="off" aria-label="Search">
    <div id="search-results" class="search-results" hidden></div>
  </div>
  <nav class="top-links">
    <a href="{depth}book-map.html">Books</a>
    <a href="{depth}glossary.html">Glossary</a>
    <a href="{depth}problems.html">Problems</a>
    <a href="{depth}studio.html">Studio</a>
    <a href="{depth}bloch.html">Bloch</a>
    <a href="{depth}designer.html">Designer</a>
    <a href="{depth}benchmarks.html">Benchmarks</a>
    <a href="{depth}arena.html">Arena</a>
    <a href="{depth}progress.html">Progress</a>
  </nav>
  <button class="icon-btn" id="theme-btn" aria-label="Toggle dark mode">◐</button>
</header>
<div class="layout">
  <aside class="sidebar" id="sidebar">{nav}</aside>
  <main class="content" id="main">{body}{"" if page_id == "home" else LAYER.footer(depth)}</main>
</div>
<div id="toast" class="toast" hidden></div>
<script src="{depth}assets/search-index.js?v={v}" defer></script>
<script src="{depth}assets/ember-host.js?v={v}" defer></script>
<script src="{depth}assets/problems.js?v={v}" defer></script>
<script src="{depth}assets/bloch-draw.js?v={v}" defer></script>
<script src="{depth}assets/ember-studio.js?v={v}" defer></script>
<script src="{depth}assets/app.js?v={v}" defer></script>
<script src="{depth}assets/glossary.js?v={v}" defer></script>
<script src="{depth}assets/booklayer.js?v={v}" defer></script>
</body>
</html>"""


def lesson_tabs(mid: str, n: int, on_problems: bool) -> str:
    if not n:
        return ""
    a, b = (f'<a href="../modules/{mid}.html">Lesson</a>', f'<span aria-current="page">Problems ({n})</span>') if on_problems else (
        '<span aria-current="page">Lesson</span>', f'<a href="../problems/{mid}.html">Problems ({n})</a>')
    return f'<nav class="lesson-tabs" aria-label="Lesson or problems">{a}{b}</nav>'


# --------------------------------------------------------------------------- problems with hidden solutions
STARS = {1: "★", 2: "★★", 3: "★★★"}
LEVEL = {1: "warm-up", 2: "standard", 3: "hard"}


def problem_cards(probs: list[dict]) -> str:
    """One card per problem: statement, answer check, and the tabs Problem / Hint / Solution."""
    md = Renderer("problems").render
    out = []
    for p in probs:
        for k, c in p["books"]:
            if k not in LAYER.books or c and c not in [n for n, *_ in LAYER.books[k]["ch"]]: raise SyntaxError(f"problem {p['no']}: unknown book or chapter {k} {c}")
        chips = "".join(f'<a class="chip" href="../problems.html#{f"{k}-{c}" if c else f"pb-{k}"}">{esc(LAYER.books[k]["short"])}{" " + c if c else ""}</a>' for k, c in p["books"])
        check = ""
        if p["num"]:
            v, lab, tol = p["num"]
            check = (f'<form class="pr-check" data-v="{v!r}" data-tol="{tol}"><label>Check your number: <b>{esc(lab)}</b> '
                     f'<input type="text" inputmode="text" autocomplete="off" placeholder="for example 42" aria-label="Your answer"></label>'
                     f'<button class="btn ghost">Check</button><span class="pr-res" aria-live="polite"></span></form>')
        steps = []
        for i, (eq, why, code) in enumerate(p["steps"], 1):
            eqh = f'<div class="st-eq">{md(eq)}</div>' if eq else ""
            whh = f'<div class="st-why">{md(why)}</div>' if why else ""
            co = f'<div class="st-code">{md(chr(10).join(code))}</div>' if code else ""
            steps.append(f'<li class="st" data-i="{i}"><span class="st-n">{i}</span><div>{eqh}{whh}{co}</div></li>')
        hint = f'<button type="button" role="tab" data-t="hint" aria-selected="false">Hint</button>' if p["hint"] else ""
        out.append(f"""<section class="prob" id="{p['id']}" data-level="{p['level']}">
<div class="pr-head"><span class="pr-no">{p['no']}</span><h2>{esc(p['title'])}</h2><span class="pill" title="{LEVEL[p['level']]}">{STARS[p['level']]}</span></div>
<div class="pr-tabs" role="tablist"><button type="button" role="tab" data-t="text" aria-selected="true">Problem</button>{hint}<button type="button" role="tab" data-t="sol" aria-selected="false">Solution</button></div>
<div class="pr-pane" data-t="text">{md(chr(10).join(p['text']))}{check}</div>
{f'<div class="pr-pane" data-t="hint" hidden>{md(p["hint"])}</div>' if p["hint"] else ""}
<div class="pr-pane" data-t="sol" hidden><p class="pr-guard">Try it yourself first. Then uncover one line at a time, and stop as soon as you can go on alone.</p>
<ol class="steps">{"".join(steps)}</ol><div class="pr-btns"><button type="button" class="btn" data-a="next">Next line</button><button type="button" class="btn ghost" data-a="all">Show all {len(steps)} lines</button></div></div>
<div class="pr-foot"><label><input type="checkbox" class="pr-done"> I solved it</label><span class="chips" title="Books and chapters on the same topic">{chips}</span></div>
</section>""")
    return "".join(out)


def sidebar(modules: list[dict], active: str, depth: str) -> str:
    items, last = [], None
    for m in modules:
        if m["part"] != last:
            items.append(f'<li class="side-part">{esc(m["part"])}</li>')
            last = m["part"]
        cls = "active" if m["id"] == active else ""
        items.append(f'<li class="{cls}"><a href="{depth}modules/{m["id"]}.html" data-mod="{m["id"]}">'
                     f'<span class="mnum">{m["num"]}</span><span class="mtitle">{esc(m["title"])}</span>'
                     f'<span class="mprog" data-mod="{m["id"]}"></span></a></li>')
    return (f'<div class="side-head">Course modules</div><ol class="modlist">{"".join(items)}</ol>'
            f'<div class="side-foot"><a href="{depth}problems.html">Problems</a> · <a href="{depth}index.html#plan">Study plan</a> · '
            f'<a href="{depth}cheatsheet.html">Cheat sheet</a> · <a href="{depth}book-map.html">Book map</a> · <a href="{depth}glossary.html">Glossary</a> <br><a href="{depth}studio.html">Ember Studio</a> · <a href="{depth}designer.html">Language Designer</a> · <a href="{depth}benchmarks.html">Benchmarks</a> · <a href="{depth}lab.html">Python lab</a></div>')


def card_html(m: dict) -> str:
    focus = f'<span class="pill focus">{esc(m["focus"])}</span>' if m["focus"] else ""
    nch = sum(1 for e in m["exercises"] if _ISCH(e))
    return (f'<a class="card" href="modules/{m["id"]}.html" data-mod="{m["id"]}">'
            f'<div class="card-top"><span class="cnum">{m["num"]:02d}</span>{focus}</div>'
            f'<h3>{esc(m["title"])}</h3><p>{esc(m["summary_short"])}</p>'
            f'<div class="card-foot"><span>{len(m["quizzes"])} quiz{"zes" if len(m["quizzes"]) != 1 else ""} · {len(m["exercises"])} exercise{"s" if len(m["exercises"]) != 1 else ""} · {m["time"]}</span>'
            f'<span class="ring" data-mod="{m["id"]}"></span></div></a>')


def text_of(h: str) -> str:
    t = re.sub(r'<span class="katex-mathml">.*?</span>(?=<span class="katex-html")', " ", h, flags=re.S)
    t = re.sub(r"<(script|style|textarea|svg)[^>]*>.*?</\1>", " ", t, flags=re.S)
    t = re.sub(r'<a class="anchor"[^>]*>#</a>', "", t)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


LAB_BODY = r"""
<h1>Python Lab</h1>
<p class="lede">A scratch pad. The language Ember is available as a library: every stage from the tokens to the machine code can be called by itself.
Your code is saved in this browser. <kbd>Ctrl</kbd>+<kbd>Enter</kbd> runs it.</p>
CODEBLOCK
"""

LAB_PY = '''import ember
from ember.lower import lower
from ember import ir, optimise

src = """
fn main() {
    let xs = [3, 1, 2]
    var s = 0
    for x in xs { s += x * x }
    print(s)
}
"""
core = lower(ember.check(src))
before = ir.build(core)
print("instructions executed without optimiser:", ir.run(core, before))
after = optimise.optimise(ir.build(core))
print("and with it:", ir.run(core, after))
print(ir.text(after["main$"], core.strings))'''

STUDIOS = {
    "studio": ("Ember Studio", """<h1>Ember Studio</h1>
<p class="lede">Write a program and watch it change its form: words, tree, core, bytecode, intermediate representation, machine code. Every stage is the output of the real compiler, which runs in this page.</p>
<div class="ember-studio"></div>
<details class="st-help" open><summary>Ember on half a page</summary>
<table><tr><th>Values</th><td><code>let</code> fixed, <code>var</code> changeable; types <code>int float bool str [T] [K: V] fn(A) -&gt; B</code>, mostly found by themselves</td></tr>
<tr><th>Functions</th><td><code>fn add(a: int, b: int) -&gt; int { a + b }</code>: the last expression is the result. Lambdas: <code>|x| x + 1</code>. <code>x.f(y)</code> means <code>f(x, y)</code></td></tr>
<tr><th>Control</th><td><code>if … else</code>, <code>while</code>, <code>for i in 0..n</code>, <code>for x in list</code>, <code>break</code>, <code>continue</code>, <code>return</code>. <code>if</code> and <code>match</code> are expressions</td></tr>
<tr><th>Data</th><td><code>struct Point { x: float, y: float }</code>, <code>enum Shape { Circle(float), Empty }</code>, <code>match s { Circle(r) =&gt; …, Empty =&gt; … }</code>; type parameters <code>[T]</code>, <code>[T: Ord]</code>, <code>[T: Num]</code></td></tr>
<tr><th>Text</th><td><code>"sum = {a + b}"</code>; <code>len, slice, byte, chr, chars, split, join, str, int, float, parse_int</code></td></tr>
<tr><th>Lists, maps</th><td><code>[1, 2]</code>, <code>[0; 10]</code>, <code>push, pop, map, filter, fold, sort, sort_by, reverse, sum, contains, range</code>; <code>["a": 1]</code>, <code>[:]</code>, <code>has, get, keys, remove</code></td></tr>
<tr><th>Library</th><td><code>print, sqrt, sin, cos, exp, log, pow, floor, abs, min, max, clock, assert, panic</code>; <code>Option[T]</code> with <code>Some(x)</code>, <code>None</code>; <code>Result[T, E]</code> with <code>Ok(x)</code>, <code>Err(e)</code></td></tr></table>
<p>On your own computer: download the repository and run <code>./ember.sh program.em</code>. It needs Python 3.10 or later; with a C compiler the programs become machine code.</p></details>"""),
    "bloch": ("Bloch: a language for physics", """<h1>Bloch</h1>
<p class="lede">A language for physics, built on Ember in this course: units that the compiler checks, complex numbers and matrices with ordinary operators, eigenvalues, and pictures. It runs here in the page, and as machine code on your computer.</p>
<div class="ember-studio" data-dialect="bloch"></div>
<details class="st-help" open><summary>Bloch on half a page</summary>
<table><tr><th>Everything of Ember</th><td>variables, functions, lambdas, lists, records, <code>match</code> … (<a href="studio.html">Ember on half a page</a>)</td></tr>
<tr><th>Units</th><td><code>2.7 eV</code>, <code>1.42 angstrom</code>, <code>300 K</code>, <code>9 T</code>, <code>5.0 m/s^2</code>: written behind a number, compound ones without spaces. Different kinds can't be added; <code>*</code>, <code>/</code> and <code>sqrt</code> calculate with the units. They cost nothing while the program runs</td></tr>
<tr><th></th><td><code>E as meV</code>: the plain number of meV. Functions such as <code>sin</code> and <code>exp</code> want plain numbers: <code>exp(-E / (kB * T))</code></td></tr>
<tr><th>Types with units</th><td><code>Length Energy Time Charge Temperature Mass Speed Force Field Voltage Current Resistance Conductance Frequency Area Volume Wavenumber …</code></td></tr>
<tr><th>Known units</th><td><small>UNITS</small></td></tr>
<tr><th>Constants</th><td><code>pi hbar kB m_e mu_B G0</code></td></tr>
<tr><th>Complex numbers</th><td><code>2.0 + 3.0i</code>, <code>Complex(a, b)</code>, <code>z.re</code>, <code>z.im</code>, <code>conj mag abs2 arg cis cexp csqrt</code>; <code>cis(x)</code> is e<sup>ix</sup></td></tr>
<tr><th>Vectors</th><td>lists of numbers: <code>a + b</code>, <code>2.0 * a</code>, <code>dot norm cross linspace</code></td></tr>
<tr><th>Matrices</th><td><code>zeros(n, m) identity(n) matrix([[…]]) real_matrix([[…]]) diagonal([…])</code>, <code>A[i, j]</code>, <code>A * B</code>, <code>dagger transpose trace det inverse solve kron commutator expm sigma_x() sigma_y() sigma_z()</code></td></tr>
<tr><th>Eigenvalues</th><td><code>let e = eigh(H)</code> for Hermitian matrices: <code>e.values</code> in ascending order, <code>e.vectors</code> with one vector in each column; <code>column(e.vectors, 0)</code>, <code>inner(a, b)</code></td></tr>
<tr><th>Large systems</th><td><code>let b = hoppings(n)</code>, <code>hop(b, i, j, t)</code> (and back), <code>onsite(b, i, e)</code>, <code>let H = sparse(b)</code>; <code>lowest(H, 10)</code>, <code>closest(H, energy, 10)</code> give <code>.values</code>, <code>.vectors</code>, <code>.error</code>; <code>weights(s, i)</code> is the probability on each site; <code>density(H, 500)</code> gives <code>.x</code>, <code>.y</code></td></tr>
<tr><th>Wannier90</th><td><code>let w = wannier("name_hr.dat")</code>; <code>at_k(w, [0.5, 0.0, 0.0])</code> is H(k); <code>bands(w, [G, K, M], 50)</code>; <code>crystal(w, [20, 40, 1], [false, true, false])</code> cuts out a piece as a sparse matrix, open or closed in each direction</td></tr>
<tr><th>Hall effects</th><td><code>let m = material("name_tb.dat")</code> (Wannier90 with <code>write_tb = true</code>); <code>spin(m, 2, "interleaved")</code> is S<sub>z</sub>, <code>moment(m, ["s", "p", "d"], 2, "interleaved")</code> is L<sub>z</sub> inside the atoms; <code>hall(m, [Sz, Lz], 0, 1, [60, 60, 60], energies, 0.05)</code>, <code>anomalous_hall(m, 2, mesh, energies, 0.05)</code>, <code>berry_curvature(m, 2, k, E)</code>; <code>spin_orbit(…)</code> tests the order of the orbitals. <a href="modules/31-hall-effects.html">Module 31</a> explains it and compares it with Wannier90</td></tr>
<tr><th>Moments beyond atoms</th><td><code>f3(p.e, [p.v[0], p.v[1]], 0.02)</code> is L<sub>z</sub> of the Bloch states at a point <code>p = at_point(m, k, [0, 1, 2])</code>, <code>hall_f3(m, 1, 2, 0, mesh, energies, 0.025, 0.025)</code> its Hall conductivity σ<sub>zx</sub>. With <code>let o = modern("name_orb.dat")</code>, made by <a href="https://github.com/Gokaran-Shukla/language-course/blob/main/bench/hall/orbital_data.py">orbital_data.py</a>: <code>magnetization(o, 2, mesh, "xyz", E, kT, eta)</code> and <code>modern_hall(o, 1, 2, 0, mesh, "xyz", Refine(3, 0.5), E, kT, eta)</code>. "xyz" are the mirrors of the crystal, "" for none. <a href="modules/31-hall-effects.html">Module 31</a></td></tr>
<tr><th>Pictures</th><td><code>plot("title", x, [y1, y2])</code>, <code>heatmap("title", rows)</code></td></tr></table>
<p>On your own computer: save the program as <code>name.bloch</code> and run <code>./ember.sh run name.bloch</code>. Pictures become SVG files beside it.</p></details>
PHYSICS
<h2>What it is, and what it isn't</h2>
<p>Bloch shows how far a small language for one field can get: its compiler adds fewer than 200 lines of Python to Ember's, and its library is 200 lines of Bloch, with 450 more for very large systems, Wannier90 and Hall conductivities. Inside, all quantities are plain numbers in the units nm, eV, fs, e and K. It has only one kind of floating-point number.</p>
<p><b>Very large systems.</b> <code>lowest</code> and <code>density</code> need only products of a sparse matrix with a vector, so 100 000 sites and more are possible. <code>closest</code> needs LAPACK and memory for a band matrix (up to 4 GB); without it a polynomial filter does the work, which is fine for some thousand sites and slow beyond. SciPy is faster there, because its sparse factorisation is cleverer than our band matrix.</p>
<p><b>Large matrices.</b> On your own computer Bloch looks for LAPACK (OpenBLAS, MKL, Accelerate, or the one that comes with SciPy and NumPy) and uses it for matrices from about 20 rows on. Without it, and here in the browser, its own solver does the work. <code>EMBER_LAPACK=none</code> switches LAPACK off, and a path chooses a library. Eigenvectors are fixed only up to a phase, so the two may show different vectors for the same state; energies and probabilities agree. <a href="modules/30-physics-language.html">Module 30</a> builds the language step by step.</p>"""),
    "designer": ("Language Designer", """<h1>Language Designer</h1>
<p class="lede">Make a language of your own: choose its name and every one of its words, in any script. Try it here, then download it as a complete compiler in one file.</p>
<div class="language-designer"></div>
<details class="st-help"><summary>And if I want more than other words?</summary>
<p>Then change the parts. The downloaded file unpacks itself into a folder with the lexer, the parser, the checker and all backends: short files of Python, and three of C. Good first changes: a new operator (<a href="modules/04-parser.html">Module 4</a>), an <code>unless</code> or a <code>repeat</code> (Module 4), another rule for types (<a href="modules/09-type-checker.html">Module 9</a>), a new library function (<a href="modules/11-modules-errors-library.html">Module 11</a>). <a href="modules/25-your-language.html">Module 25</a> leads you through the whole project.</p></details>"""),
}


def physics() -> str:
    """Bloch against C, Julia and Python: bench/physics/results.json is written by bench/physics/run.py."""
    d = json.loads((ROOT / "bench" / "physics" / "results.json").read_text()); o = []
    what = {"haldane": "Chern number of the Haldane model, 1000 × 1000 k-points: complex numbers in loops", "kpm": "Density of states of a disordered lattice with 40 000 sites, 512 Chebyshev moments: large lists of numbers",
            "bands": "Bands of a graphene ribbon: 100 Hermitian matrices of 64 × 64, all eigenvalues and eigenvectors", "green": "Surface Green's function by decimation: 780 inversions and 4300 products of complex 24 × 24 matrices", "large": "One large matrix: 600 lattice sites in a magnetic field with disorder, all eigenvalues and eigenvectors", "ground": "102 400 sites, sparse: the ten lowest states", "fermi": "40 000 sites, sparse: the ten states nearest to an energy inside the bands"}
    for n, t in d.items():
        ts = sorted(t.items(), key=lambda x: x[1]); m = ts[-1][1]
        o.append(f'<h3>{esc(what[n])}</h3><table class="bench">' + "".join(f'<tr{" class=\"own\"" if l.startswith("Bloch") else ""}><th>{esc(l)}</th><td><div class="bbar"><i style="width:{max(0.4, 100 * v / m):.1f}%"></i></div></td><td>{v:.2f} s</td></tr>' for l, v in ts) + "</table>")
    return f"""<h2>Against C, Julia and Python</h2>
<p>Seven tight-binding problems, each with the same result in all languages, best of three runs, one core. The time is that of the whole program with its start. Julia translates while it runs, and Python has to load NumPy; <b>warm</b> is a second run in the same process, without either. In the first two problems all languages do the same calculation in loops (NumPy with whole arrays). In the last three, Julia and NumPy use the professional library LAPACK. Bloch appears twice there: with its own solver from this course, and with the same LAPACK. The two very large ones are compared with SciPy's sparse solvers.</p>
{"".join(o)}<p class="small muted">Sources: <a href="https://github.com/Gokaran-Shukla/language-course/tree/main/bench/physics">bench/physics</a>. Run them yourself: <code>python3 bench/physics/run.py</code></p>"""


def scan_panels() -> str:
    """bench/hall/pt_scan.json: platinum's curves over the Fermi energy, published (line) and from Bloch (dots)"""
    d = json.loads((ROOT / "bench" / "hall" / "pt_scan.json").read_text()); o = []
    for p in d["panels"]:
        ys = [y for _, y in p["published"]] + p["ours"] + [0]; lo, hi = min(ys), max(ys); m = 0.06 * (hi - lo); lo -= m; hi += m
        X = lambda e: 44 + (e + 7) / 10 * 246; Y = lambda v: 10 + (hi - v) / (hi - lo) * 140; step = next(s for s in (500, 1000, 2000, 5000, 10000, 20000) if (hi - lo) / s < 5.5)
        grid = "".join(f'<line x1="44" x2="290" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="g"/><text x="40" y="{Y(v) + 3.5:.1f}" text-anchor="end">{v / 1000:g}</text>' for v in range(int(-(-lo // step) * step), int(hi) + 1, step))
        grid += "".join(f'<text x="{X(e):.1f}" y="166" text-anchor="middle">{str(e).replace("-", "−")}</text>' for e in (-6, -4, -2, 0, 2)) + f'<line x1="{X(0):.1f}" x2="{X(0):.1f}" y1="10" y2="150" class="g f"/>'
        path = " ".join(f'{"M" if i == 0 or e - p["published"][i - 1][0] > 0.2 else "L"}{X(e):.1f} {Y(v):.1f}' for i, (e, v) in enumerate(p["published"]))
        dots = "".join(f'<circle cx="{X(e):.1f}" cy="{Y(v):.1f}" r="2.6"/>' for e, v in zip(d["energies"], p["ours"]))
        o.append(f'<figure><figcaption>{p["title"]} <small>(correlation {p["r"]:.2f})</small></figcaption><svg viewBox="0 0 296 170" role="img" aria-label="{p["title"]}: published curve and values from Bloch">{grid}<path d="{path}"/>{dots}</svg></figure>')
    return '<div class="scan">' + "".join(o) + "</div>"


def hall_benchmark() -> str:
    """bench/hall/published.json: numbers calculated with Bloch beside published ones"""
    d = json.loads((ROOT / "bench" / "hall" / "published.json").read_text()); o = [f"<p>{d['note']}</p>"]
    for t in d["tables"]:
        if t.get("scan"): o.append(f'<h3 id="scan">{t["title"]}</h3><p>{t["before"]}</p>{scan_panels()}<p>{t["text"]}</p>'); continue
        rows = "".join("<tr>" + "".join(f"<{'th' if i == 0 else 'td'}>{c}</{'th' if i == 0 else 'td'}>" for i, c in enumerate(r)) + "</tr>" for r in t["rows"])
        o.append(f'<h3>{t["title"]}</h3><div class="table-wrap"><table><thead><tr>{"".join(f"<th>{h}</th>" for h in t["head"])}</tr></thead><tbody>{rows}</tbody></table></div><p>{t["text"]}</p>')
    return "".join(o) + '<p class="small muted">Inputs and programs: <a href="https://github.com/Gokaran-Shukla/language-course/tree/main/bench/hall">bench/hall</a>. Discussion: <a href="modules/31-hall-effects.html">module 31</a>.</p>'


def benchmarks() -> str:
    """The page with the measured results: bench/results.json is written by bench/run.py."""
    d = json.loads((ROOT / "bench" / "results.json").read_text()); T = d["times"]; langs = list(dict.fromkeys(l for t in T.values() for l in t)); o = []
    what = {"fib": "Calls: Fibonacci of 35, recursively", "mandel": "Pure floating point: 800 × 800 Mandelbrot points", "nbody": "Records of floating-point numbers: five planets, two million steps", "matmul": "Lists of lists: a 500 × 500 matrix product", "sieve": "One large list: primes up to 20 million", "sort": "Lambdas and short lists: merge sort of 500 000 numbers", "trees": "Many small objects: 17 million tree nodes, with garbage collection", "words": "Texts and maps: counting two million words"}
    mean = {}
    for l in langs:
        r = [T[n][l] / T[n]["Rust"] for n in T if l in T[n] and "Rust" in T[n]]
        if len(r) == len(T): p = 1.0; [p := p * x for x in r]; mean[l] = p ** (1 / len(r))
    row = lambda l, v, m, u: f'<tr{" class=\"own\"" if l.startswith("Ember") else ""}><th>{esc(l)}</th><td><div class="bbar"><i style="width:{max(0.4, 100 * v / m):.1f}%"></i></div></td><td>{u}</td></tr>'
    m = max(mean.values()); o.append("<h2>All eight programs together</h2><p>The geometric mean of the times, relative to Rust (1.0). Shorter is faster.</p><table class=\"bench\">" + "".join(row(l, v, m, f"{v:.2f}×") for l, v in sorted(mean.items(), key=lambda x: x[1])) + "</table>")
    for n, t in T.items():
        ts = sorted(((l, v) for l, v in t.items()), key=lambda x: x[1]); m = ts[-1][1]
        files = " · ".join(f'<a href="https://github.com/Gokaran-Shukla/language-course/tree/main/bench/{f}">{l}</a>' for f, l in (("ember", "Ember"), ("c", "C"), ("rust", "Rust"), ("go", "Go"), ("java", "Java"), ("js", "JavaScript"), ("julia", "Julia"), ("python", "Python")))
        o.append(f'<h3 id="{n}">{esc(what[n])}</h3><table class="bench">' + "".join(row(l, v, m, f"{v:.2f} s") for l, v in ts) + "</table>" + (f'<p class="small muted">Source code: {files}</p>' if n == "fib" else ""))
    return f"""<h1>Benchmarks</h1>
<p class="lede">How fast is a language that you can build in this course? Eight programs, written the same way in eight languages, measured on the same machine.</p>
<div class="callout note"><p><b>How it was measured.</b> The whole run of each program, start-up included, compiling not; the best of three. Machine: {d["cores"]} cores in the cloud, {d["machine"]}; gcc 13, rustc, Go, OpenJDK, Node.js 22, Julia, CPython 3.13. Every program checks list indices, except the one in C. Run it yourself: <code>python3 bench/run.py</code>.</p></div>
{"".join(o)}
<h2>What do these numbers mean?</h2>
<p><b>Why is a small compiler so close to the large ones?</b> These programs are small, and their hot loops contain what our optimiser does well: inlining, moving things out of loops, dropping superfluous checks. Large compilers win where they can calculate several numbers at once (vector instructions: look at the matrix product in C), and in large programs.</p>
<p><b>Be careful with such tables.</b> Short programs favour languages that start quickly: Java and Julia spend a part of their time with starting and translating. A different style of writing can change a result by a factor of two. And no benchmark measures how long the programmer needed. <a href="modules/23-benchmarks.html">Module 23</a> shows how to measure honestly.</p>
<p><b>Physics?</b> The language <a href="bloch.html">Bloch</a> has a comparison of its own, with Julia and NumPy. How <i>right</i> its results are, the next section shows.</p>
<h2 id="hall">Is it right? Hall effects and orbital moments against published numbers</h2>
{hall_benchmark()}
<h2>Measure it here</h2>
<p>Three small programs in Ember on this device: two engines written in Python, the WebAssembly compiler, and the same written in JavaScript by hand.</p>
<div class="live-bench"></div>"""


def md_plain(t: str) -> str:
    """Heading Markdown -> the HTML that slugify() saw when the anchor was made."""
    return md_inline(t)


FILL = lambda h: fill_math(h, MATH.render_all())


def build() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "modules").mkdir(parents=True)
    shutil.copytree(ASSETS, OUT / "assets", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "ember", OUT / "assets" / "ember", ignore=shutil.ignore_patterns("__pycache__")); lang = OUT / "assets" / "ember"
    (lang / "files.json").write_text(json.dumps(sorted(str(p.relative_to(lang)) for p in lang.rglob("*") if p.is_file())))
    kd = TOOLS / "node_modules" / "katex" / "dist"
    (OUT / "assets" / "katex" / "fonts").mkdir(parents=True)
    shutil.copy(kd / "katex.min.css", OUT / "assets" / "katex" / "katex.min.css")
    for f in (kd / "fonts").glob("*.woff2"):
        shutil.copy(f, OUT / "assets" / "katex" / "fonts" / f.name)
    (OUT / "assets" / "pygments.css").write_text(
        HtmlFormatter(style="friendly").get_style_defs(":root[data-theme=light] .code pre")
        + "\n" + HtmlFormatter(style="monokai").get_style_defs(":root[data-theme=dark] .code pre"))
    (OUT / ".nojekyll").write_text("")

    modules = []
    for f in sorted(CONTENT.glob("[0-9][0-9]-*.md")):
        meta, body = parse_frontmatter(f.read_text())
        summ = meta.get("summary", "")
        modules.append({"id": f.stem, "num": int(f.stem[:2]), "title": meta.get("title", f.stem), "summary": summ,
                        "summary_short": summ.split(" Project - ")[0], "focus": meta.get("focus", ""),
                        "part": meta.get("part", ""), "time": meta.get("time", ""), "body": body})

    rendered = []
    for m in modules:
        r = Renderer(m["id"])
        rendered.append((m, r, r.render(LAYER.augment(m["id"], m["body"]))))
    plan = CONTENT / "_plan.md"
    plan_r = Renderer("plan")
    plan_html = plan_r.render(plan.read_text()) if plan.exists() else ""
    cs = CONTENT / "_cheatsheet.md"
    cs_html = Renderer("cheatsheet").render(cs.read_text()) if cs.exists() else ""
    cat_f = CONTENT / "_catalogue.md"
    cat_src = Renderer("catalogue").render(cat_f.read_text()) if cat_f.exists() else ""
    problems = load_problems(CONTENT / "problems")
    prob_html = {m["id"]: problem_cards(problems.get(m["num"], [])) for m in modules}
    table = MATH.render_all()
    cat_html = fill_math(cat_src, table)

    search_docs, quizbank, manifest = [], [], []
    total_quiz = total_w = 0
    for idx, (m, r, content_html) in enumerate(rendered):
        content_html = fill_math(content_html, table)
        toc = []

        def add_anchor(match):
            level, inner = match.group(1), match.group(2)
            sid = slugify(text_of(inner))
            if level == "2":
                toc.append((sid, inner))
            return f'<h{level} id="{sid}"><a class="anchor" href="#{sid}">#</a>{inner}</h{level}>'

        content_html = re.sub(r"<h([23])>(.*?)</h\1>", add_anchor, content_html)
        for sec in re.split(r'(?=<h2 id=")', content_html):
            hm = re.match(r'<h2 id="([^"]+)">.*?</a>(.*?)</h2>', sec, re.S)
            sid, stitle = (hm.group(1), text_of(hm.group(2))) if hm else ("", m["title"])
            search_docs.append({"m": m["id"], "mt": f'{m["num"]:02d}. {m["title"]}', "s": sid, "t": stitle, "x": text_of(sec)[:2500]})
        for q in r.quizzes:
            q["module"], q["moduleTitle"] = m["id"], m["title"]
            q["q"], q["explain"] = fill_math(q["q"], table), fill_math(q["explain"], table)
            q["options"] = [fill_math(o, table) for o in q["options"]]
        quizbank.extend(r.quizzes)
        total_quiz += r.quiz_count
        total_w += r.n_widgets
        manifest.append({"id": m["id"], "num": m["num"], "title": m["title"], "summary": m["summary"], "summary_short": m["summary_short"],
                         "focus": m["focus"], "time": m["time"], "part": m["part"],
                         "quizzes": [q["id"] for q in r.quizzes], "exercises": r.exercises,
                         "concepts": [{"id": s, "title": text_of(t)} for s, t in toc]})
        prev_m = modules[idx - 1] if idx > 0 else None
        next_m = modules[idx + 1] if idx + 1 < len(modules) else None
        pn = '<nav class="prevnext">'
        pn += (f'<a class="prev" href="{prev_m["id"]}.html">← {prev_m["num"]:02d}. {esc(prev_m["title"])}</a>' if prev_m else "<span></span>")
        pn += (f'<a class="next" href="{next_m["id"]}.html">{next_m["num"]:02d}. {esc(next_m["title"])} →</a>'
               if next_m else '<a class="next" href="../progress.html">See your progress →</a>')
        pn += "</nav>"
        toc_html = "".join(f'<li><a href="#{s}">{t}</a></li>' for s, t in toc)
        focus = f'<span class="pill focus">{esc(m["focus"])}</span>' if m["focus"] else ""
        tm = f'<span class="pill">⏱ {esc(m["time"])}</span>' if m["time"] else ""
        nch = sum(1 for e in r.exercises if _ISCH(e))
        body = f"""
<article class="module" data-module="{m['id']}">
  <div class="module-hero">
    <div class="kicker">Module {m['num']:02d} {focus}{tm}<span class="pill">{r.quiz_count} quiz{'zes' if r.quiz_count != 1 else ''}</span><span class="pill">{len(r.exercises) - nch} exercise{'s' if len(r.exercises) - nch != 1 else ''}</span>{f'<span class="pill">{nch} challenge{"s" if nch != 1 else ""}</span>' if nch else ""}{f'<span class="pill">{r.n_widgets} interactive</span>' if r.n_widgets else ''}</div>
    <h1>{esc(m['title'])}</h1>
    <p class="lede">{esc(m['summary'])}</p>
    <div class="mod-score" data-mod="{m['id']}"></div>
    {lesson_tabs(m["id"], len(problems.get(m["num"], [])), False)}
  </div>
  <details class="toc" open><summary>In this module</summary><ol>{toc_html}</ol></details>
  {content_html}
  <div class="module-done"><button class="btn" id="mark-done" data-mod="{m['id']}">Mark module as completed ✓</button></div>
  {pn}
</article>"""
        (OUT / "modules" / f"{m['id']}.html").write_text(page(m["title"], body, sidebar(modules, m["id"], "../"), "../", page_id="module"))

    (OUT / "assets" / "search-index.js").write_text(
        "window.CM_SEARCH=" + json.dumps(search_docs, ensure_ascii=False) + ";\n"
        "window.CM_MANIFEST=" + json.dumps(manifest, ensure_ascii=False) + ";\n")
    (OUT / "assets" / "quizbank.js").write_text("window.CM_QUIZBANK=" + json.dumps(quizbank, ensure_ascii=False) + ";\n")

    nav = sidebar(modules, "", "")
    cards, last_part = [], None
    for m in manifest:
        if m["part"] and m["part"] != last_part:
            cards.append(f'<h3 class="part-title">{esc(m["part"])}</h3>')
            last_part = m["part"]
        cards.append(card_html(m))
    n_ex = sum(len([e for e in m["exercises"] if not _ISCH(e)]) for m in manifest)
    n_ch = sum(len([e for e in m["exercises"] if _ISCH(e)]) for m in manifest)
    index_body = f"""
<section class="hero">
  <h1>Build Your Own Programming Language</h1>
  <p class="lede">{SITE_TAGLINE}. {len(modules)} modules, {total_quiz} quizzes, {n_ex} auto-graded exercises, {sum(map(len, problems.values()))} problems with solutions line by line.</p>
  <div class="hero-cta">
    <a class="btn big" id="continue-btn" href="modules/{modules[0]['id'] if modules else ''}.html">Start the course →</a>
    <a class="btn ghost big" href="studio.html">Open Ember Studio</a>
    <a class="btn ghost big" href="designer.html">Design your language</a>
    <a class="btn ghost big" href="problems.html">Solve problems</a>
  </div>
  <div class="hero-stats" id="hero-stats"></div>
</section>
<section class="features">
  <a href="studio.html"><b>🔥 Ember Studio</b><span>Write a program and look into every stage of its compiler, with a debugger that also steps backwards.</span></a>
  <a href="designer.html"><b>🎨 Language Designer</b><span>Choose the words of your language, in any script, and download it as a compiler in one file.</span></a>
  <a href="benchmarks.html"><b>🏁 Benchmarks</b><span>Ember against C, Rust, Go, Java, JavaScript, Julia and Python: measured, not claimed.</span></a>
  <a href="bloch.html"><b>⚛️ Bloch</b><span>A language for physics on top of Ember: units, complex matrices, eigenvalues, pictures. Measured against Julia and NumPy.</span></a>
  <a href="https://github.com/Gokaran-Shukla/language-course/tree/main/ember"><b>📦 The source</b><span>The whole language: about 4000 lines of Python and 500 of C. Free to use and to change.</span></a>
</section>
{LAYER.home()}
<h2 class="section-title">The modules</h2>
<div class="cards">{"".join(cards)}</div>
<section id="plan" class="plan">{fill_math(plan_html, table)}</section>
"""
    (OUT / "index.html").write_text(page("Home", index_body, nav, "", page_id="home"))

    lab = LAB_BODY.replace("CODEBLOCK", Renderer("lab").code_block(LAB_PY, "python", ""))
    (OUT / "lab.html").write_text(page("Python Lab", lab, nav, "", page_id="lab"))
    (OUT / "benchmarks.html").write_text(page("Benchmarks", f'<div class="studio-page">{benchmarks()}</div>', nav, "", page_id="studio"))
    sys.path.insert(0, str(ROOT)); from ember.bloch import UNITS
    for key, (title, body) in STUDIOS.items():
        if key == "bloch": body = body.replace("UNITS", " ".join(f"<code>{u}</code>" for u in UNITS)).replace("PHYSICS", physics())
        (OUT / f"{key}.html").write_text(page(title, f'<div class="studio-page">{body}</div>', nav, "", page_id="studio"))
    arena = """
<h1>Practice Arena</h1>
<p class="lede">Random questions drawn from the whole course. Choose modules and the number of questions.
Wrong answers go into your <b>review deck</b>.</p>
<div class="arena-setup" id="arena-setup"></div>
<div id="arena"></div>
"""
    (OUT / "arena.html").write_text(page("Practice Arena", arena, nav, "", extra_head=f'<script src="assets/quizbank.js?v={ASSET_VER}" defer></script>', page_id="arena"))
    prog = """
<h1>Your progress</h1>
<p class="lede">Your progress is stored only in this browser. Export it to move to another device.</p>
<div id="progress-dash"></div>
<div class="prog-actions">
  <button class="btn" id="export-prog">Export progress</button>
  <label class="btn ghost">Import progress<input type="file" id="import-prog" accept=".json" hidden></label>
  <button class="btn danger" id="reset-prog">Reset everything</button>
</div>
"""
    (OUT / "progress.html").write_text(page("Progress", prog, nav, "", page_id="progress"))
    if cs_html:
        (OUT / "cheatsheet.html").write_text(page("Cheat sheet", '<article class="module">' + fill_math(cs_html, table) + "</article>", nav, "", page_id="cheatsheet"))

    cat = CONTENT / "_catalogue.md"
    if cat.exists():
        (OUT / "catalogue.html").write_text(page("All potentials", '<article class="module">' + cat_html + "</article>", nav, "", extra_head=f'<script src="assets/catalogue.js?v={ASSET_VER}" defer></script>', page_id="catalogue"))

    (OUT / "problems").mkdir()
    for i, m in enumerate(modules):
        ps = problems.get(m["num"], [])
        nx = modules[i + 1] if i + 1 < len(modules) else None
        pv = modules[i - 1] if i else None
        body = (f'<div class="module-hero"><div class="kicker">Problems for module {m["num"]:02d}</div><h1>{esc(m["title"])}</h1>'
                f'<p class="lede">{len(ps)} problems. Solve them on paper, check your number, and open the solution only afterwards.</p>'
                f'{lesson_tabs(m["id"], len(ps), True)}</div>{fill_math(prob_html[m["id"]], table)}'
                '<nav class="prevnext">' + (f'<a class="prev" href="{pv["id"]}.html">← {pv["num"]:02d}. {esc(pv["title"])}</a>' if pv else "<span></span>")
                + (f'<a class="next" href="{nx["id"]}.html">{nx["num"]:02d}. {esc(nx["title"])} →</a>' if nx else '<a class="next" href="../problems.html">All problems →</a>') + "</nav>")
        (OUT / "problems" / f"{m['id']}.html").write_text(page(f"Problems: {m['title']}", body, sidebar(modules, m["id"], "../"), "../", page_id="problems"))
    allp = [(m, p) for m in modules for p in problems.get(m["num"], [])]
    link = lambda m, p: (f'<a class="pr-link" data-p="{p["id"]}" data-level="{p["level"]}" href="problems/{m["id"]}.html#{p["id"]}"><b>{p["no"]}</b> {esc(p["title"])} '
                         f'<span class="muted">{STARS[p["level"]]}</span></a>')
    by_topic = "".join(f'<h3>{m["num"]:02d}. {esc(m["title"])}</h3><div class="pr-list">{"".join(link(mm, p) for mm, p in allp if mm is m)}</div>' for m in modules if problems.get(m["num"]))
    by_book = []
    for key, bk in LAYER.books.items():
        rows = []; hits = lambda n: [(m, p) for m, p in allp if (key, n) in p["books"]]
        for n, title in [("", "")] + [(n, t) for n, t, _ in bk["ch"]]:
            if hits(n): rows.append((f'<h4 id="{key}-{n}">Chapter {n}: {esc(title)}</h4>' if n else "") + f'<div class="pr-list">{"".join(link(m, p) for m, p in hits(n))}</div>')
        cnt = sum(1 for m, p in allp if any(k == key for k, _ in p["books"]))
        if cnt: by_book.append(f'<details class="pr-book" id="pb-{key}"><summary><b>{esc(bk["title"])}</b> <span class="muted">{esc(bk["by"])} · {cnt} problem{"s" if cnt > 1 else ""}</span></summary>{"".join(rows)}</details>')
    pbody = f"""<h1>Problems</h1>
<p class="lede">{len(allp)} problems with full solutions, line by line. The solution stays hidden in its own tab until you open it, and you can uncover it one line at a time.</p>
<p>Every problem is written for this course, and marked with the books that treat the same topic, with the chapter where the course follows the book chapter by chapter. Most of them need only paper and a pencil: they ask you to be the compiler, the machine or the collector for a few steps. The texts of the books' own exercises aren't reproduced here.</p>
<div class="pr-status" id="pr-status"></div>
<nav class="lesson-tabs" id="pr-view" role="tablist"><button type="button" data-v="topic" aria-selected="true">By topic</button><button type="button" data-v="book" aria-selected="false">By book</button></nav>
<div class="pr-filter"><label>Level <select id="pr-level"><option value="">all</option><option value="1">★ warm-up</option><option value="2">★★ standard</option><option value="3">★★★ hard</option></select></label>
<label><input type="checkbox" id="pr-open"> only unsolved</label> <button type="button" class="btn ghost" id="pr-random">Give me one at random</button></div>
<div id="pr-topic">{by_topic}</div><div id="pr-book" hidden>{"".join(by_book)}</div>"""
    (OUT / "problems.html").write_text(page("Problems", pbody, nav, "", page_id="problem-index"))

    st = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Self-test</title><meta name="robots" content="noindex"></head>
<body data-root="" data-page="selftest"><h1>Exercise self-test</h1><p>Grades every exercise's solution (must pass) and starter (must fail) in the browser's Python,
?only=01 restricts to a module.</p>
<pre id="out"></pre><script src="assets/app.js?v=""" + ASSET_VER + """"></script><script>
const EX = """ + json.dumps(ALL_EXERCISES).replace("</", "<\\/") + """;
const CH = """ + json.dumps(ALL_CHALLENGES).replace("</", "<\\/") + """;
window.addEventListener("load", async () => {
  const out = document.getElementById("out"), log = (s) => { out.textContent += s + "\\n"; };
  const only = new URLSearchParams(location.search).get("only");
  const pass = (r) => !r.error && r.results && r.results.length && r.results.every((x) => x.ok);
  let good = 0, bad = 0;
  for (const c of CH) {
    if (only && !c.id.startsWith(only)) continue;
    try {
      const full = QSim.parseQASM("qreg q[" + c.n + "];" + c.locked + c.solution);
      let ok;
      if (c.target.startsWith("state:")) ok = QSim.stateOf(full).fidelity(QSim.stateFromSpec(c.target.slice(6), c.n)) > 0.9999;
      else if (c.target.startsWith("probs:")) { const w = c.target.slice(6).split(",").map(Number), g = QSim.stateOf(full).probs(); ok = w.every((p, i) => Math.abs(p - g[i]) < 1e-4); }
      else ok = QSim.unitaryOverlap(QSim.unitary(QSim.parseQASM(c.target.slice(5))), QSim.unitary(full)) > 0.9999;
      if (ok) { good++; log("PASS " + c.id); } else { bad++; log("FAIL " + c.id); }
    } catch (e) { bad++; log("ERROR " + c.id + ": " + e.message); }
  }
  for (const e of EX) {
    if (only && !e.id.startsWith(only)) continue;
    try {
      const s = await window.PyRun.run(e.solution, e.tests);
      const t = await window.PyRun.run(e.starter, e.tests);
      const sOk = pass(s), tOk = !pass(t);
      if (sOk && tOk) { good++; log("PASS " + e.id); }
      else { bad++; log("FAIL " + e.id + " solution " + (sOk ? "ok" : "BAD: " + (s.error || JSON.stringify((s.results || []).filter((x) => !x.ok))).slice(0, 400)) + " | starter " + (tOk ? "ok" : "BAD (passes)")); }
    } catch (err) { bad++; log("ERROR " + e.id + ": " + err.message); }
  }
  log("DONE " + good + " passed, " + bad + " failed");
});
</script></body></html>"""
    (OUT / "selftest.html").write_text(st)
    (TOOLS / "exercises.json").write_text(json.dumps({"exercises": ALL_EXERCISES, "challenges": ALL_CHALLENGES}, indent=1))
    (OUT / "assets" / "glossary.js").write_text(LAYER.glossary_js())
    bm = Renderer("bookmap").render(LAYER.map_intro() + "\n\n" + LAYER.map_html(
        lambda mid, t: f"modules/{mid}.html" + (f"#{slugify(md_plain(t))}" if t else "")))
    gl = Renderer("glossary").render(LAYER.glossary_html())
    (OUT / "book-map.html").write_text(page("Book Map", FILL(f"<h1>{LAYER.word} {LAYER.thing}, one course</h1>{bm}"), nav, "", page_id="bookmap"))
    (OUT / "glossary.html").write_text(page("Glossary", FILL(f"<h1>Glossary</h1>{gl}"), nav, "", page_id="glossary"))
    print(f"built {len(modules)} modules, {total_quiz} quizzes ({sum(1 for q in quizbank if q['type'] == 'multi')} multi-answer), "
          f"{n_ex} exercises, {n_ch} challenges, {total_w} interactive widgets, {len(MATH.items)} formulas → {OUT}")


if __name__ == "__main__":
    try:
        build()
    except SyntaxError as e:
        print("BUILD ERROR:", e, file=sys.stderr)
        sys.exit(1)
