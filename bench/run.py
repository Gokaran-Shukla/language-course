"""Measures Ember against other languages:  python3 bench/run.py [--rounds=3] [names of programs]
Every program does the same work in every language; the whole run counts (start-up included, compiling not). The smallest of several times counts:
disturbances only ever make a program slower."""
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent))
from ember import check, wasm  # noqa: E402
from ember.__main__ import compile_native, cvm  # noqa: E402
from ember.bytecode import Compiler, dump  # noqa: E402
from ember.lower import lower  # noqa: E402

NAMES = ["fib", "mandel", "nbody", "matmul", "sieve", "sort", "trees", "words"]


def prepare(name, d):
    """language -> command line"""
    src = (HERE / "ember" / f"{name}.em").read_text(); new = lambda: lower(check(src)); cmd = {}
    for b in ("c", "x86"): compile_native(new(), d / f"em_{b}", b); cmd[f"Ember, {'C' if b == 'c' else 'own x86'} backend"] = [d / f"em_{b}"]
    core = new(); (d / "p.emb").write_bytes(dump(core, Compiler(core).codes)); cmd["Ember, bytecode VM in C"] = [cvm(), d / "p.emb"]
    if shutil.which("node"): (d / "p.wasm").write_bytes(wasm.generate(new())); (d / "w.js").write_text(f"const h=require({json.dumps(str(HERE.parent / 'assets' / 'ember-host.js'))});h.run(require('fs').readFileSync({json.dumps(str(d / 'p.wasm'))}),s=>process.stdout.write(s))"); cmd["Ember, WebAssembly"] = ["node", d / "w.js"]
    def add(lang, ext, tool, build, run):
        f = HERE / lang.lower().replace("javascript", "js") / f"{name}.{ext}"
        if not f.exists() or not shutil.which(tool): return
        if build: subprocess.run([str(x).replace("SRC", str(f)) for x in build], check=True, capture_output=True, cwd=d)
        cmd[lang] = [str(x).replace("SRC", str(f)) for x in run]
    add("C", "c", "gcc", ["gcc", "-O2", "SRC", "-o", d / "c", "-lm"], [d / "c"]); add("Rust", "rs", "rustc", ["rustc", "-C", "opt-level=3", "SRC", "-o", d / "rs"], [d / "rs"]); add("Go", "go", "go", ["go", "build", "-o", d / "go", "SRC"], [d / "go"])
    add("Java", "java", "javac", ["javac", "-d", d, "SRC"], ["java", "-cp", d, name]); add("JavaScript", "js", "node", None, ["node", "SRC"]); add("Julia", "jl", "julia", None, ["julia", "--startup-file=no", "SRC"]); add("Python", "py", "python3", None, ["python3", "SRC"])
    return cmd


def main():
    rounds = next((int(a[9:]) for a in sys.argv if a.startswith("--rounds=")), 3); names = [a for a in sys.argv[1:] if a in NAMES] or NAMES; out = {}
    for n in names:
        with tempfile.TemporaryDirectory() as t:
            cmds = prepare(n, Path(t)); times, texts = {}, {}
            for r in range(rounds):
                for lang, c in cmds.items():
                    if r and times[lang] > 20: continue
                    t0 = time.perf_counter(); p = subprocess.run([str(x) for x in c], capture_output=True, text=True); dt = time.perf_counter() - t0
                    if p.returncode: print(n, lang, p.stderr[:300]); times[lang] = float("nan"); continue
                    times[lang] = min(times.get(lang, 1e9), dt); texts[lang] = p.stdout.replace("True", "true").split()
        ref = texts["Ember, C backend"]
        def same(a, b):
            try: return abs(float(a) - float(b)) <= 1e-9 * max(1, abs(float(b)))
            except ValueError: return a == b
        for lang, x in texts.items():
            if len(x) != len(ref) or not all(map(same, x, ref)): print(f"!! {n}: {lang} prints something else: {x[:6]} / {ref[:6]}")
        out[n] = times; print(f"{n:8s}", "  ".join(f"{k}: {v:.2f}" for k, v in sorted(times.items(), key=lambda x: x[1])), flush=True)
    (HERE / "results.json").write_text(json.dumps({"machine": platform.machine(), "cores": os.cpu_count(), "times": {**(json.loads((HERE / "results.json").read_text())["times"] if (HERE / "results.json").exists() else {}), **out}}, indent=1))


if __name__ == "__main__": main()
