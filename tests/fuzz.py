"""Writes random Ember programs and compares all engines with each other: where two disagree, one has a mistake.
    python3 tests/fuzz.py [how many] [first seed]"""
import random
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ember import EmberError, check, ir, optimise  # noqa: E402
from ember.__main__ import compile_native, cvm  # noqa: E402
from ember.bytecode import VM, Compiler, dump  # noqa: E402
from ember.interp import Interpreter  # noqa: E402
from ember.lower import lower  # noqa: E402
from ember.values import raw  # noqa: E402


class Writer:
    """Only correct programs: every expression is made for a wanted type, from variables that exist."""
    def __init__(self, seed): self.r = random.Random(seed); self.n = 0; self.vars = []; self.fns = []; self.loops = 0

    def name(self): self.n += 1; return f"v{self.n}"

    def expr(self, t, d=3):
        r = self.r; have = [n for n, k, _ in self.vars if k == t]
        if d == 0 or r.random() < 0.25: return r.choice(have) if have and r.random() < 0.8 else self.literal(t)
        e = lambda k: self.expr(k, d - 1)
        if t == "int":
            return r.choice([lambda: f"({e('int')} {r.choice(['+', '-', '*', '&', '|', '^'])} {e('int')})", lambda: f"({e('int')} {r.choice(['/', '%'])} {r.choice(['7', '-3', '16', '-1', '1000003'])})", lambda: f"({e('int')} {r.choice(['<<', '>>'])} {r.randint(0, 70)})",
                             lambda: f"(-{e('int')})", lambda: f"len({e('[int]')})", lambda: f"if {e('bool')} {{ {e('int')} }} else {{ {e('int')} }}", lambda: f"at({e('[int]')}, {e('int')})", lambda: f"P({e('int')}, {e('float')}).a", lambda: f"int({e('float')})",
                             lambda: f"match pick({e('int')}) {{ A(x, y) if x > y => x - y, A(x, _) => x, B => {e('int')}, C(z) => int(z) }}", lambda: self.call("int", d) or e("int"), lambda: f"sum(push2({e('[int]')}.map(|q| q ^ {e('int')}), {e('int')}))"])()
        if t == "float": return r.choice([lambda: f"({e('float')} {r.choice(['+', '-', '*', '/'])} {e('float')})", lambda: f"float({e('int')} % 1000)", lambda: f"(-{e('float')})", lambda: f"sqrt({e('float')})", lambda: f"P({e('int')}, {e('float')}).b", lambda: self.call("float", d) or e("float")])()
        if t == "bool": k = r.choice(["int", "float", "int", "str"]); return r.choice([lambda: f"({e(k)} {r.choice(['<', '<=', '>', '>=', '==', '!='])} {e(k)})", lambda: f"({e('bool')} {r.choice(['and', 'or'])} {e('bool')})", lambda: f"(not {e('bool')})"])()
        if t == "str": return r.choice([lambda: f"({e('str')} + {e('str')})", lambda: f"str({e(r.choice(['int', 'float', 'bool', '[int]']))})", lambda: f"slice({e('str')} + \"abc\", 1, 3)"])()
        return r.choice([lambda: f"[{', '.join(e('int') for _ in range(r.randint(0, 5)))}]", lambda: f"{e('[int]')}.filter(|q| q % 3 != {e('int')})", lambda: f"sort({e('[int]')})", lambda: f"reverse({e('[int]')})"])()

    def literal(self, t):
        r = self.r
        return {"int": lambda: str(r.choice([0, 1, 2, -1, 7, 63, 255, r.randint(-10 ** 6, 10 ** 6), 9223372036854775807, -9223372036854775807])), "float": lambda: repr(r.choice([0.0, 1.0, -2.5, 0.1, 1e10, round(r.uniform(-9, 9), 3)])),
                "bool": lambda: r.choice(["true", "false"]), "str": lambda: r.choice(['""', '"x"', '"hello"', '"é"', '"a\\nb"']), "[int]": lambda: r.choice(["[]", "[1, 2, 3]", "[5]", "[0; 4]"])}[t]()

    def call(self, t, d):
        f = [f for f in self.fns if f[2] == t]
        if f: f = self.r.choice(f); return f"{f[0]}({', '.join(self.expr(k, d - 1) for k in f[1])})"

    def stmts(self, d, pad, inloop=False):
        out, r, mark = [], self.r, len(self.vars)
        for _ in range(r.randint(1, 5)):
            c = r.random(); t = r.choice(["int", "int", "float", "bool", "str", "[int]"]); ch = [(n, k) for n, k, m in self.vars if m]
            if c < 0.3: n = self.name(); m = r.random() < 0.6; e = self.expr(t); out.append(f"{pad}{'var' if m else 'let'} {n}: {t} = {e}"); self.vars.append((n, t, m))
            elif c < 0.5 and ch: n, k = r.choice(ch); out.append(f"{pad}{n} {r.choice(['=', '+=', '-=']) if k in ('int', 'float') else '='} {self.expr(k)}")
            elif c < 0.6 and d: out.append(f"{pad}if {self.expr('bool')} {{"); out += self.stmts(d - 1, pad + "  ", inloop); out.append(pad + "} else {"); out += self.stmts(d - 1, pad + "  ", inloop); out.append(pad + "}")
            elif c < 0.75 and d and self.loops < 2: n = self.name(); self.loops += 1; out.append(f"{pad}for {n} in 0..{r.randint(1, 9)} {{"); self.vars.append((n, "int", False)); out += self.stmts(d - 1, pad + "  ", True); self.vars.pop(); self.loops -= 1; out.append(pad + "}")
            elif c < 0.8 and inloop: out.append(f"{pad}if {self.expr('bool')} {{ {r.choice(['break', 'continue'])} }}")
            elif c < 0.88:
                xs = [n for n, k, _ in self.vars if k == "[int]"]
                if xs: x = r.choice(xs); out.append(f"{pad}if len({x}) > 2 and len({x}) < 50 {{ {x}[{r.randint(0, 2)}] = {self.expr('int')}; push({x}, {self.expr('int')}) }}")
            else: out.append(f"{pad}print({self.expr(t)}, {self.expr('int')})")
        del self.vars[mark:]
        return out

    def program(self):
        o = ["struct P { a: int, b: float }", "enum E { A(int, int), B, C(float) }", "fn pick(n: int) -> E { if n % 3 == 0 { A(n, n / 2) } else if n % 2 == 0 { B } else { C(float(n % 100)) } }",
             "fn at(xs: [int], i: int) -> int { if len(xs) == 0 { 0 } else { xs[abs(i % len(xs))] } }", "fn push2(xs: [int], v: int) -> [int] { push(xs, v); xs }"]
        for i in range(self.r.randint(1, 4)):
            ps = [(f"p{j}", self.r.choice(["int", "float", "bool", "str", "[int]", "int"])) for j in range(self.r.randint(0, 8))]; t = self.r.choice(["int", "float", "int"])
            self.vars = [(n, k, False) for n, k in ps]; body = self.stmts(1, "  "); o += [f"fn f{i}({', '.join(f'{n}: {k}' for n, k in ps)}) -> {t} {{", *body, f"  {self.expr(t, 2)}", "}"]; self.fns.append((f"f{i}", [k for _, k in ps], t))
        self.vars = []; return "\n".join(o + ["fn main() {"] + self.stmts(3, "  ") + self.stmts(3, "  ") + ["}", ""])


