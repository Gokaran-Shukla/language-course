/* Ember Studio, the Language Designer and the live benchmark. The language itself is written in Python (folder ember) and runs here through Pyodide. MIT License. */
(function () {
  "use strict";
  const esc = (s) => String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  const store = { get: (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } } };
  const save = (name, data, type) => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([data], { type: type || "text/plain" })); a.download = name; document.body.appendChild(a); a.click(); a.remove(); };
  const EX = {
    "Hello": `// Press Run.\nlet name = "world"\nprint("hello, {name}!")\nfor i in 1..4 { print(i, "squared is", i * i) }\n`,
    "Functions and lambdas": `fn compose(f: fn(int) -> int, g: fn(int) -> int) -> fn(int) -> int { |x| g(f(x)) }\n\nfn main() {\n    let double = |x: int| x * 2\n    let inc = |x: int| x + 1\n    print(compose(double, inc)(10), compose(inc, double)(10))\n    print([5, 3, 8, 1].map(double).filter(|x| x > 5).fold(0, |a, b| a + b))\n}\n`,
    "Shapes: enum and match": `enum Shape { Circle(float), Rect(float, float), Empty }\n\nfn area(s: Shape) -> float {\n    match s {\n        Circle(r) => 3.14159 * r * r,\n        Rect(w, h) if w == h => { print("a square!"); w * w }\n        Rect(w, h) => w * h,\n        Empty => 0.0,\n    }\n}\n\n// Remove one arm of the match and look at the error message.\nfor s in [Circle(1.0), Rect(2.0, 2.0), Rect(2.0, 3.0), Empty] { print(s, "has the area", area(s)) }\n`,
    "A calculator with a tree": `enum Expr { Num(float), Add(Expr, Expr), Mul(Expr, Expr), Neg(Expr) }\n\nfn eval(e: Expr) -> float {\n    match e {\n        Num(n) => n,\n        Add(a, b) => eval(a) + eval(b),\n        Mul(a, b) => eval(a) * eval(b),\n        Neg(a) => -eval(a),\n    }\n}\n\nfn text(e: Expr) -> str {\n    match e {\n        Num(n) => str(n),\n        Add(a, b) => "({text(a)} + {text(b)})",\n        Mul(a, b) => "{text(a)} * {text(b)}",\n        Neg(a) => "-{text(a)}",\n    }\n}\n\nlet e = Mul(Add(Num(1.0), Num(2.0)), Neg(Num(4.0)))\nprint(text(e), "=", eval(e))\n`,
    "Word count with a map": `let text = "the cat and the dog and the bird"\nlet count: [str: int] = [:]\nfor w in split(text, " ") {\n    if has(count, w) { count[w] += 1 } else { count[w] = 1 }\n}\nfor w in sort_by(keys(count), |a, b| count[a] > count[b]) { print(count[w], w) }\n`,
    "Primes": `fn primes(n: int) -> [int] {\n    let is_prime = [true; n + 1]\n    let out: [int] = []\n    for i in 2..n + 1 {\n        if is_prime[i] {\n            push(out, i)\n            var j = i * i\n            while j <= n { is_prime[j] = false; j += i }\n        }\n    }\n    out\n}\n\nlet p = primes(200000)\nprint(len(p), "primes, the last one is", p[len(p) - 1])\n`,
    "Mandelbrot": `fn main() {\n    for y in 0..24 {\n        var line = ""\n        for x in 0..70 {\n            let cr = float(x) / 28.0 - 2.0\n            let ci = float(y) / 11.0 - 1.05\n            var zr = 0.0\n            var zi = 0.0\n            var i = 0\n            while i < 60 and zr * zr + zi * zi < 4.0 {\n                let t = zr * zr - zi * zi + cr\n                zi = 2.0 * zr * zi + ci\n                zr = t\n                i += 1\n            }\n            line += slice(" .:-=+*#%@@", i / 6, i / 6 + 1)\n        }\n        print(line)\n    }\n}\n`,
    "Generic binary tree": `enum Tree[T] { Leaf, Node(Tree[T], T, Tree[T]) }\n\nfn insert[T: Ord](t: Tree[T], v: T) -> Tree[T] {\n    match t {\n        Leaf => Node(Leaf, v, Leaf),\n        Node(l, x, r) => if v < x { Node(insert(l, v), x, r) } else { Node(l, x, insert(r, v)) },\n    }\n}\n\nfn walk[T](t: Tree[T], visit: fn(T)) {\n    match t { Leaf => { }, Node(l, x, r) => { walk(l, visit); visit(x); walk(r, visit) } }\n}\n\nvar t: Tree[str] = Leaf\nfor w in ["pear", "fig", "apple", "plum"] { t = insert(t, w) }\nwalk(t, |w| print(w))\n`,
    "An error on purpose": `fn average(xs: [float]) -> float { sum(xs) / len(xs) }\n\nprint(average([1.0, 2.0, 4.0]))\n`,
  };
  const TABS = [["out", "Output"], ["tokens", "1 Tokens"], ["ast", "2 Tree"], ["core", "3 Core"], ["bytecode", "4 Bytecode"], ["ir", "5 IR"], ["c", "6a C"], ["asm", "6b x86-64"], ["wasm", "6c WebAssembly"], ["debug", "Debugger"], ["profile", "Profile"]];
  const PY = `
import json, io, contextlib, base64
import ember
from ember import lexer
from ember.lexer import EmberError
from ember.values import Panic
lexer.ACTIVE = json.loads(KW) or None
def work():
    r = {}
    try:
        if WHAT == "fmt":
            from ember.tools import format_source
            return {"fmt": format_source(SRC)}
        if WHAT == "tokens":
            n, out = 0, ""
            for t in ember.lex(SRC):
                if t.line != n: out += f"\\n{t.line:4d}  "; n = t.line
                out += repr(t) + "  "
            return {"text": out.strip("\\n")}
        if WHAT == "ast": return {"text": ember.tree(ember.parse(SRC))}
        c = ember.check(SRC); r["warnings"] = [w.show(SRC).replace("error:", "warning:", 1) for w in c.warnings]
        if WHAT == "debug":
            from ember.tools import Debugger
            d = Debugger(SRC, 3000); return {"frames": d.frames, "output": d.output, "error": d.error}
        if WHAT == "profile":
            from ember.tools import profile
            o = []; profile(SRC, o.append); r["text"] = "\\n".join(o); return r
        if WHAT == "tree":
            from ember.interp import Interpreter
            i = Interpreter(c, print_); i.run(); r["steps"] = i.steps; return r
        from ember.lower import lower, core_text
        core = lower(c)
        if WHAT == "core": r["text"] = core_text(core); return r
        if WHAT == "wasmrun" or WHAT == "wasm":
            from ember.wasm import generate
            b = generate(core); r["wasm"] = base64.b64encode(b).decode(); return r
        if WHAT in ("bytecode", "vm"):
            from ember.bytecode import Compiler, listing, VM
            cs = Compiler(core, fuse=not RAW).codes
            if WHAT == "bytecode": r["text"] = listing(cs); return r
            v = VM(core, cs, print_); v.run(); r["steps"] = v.steps; return r
        from ember import ir, optimise, cgen, x86
        f = optimise.optimise(ir.build(core), LEVEL)
        r["text"] = "\\n\\n".join(ir.text(x, core.strings) for x in f.values()) if WHAT == "ir" else cgen.generate(core, f) if WHAT == "c" else x86.generate(core, f)
    except RecursionError: r["error"] = "panic: too many nested calls"
    except Panic as e: r["error"] = f"panic in line {e.line}: {e.msg}"
    except EmberError as e: r["error"] = e.show(SRC); r["line"] = e.line
    return r
buf = []
def print_(s): buf.append(s)
import time
t0 = time.perf_counter(); r = work(); r["ms"] = (time.perf_counter() - t0) * 1000; r["out"] = "".join(buf)[:200000]
print("@@" + json.dumps(r))
`;
  async function ask(src, what, o) {
    o = o || {}; const q = (s) => JSON.stringify(s), code = `SRC = ${q(src)}\nWHAT = ${q(what)}\nLEVEL = ${o.level === undefined ? 2 : o.level}\nRAW = ${o.raw ? "True" : "False"}\nKW = ${q(JSON.stringify(o.kw || null))}\n` + PY;
    const r = await window.PyRun.run(code, null, o.status); const i = (r.out || "").lastIndexOf("@@"); if (i < 0) throw new Error(r.error || r.out || "no answer"); return JSON.parse(r.out.slice(i + 2));
  }
  const bytes = (b) => Uint8Array.from(atob(b), (c) => c.charCodeAt(0));
  /* the module as text: sections with their sizes, and the first bytes */
  function sections(b) { const names = ["custom", "types", "imports", "functions", "table", "memory", "globals", "exports", "start", "elements", "code", "data"]; let i = 8, o = `${b.length} bytes\n00 61 73 6d  "\\0asm": the magic number\n01 00 00 00  version 1\n\n`; const leb = () => { let r = 0, s = 0, x; do { x = b[i++]; r |= (x & 127) << s; s += 7; } while (x & 128); return r; }; while (i < b.length) { const at = i, id = b[i++], n = leb(), end = i + n; const cnt = b[i]; o += `section ${String(id).padStart(2)} ${names[id].padEnd(10)} at byte ${String(at).padStart(6)}, ${String(n).padStart(6)} bytes, starts with ${[...b.slice(i, i + 12)].map((x) => x.toString(16).padStart(2, "0")).join(" ")} …\n`; void cnt; i = end; } return o; }

  function studio(el) {
    el.innerHTML = `<div class="st-bar"><select class="em-ex" aria-label="Example"><option value="">Open an example …</option>${Object.keys(EX).map((k) => `<option>${esc(k)}</option>`).join("")}</select><button class="btn sm em-run">▶ Run</button><select class="em-engine" aria-label="Engine"><option value="wasmrun">compiled to WebAssembly</option><option value="vm">bytecode machine</option><option value="tree">tree walker</option></select><button class="btn sm ghost em-fmt">Format</button><button class="btn sm ghost em-save">Save</button></div>
<div class="sd-two em-two"><textarea class="sd-code em-src" spellcheck="false" autocapitalize="off" autocorrect="off" aria-label="Ember program"></textarea><div><div class="vh-tabs em-tabs">${TABS.map(([k, t]) => `<button data-t="${k}">${t}</button>`).join("")}</div><div class="em-opt st-bar small"></div><div class="em-view"></div></div></div>`;
    const q = (s) => el.querySelector(s), src = q(".em-src"), view = q(".em-view"), opt = q(".em-opt"); let tab = "out", level = 2, raw = false, n = 0;
    const con = (t, bad) => `<pre class="sd-con${bad ? " bad" : ""}">${esc(t)}</pre>`, status = (s) => { view.innerHTML = `<p class="muted small">${s === "loading" ? "Starting Python (once, a few seconds) …" : "Working …"}</p>`; };
    async function show() {
      const me = ++n, what = tab === "out" ? q(".em-engine").value : tab; el.querySelectorAll("[data-t]").forEach((b) => b.classList.toggle("on", b.dataset.t === tab)); store.set("language-studio", src.value);
      opt.innerHTML = /^(ir|c|asm)$/.test(tab) ? `<label>optimisation <select class="em-lv">${[0, 1, 2].map((l) => `<option value="${l}"${l === level ? " selected" : ""}>${["none", "in every function", "everything, with inlining"][l]}</option>`).join("")}</select></label>` : tab === "bytecode" ? `<label><input type="checkbox" class="em-raw"${raw ? " checked" : ""}> without combined instructions</label>` : "";
      const lv = q(".em-lv"), rw = q(".em-raw"); if (lv) lv.onchange = () => { level = +lv.value; show(); }; if (rw) rw.onchange = () => { raw = rw.checked; show(); };
      try {
        status("running"); const r = await ask(src.value, what, { level, raw, status }); if (me !== n) return; const warn = (r.warnings || []).map((w) => con(w)).join("");
        if (r.error && tab !== "debug") { view.innerHTML = warn + (r.out ? con(r.out) : "") + con(r.error, true); if (r.line) mark(r.line); return; }
        if (tab === "debug") return debug(r);
        if (tab === "wasm") { view.innerHTML = con(sections(bytes(r.wasm))) + `<button class="btn sm ghost em-dl">Save the module</button>`; q(".em-dl").onclick = () => save("program.wasm", bytes(r.wasm), "application/wasm"); return; }
        if (what === "wasmrun") { const o = []; let end = ""; let bad = false; try { const x = await window.EmberHost.run(bytes(r.wasm), (s) => { if (o.length < 5000) o.push(s); }); end = `translated in ${r.ms.toFixed(0)} ms, ran for ${x.ms < 10 ? x.ms.toFixed(2) : x.ms.toFixed(0)} ms as machine code`; } catch (e) { end = (e.line ? `panic in line ${e.line}: ` : "panic: ") + e.message; bad = true; } view.innerHTML = warn + con(o.join("")) + (bad ? con(end, true) : `<p class="muted small">${esc(end)}</p>`); return; }
        view.innerHTML = warn + con(r.text !== undefined ? r.text : r.out) + (r.steps ? `<p class="muted small">${r.steps.toLocaleString("en")} steps in ${r.ms.toFixed(0)} ms</p>` : "");
      } catch (e) { if (me === n) view.innerHTML = con(e.message || String(e), true); }
    }
    const mark = (line) => { const t = src.value.split("\n"); let a = 0; for (let i = 0; i < line - 1; i++) a += t[i].length + 1; src.setSelectionRange(a, a + (t[line - 1] || "").length); };
    function debug(r) {
      if (!r.frames || !r.frames.length) { view.innerHTML = con(r.error || "nothing to step through", true); return; } let k = 0; const lines = src.value.split("\n");
      view.innerHTML = `<div class="st-bar"><button class="btn sm ghost" data-s="-1">◀ back</button><button class="btn sm" data-s="1">step ▶</button><button class="btn sm ghost" data-s="end">to the end</button><span class="em-k small"></span></div><input type="range" min="0" max="${r.frames.length - 1}" value="0" class="em-sl" aria-label="Step"><pre class="sd-con em-code"></pre><div class="em-vars"></div><pre class="sd-con em-o"></pre>${r.error ? con(r.error, true) : ""}`;
      const go = () => { const f = r.frames[k], a = Math.max(0, f.line - 6); q(".em-code").innerHTML = lines.slice(a, a + 12).map((l, i) => (a + i + 1 === f.line ? `<b class="em-now">${String(a + i + 1).padStart(3)} ${esc(l)}</b>` : `${String(a + i + 1).padStart(3)} ${esc(l)}`)).join("\n"); q(".em-k").textContent = `step ${k + 1} of ${r.frames.length}`; q(".em-sl").value = k; const all = { ...f.globals, ...f.vars }; q(".em-vars").innerHTML = `<p class="small">${esc(f.stack.slice(1).join(" → ") || "top level")}</p><table>${Object.entries(all).map(([n, v]) => `<tr><th>${esc(n)}</th><td><code>${esc(v.slice(0, 160))}</code></td></tr>`).join("")}</table>`; q(".em-o").textContent = r.output.slice(0, f.out).join("").slice(-1500); };
      view.querySelectorAll("[data-s]").forEach((b) => (b.onclick = () => { k = b.dataset.s === "end" ? r.frames.length - 1 : Math.max(0, Math.min(r.frames.length - 1, k + +b.dataset.s)); go(); })); q(".em-sl").oninput = (e) => { k = +e.target.value; go(); }; go();
    }
    q(".em-tabs").addEventListener("click", (e) => { if (e.target.dataset.t) { tab = e.target.dataset.t; show(); } }); q(".em-run").onclick = () => { tab = "out"; show(); }; q(".em-engine").onchange = () => { tab = "out"; show(); }; q(".em-ex").onchange = (e) => { const k = e.target.value; e.target.value = ""; if (EX[k]) { src.value = EX[k]; tab = "out"; show(); } }; q(".em-save").onclick = () => save("program.em", src.value);
    q(".em-fmt").onclick = async () => { try { const r = await ask(src.value, "fmt", { status }); if (r.fmt) { src.value = r.fmt; show(); } else view.innerHTML = con(r.error, true); } catch (e) { view.innerHTML = con(e.message, true); } };
    src.addEventListener("keydown", (e) => { if (e.key === "Tab") { e.preventDefault(); src.setRangeText("    ", src.selectionStart, src.selectionEnd, "end"); } if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { tab = "out"; show(); } });
    const P = new URLSearchParams(location.search), want = P.get("show") && Object.keys(EX).find((k) => k.startsWith(P.get("show"))); src.value = P.get("code") || (want ? EX[want] : store.get("language-studio") || EX.Hello); if (TABS.some(([k]) => k === P.get("tab"))) tab = P.get("tab");
    if (el.dataset.src) src.value = el.dataset.src; view.innerHTML = `<p class="muted small">Press Run, or choose a step to look inside.</p>`; if (P.get("run") || P.get("tab")) show();
  }

  /* ---------------------------------------------------------------- Language Designer */
  const WORDS = ["fn", "let", "var", "if", "else", "while", "for", "in", "return", "break", "continue", "struct", "enum", "match", "and", "or", "not", "true", "false", "print", "len", "push"];
  const SETS = {
    English: { name: "Ember", ext: "em", w: WORDS },
    "Hindi (हिन्दी)": { name: "Jwala", ext: "jwala", w: ["काम", "मानो", "चर", "अगर", "वरना", "जबतक", "हर", "में", "लौटाओ", "रुको", "आगे", "ढांचा", "विकल्प", "मिलाओ", "और", "या", "नहीं", "सच", "झूठ", "लिखो", "लंबाई", "जोड़ो"] },
    "Hindi in Latin letters": { name: "Jwala", ext: "jwala", w: ["kaam", "maano", "badlo", "agar", "warna", "jabtak", "har", "mein", "lautao", "ruko", "aage", "dhancha", "vikalp", "milao", "aur", "ya", "nahi", "sach", "jhooth", "likho", "lambai", "jodo"] },
    "Arabic (العربية)": { name: "Jamra", ext: "jamra", w: ["دالة", "ليكن", "متغير", "اذا", "والا", "طالما", "لكل", "في", "ارجع", "توقف", "تابع", "بنية", "تعداد", "طابق", "و", "او", "ليس", "صحيح", "خطأ", "اطبع", "طول", "اضف"] },
    "German (Deutsch)": { name: "Glut", ext: "glut", w: ["funktion", "sei", "variable", "wenn", "sonst", "solange", "für", "aus", "gib", "stopp", "weiter", "struktur", "auswahl", "vergleiche", "und", "oder", "nicht", "wahr", "falsch", "schreibe", "länge", "anhängen"] },
    "Spanish (Español)": { name: "Brasa", ext: "brasa", w: ["función", "sea", "variable", "si", "sino", "mientras", "para", "en", "devuelve", "rompe", "sigue", "estructura", "opción", "según", "y", "o", "no", "cierto", "falso", "escribe", "largo", "agrega"] },
    "As short as possible": { name: "Spark", ext: "sp", w: ["f", "l", "v", "i", "e", "w", "r", "n", "ret", "br", "co", "st", "en", "m", "and", "or", "not", "T", "F", "p", "len", "push"] },
  };
  const SAMPLE = `// the same program in every vocabulary\nstruct Fruit { name: str, price: int }\nenum Size { Small, Large(int) }\n\nfn total(basket: [Fruit]) -> int {\n    var sum = 0\n    for item in basket { sum += item.price }\n    return sum\n}\n\nfn judge(n: int) -> Size { if n > 10 and not (n == 13) { Large(n) } else { Small } }\n\nfn main() {\n    let basket = [Fruit("mango", 7), Fruit("fig", 2)]\n    push(basket, Fruit("melon", 5))\n    print(len(basket), total(basket))\n    match judge(total(basket)) {\n        Large(n) => print("a full basket:", n),\n        Small => print("a light one"),\n    }\n    var i = 3\n    while true { print(i); i -= 1; if i == 0 { break } }\n}\n`;
  function designer(el) {
    el.innerHTML = `<div class="st-bar"><label>start from <select class="de-set">${Object.keys(SETS).map((k) => `<option>${k}</option>`).join("")}</select></label><label>name <input class="de-name" size="10"></label><label>file ending <input class="de-ext" size="6"></label></div><div class="de-words"></div><div class="sd-two"><div><p class="small">A program in your language. Change it:</p><textarea class="sd-code de-src" spellcheck="false" autocapitalize="off"></textarea></div><div><div class="st-bar"><button class="btn sm de-run">▶ Run</button><button class="btn sm ghost de-dl">Download the language</button><button class="btn sm ghost de-ref">Download its reference</button></div><div class="de-out"></div></div></div>`;
    const q = (s) => el.querySelector(s), IN = () => [...el.querySelectorAll("[data-w]")]; let cur = {};
    const words = () => Object.fromEntries(IN().map((i) => [i.dataset.w, i.value.trim()])), swap = (src, from, to) => { const m = {}; for (const k in from) m[from[k]] = to[k]; let out = "", i = 0; while (i < src.length) { const c = src[i]; if (c === '"') { let j = i + 1; while (j < src.length && src[j] !== '"') j += src[j] === "\\" ? 2 : 1; out += src.slice(i, j + 1); i = j + 1; } else if (src.startsWith("//", i)) { let j = src.indexOf("\n", i); if (j < 0) j = src.length; out += src.slice(i, j); i = j; } else { const w = /^[\p{L}_][\p{L}\p{M}\p{N}_]*/u.exec(src.slice(i)); if (w) { out += Object.prototype.hasOwnProperty.call(m, w[0]) ? m[w[0]] : w[0]; i += w[0].length; } else { out += c; i++; } } } return out; };
    const base = Object.fromEntries(WORDS.map((w) => [w, w])), kw = () => { const w = words(), o = {}, seen = {}; for (const k in w) { if (!/^[\p{L}_][\p{L}\p{M}\p{N}_]*$/u.test(w[k])) throw new Error(`"${w[k]}" can't be a word: letters, digits and _ only, and no digit at the beginning`); if (seen[w[k]]) throw new Error(`"${w[k]}" is used for both ${seen[w[k]]} and ${k}`); seen[w[k]] = k; o[w[k]] = k; } o["import"] = "import"; return o; };
    const bad = (e) => { q(".de-out").innerHTML = `<pre class="sd-con bad">${esc(e.message || e)}</pre>`; };
    const load = (k) => { const s = SETS[k]; q(".de-name").value = s.name; q(".de-ext").value = s.ext; q(".de-words").innerHTML = WORDS.map((w, i) => `<label><code>${w}</code><input data-w="${w}" value="${s.w[i]}" size="9"></label>`).join(""); cur = words(); q(".de-src").value = swap(SAMPLE, base, cur); IN().forEach((i) => (i.onchange = () => { try { kw(); } catch (e) { bad(e); return; } const now = words(); q(".de-src").value = swap(q(".de-src").value, cur, now); cur = now; })); };
    const status = (s) => { q(".de-out").innerHTML = `<p class="muted small">${s === "loading" ? "Starting Python (once, a few seconds) …" : "Working …"}</p>`; };
    q(".de-set").onchange = (e) => load(e.target.value); load("English");
    q(".de-run").onclick = async () => { try { const r = await ask(q(".de-src").value, "wasmrun", { kw: kw(), status }); if (r.error) return bad(r.error); const o = []; const x = await window.EmberHost.run(bytes(r.wasm), (s) => o.push(s)); q(".de-out").innerHTML = `<pre class="sd-con">${esc(o.join(""))}</pre><p class="muted small">${esc(q(".de-name").value)} compiled this in ${r.ms.toFixed(0)} ms and ran it in ${x.ms.toFixed(1)} ms.</p>`; } catch (e) { bad(e); } };
    q(".de-dl").onclick = async () => {
      try {
        const map = kw(), name = q(".de-name").value.replace(/\W+/g, "") || "Mylang", files = {}; status("running"); const root = (document.body.dataset.root || "") + "assets/ember/"; for (const f of ["__init__.py", "lexer.py", "parser.py", "checker.py", "values.py", "interp.py", "lower.py", "bytecode.py", "ir.py", "optimise.py", "cgen.py", "x86.py", "wasm.py", "tools.py", "__main__.py", "prelude.em", "native/runtime.h", "native/runtime.c", "native/vm.c"]) { const r = await fetch(root + f); if (!r.ok) throw new Error(`the file ${f} can't be loaded`); files[f] = await r.text(); }
        const code = `#!/usr/bin/env python3\n"""${name}: a programming language in one file, made with the Language Designer.\n\n    python3 ${name.toLowerCase()}.py program.${q(".de-ext").value}        runs a program\n    python3 ${name.toLowerCase()}.py                   shows all commands\n\nBuilt on Ember (MIT License). It unpacks itself into a folder beside this file on first use: change the parts there."""\nimport json, sys\nfrom pathlib import Path\n\nWORDS = json.loads(r'''${JSON.stringify(map)}''')\nFILES = json.loads(${JSON.stringify(JSON.stringify(files)).replace(/[\u007f-\uffff]/g, (c) => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"))})\nhome = Path(__file__).resolve().parent / "${name.toLowerCase()}_parts"\nif not (home / "ember" / "__main__.py").exists():\n    for name, text in FILES.items():\n        p = home / "ember" / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding="utf-8")\nsys.path.insert(0, str(home))\nfrom ember import lexer\nlexer.ACTIVE = WORDS\nfrom ember.__main__ import main\nsys.exit(main(sys.argv[1:]))\n`;
        save(name.toLowerCase() + ".py", code, "text/x-python"); q(".de-out").innerHTML = `<p><b>${esc(name.toLowerCase())}.py</b> is a complete language in one file. On a computer with Python 3.10 or later:</p><pre class="sd-con">python3 ${esc(name.toLowerCase())}.py program.${esc(q(".de-ext").value)}</pre><p class="small muted">With a C compiler (gcc or clang) it translates to machine code, without one it uses the bytecode machine.</p>`;
      } catch (e) { bad(e); }
    };
    q(".de-ref").onclick = () => { try { kw(); } catch (e) { return bad(e); } const w = words(), n = q(".de-name").value, t = `# ${n}: a short reference\n\n| ${n} | Ember | Meaning |\n|---|---|---|\n` + [["fn", "a function"], ["let", "a name for a value"], ["var", "a variable that can change"], ["if", "condition"], ["else", "otherwise"], ["while", "repeat as long as"], ["for", "for each"], ["in", "… of a range or list"], ["return", "give back a value"], ["break", "leave the loop"], ["continue", "next round"], ["struct", "a record type"], ["enum", "a type with variants"], ["match", "choose by pattern"], ["and", "both"], ["or", "at least one"], ["not", "opposite"], ["true", ""], ["false", ""], ["print", "write a line"], ["len", "length"], ["push", "append to a list"]].map(([k, m]) => `| \`${w[k]}\` | \`${k}\` | ${m} |`).join("\n") + `\n\n## Example\n\n\`\`\`\n${q(".de-src").value}\`\`\`\n`; save(n.toLowerCase() + "-reference.md", t); };
  }

  /* ---------------------------------------------------------------- benchmark in the browser */
  const BENCH = { "Fibonacci of 24 (calls)": ["fn fib(n: int) -> int { if n < 2 { n } else { fib(n - 1) + fib(n - 2) } }\nprint(fib(24))", () => { const f = (n) => (n < 2 ? n : f(n - 1) + f(n - 2)); return f(24); }], "Primes up to 60 000 (lists)": ["fn main() { let n = 60000\n let p = [true; n + 1]\n var c = 0\n for i in 2..n + 1 { if p[i] { c += 1; var j = i * i; while j <= n { p[j] = false; j += i } } }\n print(c) }", () => { const n = 60000, p = new Array(n + 1).fill(true); let c = 0; for (let i = 2; i <= n; i++) if (p[i]) { c++; for (let j = i * i; j <= n; j += i) p[j] = false; } return c; }], "Sum of square roots (floating point)": ["var s = 0.0\nfor i in 0..100000 { s += sqrt(float(i)) }\nprint(s)", () => { let s = 0; for (let i = 0; i < 100000; i++) s += Math.sqrt(i); return s; }] };
  function live(el) {
    el.innerHTML = `<div class="st-bar"><button class="btn sm">Measure on this device</button></div><div class="lb"></div>`; const out = el.querySelector(".lb"); el.querySelector("button").onclick = async () => {
      let h = ""; try { for (const [name, [src, js]] of Object.entries(BENCH)) { const t = {}; for (const [k, what] of [["tree walker in Python", "tree"], ["bytecode machine in Python", "vm"]]) { out.innerHTML = h + `<p class="muted small">${esc(name)}: ${k} …</p>`; const r = await ask(src, what, {}); if (r.error) throw new Error(r.error); t[k] = r.ms; } const r = await ask(src, "wasmrun", {}); const code = bytes(r.wasm); let sum = 0, n = 0; while (sum < 60 && n < 400) { sum += (await window.EmberHost.run(code, () => {})).ms; n++; } t["WebAssembly"] = sum / n; sum = n = 0; while (sum < 60 && n < 4000) { const a = performance.now(); for (let i = 0; i < 20; i++) window.__keep = js(); sum += performance.now() - a; n += 20; } t["JavaScript, by hand"] = sum / n; const m = Math.max(...Object.values(t)); h += `<h4>${esc(name)}</h4><table class="bench">${Object.entries(t).map(([k, v]) => `<tr><th>${k}</th><td><div class="bbar"><i style="width:${Math.max(0.5, 100 * v / m)}%"></i></div></td><td>${v < 10 ? v.toFixed(2) : v.toFixed(0)} ms</td></tr>`).join("")}</table>`; out.innerHTML = h; } } catch (e) { out.innerHTML = h + `<pre class="sd-con bad">${esc(e.message)}</pre>`; }
    };
  }
  /* Ember programs inside the text get a button that runs them right there */
  function inline(el) {
    const code = el.querySelector("textarea.raw").value, bar = el.querySelector(".code-actions"); if (!bar || el.dataset.mode === "part") return; const run = document.createElement("button"), open = document.createElement("a"); run.className = "btn sm"; run.textContent = "▶ Run"; open.className = "btn sm ghost"; open.textContent = "Open in Studio"; open.href = (document.body.dataset.root || "") + "studio.html?code=" + encodeURIComponent(code); bar.prepend(run, open); let out = null;
    run.onclick = async () => { if (!out) { out = document.createElement("div"); el.after(out); } const status = (s) => { out.innerHTML = `<p class="muted small">${s === "loading" ? "Starting Python (once, a few seconds) …" : "Working …"}</p>`; }; try { const r = await ask(code, "wasmrun", { status }); if (r.error) { out.innerHTML = `<pre class="sd-con bad">${esc(r.error)}</pre>`; return; } const o = []; let e = ""; try { await window.EmberHost.run(bytes(r.wasm), (s) => o.push(s)); } catch (x) { e = `panic in line ${x.line}: ${x.message}`; } out.innerHTML = `<pre class="sd-con">${esc((r.warnings || []).join("\n") + o.join("") + e)}</pre>`; } catch (x) { out.innerHTML = `<pre class="sd-con bad">${esc(x.message)}</pre>`; } };
  }
  document.addEventListener("DOMContentLoaded", () => { for (const [c, f] of [["ember-studio", studio], ["language-designer", designer], ["live-bench", live]]) document.querySelectorAll("div." + c).forEach(f); document.querySelectorAll('.code[data-lang="ember"]').forEach(inline); });
})();
