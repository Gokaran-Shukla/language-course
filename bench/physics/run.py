"""Bloch against C, Julia and Python on seven tight-binding problems:  python3 bench/physics/run.py [name ...] [--rounds=3]
Whole run of each program with its start; compiling isn't counted for C and Bloch (Julia compiles while it runs)."""
import json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent.parent))
from ember import check  # noqa: E402
from ember.__main__ import compile_native, lapack  # noqa: E402
from ember.lower import lower  # noqa: E402

rounds = next((int(a[9:]) for a in sys.argv if a.startswith("--rounds=")), 3); d = Path(tempfile.mkdtemp()); out = {}
lapack(); env = {**os.environ, "OPENBLAS_NUM_THREADS": "1", "JULIA_NUM_THREADS": "1"}
only = [a for a in sys.argv[1:] if a[0] != "-"]
if only: out = json.loads((HERE / "results.json").read_text())
for name in only or ("haldane", "kpm", "bands", "green", "large", "ground", "fermi"):
    cmd = {}; core = lower(check((HERE / f"{name}.bloch").read_text(), dialect="bloch")); compile_native(core, d / name); cmd["Bloch"] = ["env", "EMBER_LAPACK=none", str(d / name)]
    if name in ("bands", "green", "large", "ground", "fermi"): cmd["Bloch with LAPACK"] = [str(d / name)]
    if (HERE / f"{name}.c").exists() and shutil.which("gcc"): subprocess.run(["gcc", "-O2", str(HERE / f"{name}.c"), "-o", str(d / f"{name}_c"), "-lm"], check=True); cmd["C"] = [str(d / f"{name}_c")]
    huge = name in ("ground", "fermi")                                      # these two need SciPy; without LAPACK the second one would take minutes
    if huge: cmd = {"Bloch with LAPACK": [str(d / name)], "Python + SciPy": [sys.executable, str(HERE / f"{name}_np.py")]}
    if shutil.which("julia") and not huge: cmd["Julia"] = ["julia", "--startup-file=no", str(HERE / f"{name}.jl")]
    if not huge: cmd["Python + NumPy"] = [sys.executable, str(HERE / f"{name}_np.py")]
    # the same once more in a process that has already run it: without start, imports and compilation
    if shutil.which("julia") and not huge: cmd["Julia, warm"] = ["julia", "--startup-file=no", "-e", f'include("{HERE / name}.jl"); redirect_stdout(devnull) do; global t = @elapsed main(); end; println("@", t)']
    if not huge: cmd["NumPy, warm"] = [sys.executable, "-c", f"import time,io,contextlib; c = compile(open({str(HERE / (name + '_np.py'))!r}).read(), 'x', 'exec'); exec(c, {{}}); t = time.perf_counter()\nwith contextlib.redirect_stdout(io.StringIO()): exec(c, {{}})\nprint('@' + str(time.perf_counter() - t))"]
    if (HERE / f"{name}.py").exists(): cmd["Python"] = [sys.executable, str(HERE / f"{name}.py")]
    best, text = {}, {}
    for _ in range(rounds):
        for k, c in cmd.items(): t = time.perf_counter(); r = subprocess.run(c, capture_output=True, text=True, env=env); x, _, inner = r.stdout.partition("@"); best[k] = min(best.get(k, 1e9), float(inner) if inner else time.perf_counter() - t); text[k] = x.strip() or r.stderr[-300:]
    print(f"{name:8s}", "  ".join(f"{k}: {v:.3f}" for k, v in sorted(best.items(), key=lambda x: x[1]))); base = [float(x) for x in next(iter(text.values())).split()]
    for k, x in text.items():
        try: same = all(abs(float(a) - b) <= 2e-3 for a, b in zip(x.split(), base)) and len(x.split()) == len(base)
        except ValueError: same = False
        if not same: print("   DIFFERENT:", k, x, "| Bloch:", base)
    out[name] = {k: round(v, 3) for k, v in best.items()}
(HERE / "results.json").write_text(json.dumps(out, indent=1) + "\n")