def results(src, d):
    o = []; Interpreter(check(src), o.append).run(); yield "tree", "".join(o)
    core = lower(check(src)); codes = Compiler(core).codes; o = []; VM(core, codes, o.append).run(); yield "vm", "".join(o)
    p = Path(d) / "x.emb"; p.write_bytes(dump(core, codes)); yield "cvm", subprocess.run([cvm(), p], capture_output=True, timeout=20, env={"EMBER_GC_KB": "4"}).stdout.decode("utf-8", "surrogateescape")
    for lv in (0, 2): core = lower(check(src)); o = []; ir.run(core, optimise.optimise(ir.build(core), lv), o.append); yield f"ir -O{lv}", "".join(o)
    for b, lv in (("x86", 0), ("x86", 2)): compile_native(lower(check(src)), Path(d) / "prog", b, lv); yield f"{b} -O{lv}", subprocess.run([Path(d) / "prog"], capture_output=True, timeout=20, env={"EMBER_GC_KB": "4"}).stdout.decode("utf-8", "surrogateescape")


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 50; first = int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = 0
    with tempfile.TemporaryDirectory() as d:
        for seed in range(first, first + n):
            src = Writer(seed).program()
            try:
                ref = None
                for name, out in results(src, d):
                    out = raw(out)
                    if ref is None: ref = out
                    elif out != ref: bad += 1; Path(f"/tmp/fuzz{seed}.em").write_text(src); a, b = ref.split(b"\n"), out.split(b"\n"); k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), -1); print(f"seed {seed}: {name} differs in line {k + 1}: {a[k][:80]!r} against {b[k][:80]!r}"); break
            except (EmberError, AssertionError, IndexError, KeyError, subprocess.TimeoutExpired, AttributeError, TypeError) as e: bad += 1; Path(f"/tmp/fuzz{seed}.em").write_text(src); print(f"seed {seed}: {type(e).__name__}: {str(e)[:200]}")
    print(f"{n} programs, {bad} disagreements"); return bad > 0


if __name__ == "__main__": sys.exit(main())
