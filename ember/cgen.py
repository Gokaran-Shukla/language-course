"""Step 8a of Ember: intermediate representation -> C. The C compiler does the last mile. MIT License."""
from __future__ import annotations

import math

from .ir import number
from .lexer import FILES
from .lower import RET, Core

CT = {"i": "i64", "p": "i64", "f": "double", None: "void"}
SIGN = {"add": "+", "sub": "-", "mul": "*", "div": "/", "and": "&", "or": "|", "xor": "^", "eq": "==", "ne": "!=", "lt": "<", "le": "<=", "gt": ">", "ge": ">="}


def cstr(b: bytes) -> str: return '"' + "".join(chr(c) if 32 <= c < 127 and c not in (34, 92, 63) else f"\\{c:03o}" for c in b) + '"'
def cfloat(x): return "NAN" if x != x else ("-" if x < 0 else "") + "INFINITY" if math.isinf(x) else repr(x)
def cint(x): return "INT64_MIN" if x == -(1 << 63) else f"INT64_C({x})" if abs(x) > 1 << 31 else str(x)


def generate(core: Core, funs: dict) -> str:
    ids = {n: f"em_f{i}" for i, n in enumerate(funs)}
    head = lambda f: f"static {CT[f.ret]} {ids[f.name]}({', '.join(f'{CT[k]} p{i}' for i, k in enumerate(f.params)) or 'void'})"
    o = ['#include "runtime.h"', "#include <math.h>", f"static i64 G[{len(core.globals) + len(core.strings) + 1}];", f"#define STR(n) G[{len(core.globals)} + (n)]", "#define MEM(p, o) (*(i64 *)((p) + (o)))", "#define MEMF(p, o) (*(double *)((p) + (o)))"]
    o += [head(f) + ";" for f in funs.values()]
    for f in funs.values():
        number(f); o += ["", f"/* {f.name} */", head(f) + " {"]
        var = [v for b in f.blocks for v in b.phis + b.ins if v.t and v.op not in ("const", "constf", "param", "str")]
        for k in "if":
            n = [f"v{v.id}" + (f", t{v.id}" if v.op == "phi" else "") for v in var if CT[v.t] == CT[k]]
            if n: o.append(f"  {CT[k]} {', '.join(n)};")
        def a(v): return cint(v.imm) if v.op == "const" else cfloat(v.imm) if v.op == "constf" else f"p{v.imm}" if v.op == "param" else f"STR({v.imm})" if v.op == "str" else f"v{v.id}"
        def go(b, to):                                                                       # the phis of the next block get their values, all at the same time
            i = to.preds.index(b); m = [(v, v.args[i]) for v in to.phis if v.args[i] is not v]
            if len(m) == 1: return f"v{m[0][0].id} = {a(m[0][1])}; goto b{to.id};"
            return "".join(f"t{v.id} = {a(x)}; " for v, x in m) + "".join(f"v{v.id} = t{v.id}; " for v, _ in m) + f"goto b{to.id};"
        for b in f.blocks:
            o.append(f"  b{b.id}: ;")
            for v in b.ins:
                if v.op in ("const", "constf", "param", "str"): continue
                x = [a(y) for y in v.args]; p, _, k = v.op.partition("."); e = None
                if p in ("div", "rem") and k == "i":
                    c = v.args[1].imm if v.args[1].op == "const" else 0
                    if c in (0, -1): o.append(f"    if (!{x[1]}) em_divzero({v.imm});"); e = f"{x[1]} == -1 ? {'-' + x[0] if p == 'div' else '0'} : {x[0]} {'/' if p == 'div' else '%'} {x[1]}"
                    else: e = f"{x[0]} {'/' if p == 'div' else '%'} {x[1]}"
                elif p in ("shl", "shr"): e = f"(i64)((uint64_t){x[0]} << ({x[1]} & 63))" if p == "shl" else f"{x[0]} >> ({x[1]} & 63)"
                elif p in SIGN and k: e = f"{x[0]} {SIGN[p]} {x[1]}"
                elif p == "neg": e = f"-{x[0]}" if not x[0].startswith("-") else f"-({x[0]})"
                elif p == "not": e = f"!{x[0]}"
                elif p == "inv": e = f"~{x[0]}"
                elif p == "i2f": e = f"(double){x[0]}"
                elif p == "f2i": e = f"em_f2i({x[0]})"
                elif p in ("bits", "unbits"): e = f"em_{'b' if p == 'bits' else 'f'}({x[0]})"
                elif p == "math": e = f"{v.imm}({x[0]})"
                elif p == "load": e = f"MEM{'F' if v.t == 'f' else ''}({x[0]}, {v.imm[0]})"
                elif p == "loadx": e = f"MEM{'F' if v.t == 'f' else ''}({x[0]}, {x[1]} * 8)"
                elif p == "store": e = f"MEM{'F' if v.args[1].t == 'f' else ''}({x[0]}, {v.imm[0]}) = {x[1]}"
                elif p == "storex": e = f"MEM{'F' if v.args[2].t == 'f' else ''}({x[0]}, {x[1]} * 8) = {x[2]}"
                elif p == "check": e = f"if (__builtin_expect((uint64_t){x[0]} >= (uint64_t){x[1]}, 0)) em_bounds({x[0]}, {x[1]}, {v.imm})"
                elif p == "gload": e = f"{'em_f(' if v.t == 'f' else ''}G[{v.imm}]{')' if v.t == 'f' else ''}"
                elif p == "gstore": e = f"G[{v.imm}] = {'em_b(' + x[0] + ')' if v.args[0].t == 'f' else x[0]}"
                elif p == "fnref": e = f"(i64){ids[v.imm]}"
                elif p == "call": e = f"{ids[v.imm]}({', '.join(x)})"
                elif p == "calli": e = f"(({CT[v.t]} (*)({', '.join(CT[y.t] for y in v.args)}))MEM({x[0]}, 0))({', '.join(x)})"
                elif p == "rt": e = f"em_{v.imm}({', '.join(x)})"
                elif p in ("new", "list"):
                    o.append(f"    v{v.id} = em_{'new' if p == 'new' else 'list_new'}({len(x)});"); base = f"v{v.id}" if p == "new" else f"MEM(v{v.id}, 16)"
                    o += [f"    MEM{'F' if y.t == 'f' else ''}({base}, {8 * i}) = {z};" for i, (y, z) in enumerate(zip(v.args, x))]; continue
                o.append(f"    {f'v{v.id} = ' if v.t else ''}{e};")
            k, x, s = b.term
            o.append("    " + ("return " + a(x[0]) + ";" if k == "ret" and x else "return;" if k == "ret" else go(b, s[0]) if k == "jmp" else f"if ({a(x[0])}) {{ {go(b, s[0])} }} else {{ {go(b, s[1])} }}"))
        o.append("}")
    o += ["", f"const char em_files[] = {cstr(chr(10).join(f[0] for f in FILES[1:]).encode())};"]
    o += ["int main(void) {", f"  em_init(__builtin_frame_address(0), G, {len(core.globals) + len(core.strings)});"]
    from .values import raw
    o += [f"  STR({i}) = em_lit({cstr(raw(s))}, {len(raw(s))});" for i, s in enumerate(core.strings)]
    return "\n".join(o + [f"  {ids['main$']}();", "  em_exit(0);", "}", ""])


assert RET
