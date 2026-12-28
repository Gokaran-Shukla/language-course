"""The command line of Ember:  python3 -m ember COMMAND file.em"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import VERSION, _HERE, cgen, check, ir, lex, optimise, parse, tree, wasm, x86
from .bytecode import VM, Compiler, dump, listing
from .interp import Interpreter
from .lexer import EmberError, place
from .modules import packages
from .lower import core_text, lower

HELP = f"""Ember {VERSION}

  ember FILE              run it (natively compiled if there's a C compiler, else in the virtual machine)
  ember run FILE          the same;  --engine=tree | vm | cvm | c | x86
  ember build FILE [-o NAME]   make a program;  --backend=c | x86 | wasm   -O0 -O1 -O2
  ember check FILE        only look for errors and warnings
  ember fmt FILE          format the file (--stdout: only show it)
  ember test FILE         run all functions whose names begin with test_
  ember profile FILE      which function costs the most steps?
  ember doc FILE          documentation in Markdown from the comments
  ember add ADDRESS       fetch a package with git (https://…, with #TAG for a version); ember get: fetch all that packages.txt names
  ember repl              interactive mode
  ember lsp               language server for editors
  ember tokens | ast | core | bytecode | ir | c | asm FILE     look at the inside"""
NATIVE = _HERE / "native"


def cc(): return next((c for c in ("cc", "gcc", "clang") if shutil.which(c)), None)


def compile_native(core, out: Path, backend="c", level=2):
    f = optimise.optimise(ir.build(core), level); src = out.with_suffix(".c" if backend == "c" else ".s")
    src.write_text(cgen.generate(core, f) if backend == "c" else x86.generate(core, f))
    r = subprocess.run([cc(), "-O2", "-fwrapv", "-fno-strict-aliasing", "-w", "-I", str(NATIVE), str(src), str(NATIVE / "runtime.c"), "-o", str(out), "-lm", "-pthread", "-ldl"], capture_output=True, text=True); src.unlink()
    if r.returncode: raise EmberError("the C compiler failed:\n" + r.stderr[:2000])


def cvm() -> Path:
    p = Path(tempfile.gettempdir()) / f"embervm-{VERSION}-{int((NATIVE / 'vm.c').stat().st_mtime + (NATIVE / 'runtime.c').stat().st_mtime)}"
    if not p.exists(): subprocess.run([cc(), "-O2", "-w", str(NATIVE / "vm.c"), str(NATIVE / "runtime.c"), "-o", str(p), "-lm", "-pthread", "-ldl"], check=True)
    return p


def lapack():
    """If the system has no LAPACK of its own: SciPy and NumPy bring a very fast one with them."""
    if "EMBER_LAPACK" in os.environ: return
    import ctypes.util, importlib.util                                       # noqa: E401
    if ctypes.util.find_library("openblas"): return
    for name in ("scipy", "numpy"):
        s = importlib.util.find_spec(name); home = Path(s.origin).parent if s and s.origin else None
        for lib in sorted(home.parent.glob(f"{name}.libs/*openblas*")) + sorted(home.glob(".dylibs/*openblas*")) if home else []: os.environ["EMBER_LAPACK"] = str(lib); return


def run_native(cmd, path):
    """Run a program. The lines with which Bloch draws become files: name1.svg, name2.svg ..."""
    if path.suffix != ".bloch": return subprocess.run(cmd).returncode
    from .bloch import draw
    lapack(); p = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="surrogateescape"); n = 0
    for ln in p.stdout:
        if ln[:6] == "@plot " or ln[:5] == "@map ": n += 1; f = path.with_name(f"{path.stem}{n}.svg"); f.write_text(draw.svg(ln), encoding="utf-8"); ln = f"[picture: {f.name}]\n"
        print(ln, end="", flush=True)
    return p.wait()


def main(argv) -> int:
    opts = [a for a in argv if a.startswith("-") and a != "-o"]; opt = dict(a.lstrip("-").partition("=")[::2] for a in opts); args = [a for a in argv if a not in opts]
    out = None
    if "-o" in args: i = args.index("-o"); out = args[i + 1]; del args[i:i + 2]
    if not args: print(HELP); return 0
    commands = ("run", "build", "check", "fmt", "test", "profile", "doc", "repl", "lsp", "add", "get", "tokens", "ast", "core", "bytecode", "ir", "c", "asm")
    cmd = args.pop(0) if args[0] in commands else "run"
    from . import tools
    if cmd == "repl": tools.Repl().loop(); return 0
    if cmd == "lsp": tools.LanguageServer().serve(); return 0
    if cmd in ("add", "get"):
        try: print("\n".join(packages(Path("."), args[0] if cmd == "add" and args else None)) or "no packages"); return 0
        except EmberError as e: print("ember:", e.msg, file=sys.stderr); return 1
    if not args: print(HELP); return 2
    path = Path(args[0]); level = next((int(k[1]) for k in opt if k[:1] == "O" and k[1:].isdigit()), 2)
    if not path.exists(): print(f"ember: {path} doesn't exist", file=sys.stderr); return 2
    src = path.read_text()
    try:
        if cmd == "fmt":
            new = tools.format_source(src)
            if "stdout" in opt: print(new, end="")
            elif new != src: path.write_text(new); print("formatted")
            return 0
        if cmd == "tokens": print(*lex(src), sep="\n"); return 0
        if cmd == "ast": print(tree(parse(src) if path.suffix != ".bloch" else __import__("ember.bloch").bloch.BlochParser(src).program())); return 0
        if cmd == "test": return int(tools.run_tests(src, folder=path.parent)[1] > 0)
        if cmd == "profile": tools.profile(src, dialect="bloch" if path.suffix == ".bloch" else "ember"); return 0
        if cmd == "doc": print(tools.documentation(src)); return 0
        c = check(src, folder=path.parent, dialect="bloch" if path.suffix == ".bloch" or "bloch" in opt else "ember")
        for w in c.warnings: print(w.show(src, path.name).replace("error:", "warning:", 1), file=sys.stderr)
        if cmd == "check": print("no errors"); return 0
        engine = opt.get("engine", "c" if cc() else "vm")
        if cmd == "run" and engine == "tree":
            try: Interpreter(c).run(); return 0
            except RecursionError: raise EmberError("too many nested calls") from None
        core = lower(c)
        if cmd == "core": print(core_text(core)); return 0
        if cmd == "bytecode": print(listing(Compiler(core).codes)); return 0
        if cmd == "run" and engine == "vm": VM(core).run(); return 0
        if cmd == "run" and engine == "cvm":
            if path.suffix == ".bloch": lapack()
            with tempfile.NamedTemporaryFile(suffix=".emb") as t: t.write(dump(core, Compiler(core).codes)); t.flush(); return subprocess.run([cvm(), t.name]).returncode
        if cmd == "run":
            with tempfile.TemporaryDirectory() as d: compile_native(core, Path(d) / "program", engine, level); return run_native([str(Path(d) / "program")], path)
        if cmd == "build":
            b = opt.get("backend", "c"); o = Path(out or path.with_suffix(".wasm" if b == "wasm" else "").name)
            if b == "wasm": o.write_bytes(wasm.generate(core))
            else: compile_native(core, o.resolve(), b, level)
            print(f"{o}: {o.stat().st_size} bytes"); return 0
        f = optimise.optimise(ir.build(core), level)
        print("\n\n".join(ir.text(x, core.strings) for x in f.values()) if cmd == "ir" else cgen.generate(core, f) if cmd == "c" else x86.generate(core, f)); return 0
    except EmberError as e:
        sys.stdout.flush()
        from .values import Panic
        print(f"panic in line {place(e.line)}: {e.msg}" if isinstance(e, Panic) else e.show(src, path.name), file=sys.stderr); return 1


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
