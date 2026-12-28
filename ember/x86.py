"""Step 8b of Ember: intermediate representation -> machine instructions for x86-64, without help. Chooses instructions, assigns registers (linear
scan), and writes assembly text for the GNU assembler. MIT License."""
from __future__ import annotations

import struct

from .bytecode import ARGC
from .ir import Block, Fun, number
from .lexer import FILES
from .lower import RET, Core
from .values import raw

KEEP = ["rbx", "r12", "r13", "r14", "r15", "rbp"]                      # a called function has to leave these as they were
LOSE = ["rsi", "rdi", "r8", "r9", "r10", "r11"]                         # these may be destroyed by a call; rax, rcx and rdx are for the code generator itself
FLOATS = [f"xmm{i}" for i in range(14)]                                 # xmm14 and xmm15 likewise; no float register survives a call
ARGS = ["rdi", "rsi", "rdx", "rcx", "r8", "r9"]
CC = {"eq": "e", "ne": "ne", "lt": "l", "le": "le", "gt": "g", "ge": "ge"}
CCF = {"eq": "e", "ne": "ne", "lt": "b", "le": "be", "gt": "a", "ge": "ae"}
NOT = {"e": "ne", "ne": "e", "l": "ge", "ge": "l", "le": "g", "g": "le", "a": "be", "be": "a", "b": "ae", "ae": "b"}
CALLS = ("call", "calli", "rt", "new", "list", "f2i")
FREE = ("const", "constf", "str", "fnref")                              # made where they are needed, no register


def is_call(v): return v.op in CALLS or v.op == "math" and v.imm not in ("sqrt",)


def split_edges(f: Fun):
    """An edge from a block with two exits to a block with several entrances gets a block of its own: there's the place for the phi moves."""
    for b in f.blocks[:]:
        if len(b.succs()) == 2:
            s = b.term[2][:]
            for i, t in enumerate(s):
                if len(t.preds) > 1 and t.phis:
                    m = Block(); m.term = ("jmp", [], [t]); m.preds = [b]; t.preds[t.preds.index(b)] = m; s[i] = m; f.blocks.insert(f.blocks.index(b) + 1, m)
            b.term = (b.term[0], b.term[1], s)


def intervals(f: Fun, fused):
    """For every value the stretch [from, to] of instruction numbers in which it's needed; and the numbers of all calls."""
    live = {b: set() for b in f.blocks}; changed = True
    use = lambda v: [a for a in v.args if a.op not in FREE]
    def end(b):
        out = set()
        for s in b.succs(): out |= live[s] - set(s.phis); i = s.preds.index(b); out |= {p.args[i] for p in s.phis if p.args[i].op not in FREE}
        return out
    while changed:
        changed = False
        for b in reversed(f.blocks):
            now = end(b) | {a for a in b.term[1] if a.op not in FREE}
            for v in reversed(b.ins): now.discard(v); now.update(use(v))
            if now != live[b]: live[b] = now; changed = True
    span, calls, n = {}, [], 0
    def touch(v, at): a = span.get(v); span[v] = [at, at] if a is None else [min(a[0], at), max(a[1], at)]
    for b in f.blocks:
        first = n
        for v in b.phis: touch(v, first)
        for v in live[b]: touch(v, first)
        for v in b.ins:
            n += 2
            for a in use(v): touch(a, n + (v.op in ("new", "list")))      # a record is filled after the call that makes it
            if v.t and v.op not in FREE: touch(v, n + 1 if v.op != "param" else 0)
            if is_call(v): calls.append(n)
        n += 2
        for a in b.term[1]:
            if a.op not in FREE: touch(a, n)
            if a in fused:                                               # the comparison happens at the jump: its operands live until there
                for x in use(a): touch(x, n)
        for v in end(b): touch(v, n)
        n += 2
    return span, calls


def allocate(span, calls):
    """Linear scan (Poletto and Sarkar, 1999): walk along the intervals; if no register is free, the value that's needed longest goes to memory."""
    import bisect
    place, active, slots = {}, [], [0]
    def spill(v): place[v] = slots[0]; slots[0] += 1
    for v, (a, b) in sorted(span.items(), key=lambda x: x[1][0]):
        for o in active[:]:
            if span[o][1] < a or span[o][1] == a and a & 1: active.remove(o)
        i = bisect.bisect_left(calls, a); across = i < len(calls) and calls[i] < b                     # does a call lie inside?
        pool = [] if v.t == "f" and across else FLOATS if v.t == "f" else KEEP if across else LOSE + KEEP
        free = [r for r in pool if r not in {place[o] for o in active}]
        if free: place[v] = free[0]; active.append(v); continue
        rivals = [o for o in active if place[o] in pool]; o = max(rivals, key=lambda o: span[o][1], default=None)
        if o is not None and span[o][1] > b: place[v] = place[o]; spill(o); active.remove(o); active.append(v)
        else: spill(v)
    return place, slots[0]


def generate(core: Core, funs: dict) -> str:
    ids = {n: f"em_f{i}" for i, n in enumerate(funs)}; o = [".intel_syntax noprefix", ".text"]; floats = {}; ng = len(core.globals)
    for f in funs.values(): function(f, ids, o, floats, ng)
    o += [".globl main", "main:", "  push rbx", "  lea rdi, [rsp+8]", "  lea rsi, G[rip]", f"  mov edx, {ng + len(core.strings)}", "  call em_init"]
    for i, s in enumerate(core.strings): o += [f"  lea rdi, S{i}[rip]", f"  mov esi, {len(raw(s))}", "  call em_lit", f"  mov G[rip+{8 * (ng + i)}], rax"]
    o += [f"  call {ids['main$']}", "  xor edi, edi", "  call em_exit", ".section .rodata", ".balign 16", "SIGN: .quad 0x8000000000000000, 0"]
    o += [".globl em_files", f"em_files: .byte {', '.join(map(str, chr(10).join(f[0] for f in FILES[1:]).encode() + bytes(1)))}", ".balign 16"]
    o += [f"F{i}: .quad {b}" for b, i in floats.items()]
    o += [f"S{i}: .byte {', '.join(map(str, raw(s))) or 0}" for i, s in enumerate(core.strings)]
    return "\n".join(o + [".bss", ".balign 16", f"G: .skip {8 * (ng + len(core.strings) + 1)}", ".section .note.GNU-stack,\"\",@progbits", ""])


def function(f: Fun, ids, o, floats, ng):
    split_edges(f); number(f)
    uses = {}
    for b in f.blocks:
        for v in b.ins + b.phis:
            for a in v.args: uses[a] = uses.get(a, 0) + 1
        for a in b.term[1]: uses[a] = uses.get(a, 0) + 1
    fused = {b.term[1][0] for b in f.blocks if b.term[0] == "br" and b.term[1][0].op.partition(".")[0] in CC and uses[b.term[1][0]] == 1 and b.term[1][0] in b.ins}
    span, calls = intervals(f, fused); place, nslots = allocate(span, calls)
    saved = [r for r in KEEP if r in place.values()]; frame = 8 * nslots; name = ids[f.name]
    if (len(saved) * 8 + frame) % 16 == 0: frame += 8
    def out(s): o.append("  " + s)
    def imm(v): return v.op == "const" and -(1 << 31) <= v.imm < 1 << 31
    def where(v):
        """The operand for a value: register, memory or number."""
        if v.op == "const": return str(v.imm) if imm(v) else None
        if v.op == "constf": b = struct.unpack("<Q", struct.pack("<d", v.imm))[0]; return f"qword ptr F{floats.setdefault(b, len(floats))}[rip]"
        if v.op == "str": return f"qword ptr G[rip+{8 * (ng + v.imm)}]"
        p = place.get(v); return p if isinstance(p, str) else f"qword ptr [rsp+{8 * p}]" if p is not None else None
    def load(r, v):
        """Bring a value into a certain register."""
        if v.op == "const": out(f"xor {r32(r)}, {r32(r)}" if v.imm == 0 else f"mov {r}, {v.imm}")
        elif v.op == "fnref": out(f"lea {r}, {ids[v.imm]}[rip]")
        elif v.op == "constf" and v.imm == 0 and str(v.imm)[0] != "-": out(f"xorpd {r}, {r}")
        elif where(v) != r: out(("movapd" if v.t == "f" and str(where(v)).startswith("xmm") else "movsd" if v.t == "f" else "mov") + f" {r}, {where(v)}")
    def reg(v, spare):
        """A register that holds the value; the spare one if it lives in memory."""
        w = where(v)
        if v.op not in FREE and w and "[" not in w: return w
        load(spare, v); return spare
    def store(v, r):
        w = where(v)
        if w and w != r: out(("movapd" if v.t == "f" and w.startswith("xmm") else "movsd" if v.t == "f" else "mov") + f" {w}, {r}")
    def target(v, spare): w = where(v); return w if w and "[" not in w else spare
    def moves(ms):
        """All moves at the same time: do first what nobody waits for; a circle is opened with a spare register."""
        ms = [(d, s, t) for d, s, t in ms if d != s]
        while ms:
            for m in ms:
                if not any(x[1] == m[0] for x in ms if x is not m): break
            else:
                d, s, t = ms[0]; spare = "xmm15" if t == "f" else "rax"; out(f"{'movsd' if t == 'f' and '[' in str(s) else 'movapd' if t == 'f' else 'mov'} {spare}, {s}"); ms = [(a, spare if b == s else b, c) for a, b, c in ms]; continue
            ms.remove(m); d, s, t = m
            if not isinstance(s, str): load(d if "[" not in d else ("xmm14" if t == "f" else "rcx"), s); s = d if "[" not in d else ("xmm14" if t == "f" else "rcx")
            if d == s: continue
            if "[" in d and ("[" in s or not s[0].isalpha()): r = "xmm14" if t == "f" else "rcx"; out(f"{'movsd' if t == 'f' else 'mov'} {r}, {s}"); s = r
            out(("movapd" if t == "f" and "[" not in d + s else "movsd" if t == "f" else "mov") + f" {d}, {s}")
    def source(v): return v if v.op in FREE and v.op != "str" else where(v)
    def call(v, args, to, indirect=False):
        ms, i, x, stack = [], 0, 0, []
        for a in args:
            if a.t == "f": ms.append((f"xmm{x}", source(a), "f")); x += 1
            elif i < 6: ms.append((ARGS[i], source(a), "i")); i += 1
            else: stack.append(a)
        pad = 8 * (len(stack) + len(stack) % 2)
        for j, a in enumerate(stack): load("rax", a); out(f"mov [rsp-{pad - 8 * j}], rax")
        moves(ms)
        if pad: out(f"sub rsp, {pad}")
        out(f"call {to}" if not indirect else "call [rdi]")
        if pad: out(f"add rsp, {pad}")
        if v.t == "f": store(v, "xmm0")
        elif v.t: store(v, "rax")
    def compare(v):
        a, b = v.args; k = v.op.partition(".")
        if k[2] == "f":
            out(f"ucomisd {reg(a, 'xmm14')}, {where(b)}"); return CCF[k[0]]
        x = reg(a, "rax"); w = where(b)
        if w is None: load("rcx", b); w = "rcx"
        out(f"test {x}, {x}" if w == "0" else f"cmp {x}, {w}"); return CC[k[0]]
    o += [f"{name}:    # {f.name}"] + [f"  push {r}" for r in saved] + ([f"  sub rsp, {frame}"] if frame else [])
    cold = []
    for n, b in enumerate(f.blocks):
        nxt = f.blocks[n + 1] if n + 1 < len(f.blocks) else None
        if len(b.preds) > 1 and any(p.id >= b.id for p in b.preds): o.append(".p2align 4")
        o.append(f".L{name}_{b.id}:")
        params = [v for v in b.ins if v.op == "param"]
        if params:
            ms, i, x, above = [], 0, 0, len(saved) * 8 + frame + 8; loc = {}
            for j, k in enumerate(f.params):
                if k == "f": loc[j] = f"xmm{x}"; x += 1
                elif i < 6: loc[j] = ARGS[i]; i += 1
                else: loc[j] = f"qword ptr [rsp+{above}]"; above += 8
            moves([(where(v), loc[v.imm], v.t) for v in params if where(v)])
        for v in b.ins:
            p, _, k = v.op.partition("."); a = v.args
            if v.op in FREE or v.op == "param" or v in fused: continue
            if p in ("add", "sub", "mul", "and", "or", "xor") and k == "i":
                w = where(a[1]); t = target(v, "rax")
                if w is None: load("rcx", a[1]); w = "rcx"
                if p == "add" and "[" not in w and "[" not in str(where(a[0])) and a[0].op not in FREE and t != where(a[0]) and w != t: out(f"lea {t}, [{where(a[0])}{'+' if w[0] != '-' else ''}{w}]"); store(v, t); continue
                if p == "mul" and imm(a[1]): out(f"imul {t}, {reg(a[0], 'rax')}, {w}"); store(v, t); continue
                if w == t: out(f"mov rcx, {w}"); w = "rcx"
                load(t, a[0]); out({"mul": "imul"}.get(p, p) + f" {t}, {w}"); store(v, t)
            elif p in ("shl", "shr"):
                t = target(v, "rax")
                if imm(a[1]): load(t, a[0]); out(f"{'sal' if p == 'shl' else 'sar'} {t}, {a[1].imm & 63}")
                else: load("rcx", a[1]); load("rax", a[0]); out(f"{'sal' if p == 'shl' else 'sar'} rax, cl"); t = "rax"
                store(v, t)
            elif p in ("div", "rem") and k == "i":
                load("rax", a[0]); c = a[1].imm if a[1].op == "const" else 0
                if c > 1 and c & (c - 1) == 0:                          # a power of two: shifts; negative numbers need a correction because division cuts towards zero
                    s = c.bit_length() - 1; out("cqo"); out(f"shr rdx, {64 - s}"); out("add rax, rdx")
                    if p == "div": out(f"sar rax, {s}")
                    elif c < 1 << 31: out(f"and rax, {c - 1}"); out("sub rax, rdx")
                    else: out(f"mov rcx, {c - 1}"); out("and rax, rcx"); out("sub rax, rdx")
                    store(v, "rax"); continue
                load("rcx", a[1])
                if c in (0, -1):
                    l = f".L{name}_d{v.id}"; out("test rcx, rcx"); out(f"jz {l}z"); out("cmp rcx, -1"); out(f"je {l}m"); out("cqo"); out("idiv rcx"); o.append(f"{l}e:")
                    cold.append([f"{l}z:", f"  mov edi, {v.imm}", "  call em_divzero", f"{l}m:", "  neg rax", "  xor edx, edx", f"  jmp {l}e"])
                else: out("cqo"); out("idiv rcx")
                store(v, "rax" if p == "div" else "rdx")
            elif p in CC:
                c = compare(v)
                if k == "f" and p in ("eq", "ne"): out(f"set{c} al"); out(f"set{'np' if p == 'eq' else 'p'} cl"); out(f"{'and' if p == 'eq' else 'or'} al, cl")
                elif k == "f" and p in ("lt", "le"): out(f"set{c} al"); out("setnp cl"); out("and al, cl")
                else: out(f"set{c} al")
                t = target(v, "rax"); out(f"movzx {r32(t)}, al"); store(v, t)
            elif p in ("add", "sub", "mul", "div") and k == "f":
                t = target(v, "xmm14"); w = where(a[1])
                if w == t: out(f"movapd xmm15, {w}"); w = "xmm15"
                load(t, a[0]); out(f"{p}sd {t}, {w}"); store(v, t)
            elif p == "neg" and k == "f": t = target(v, "xmm14"); load(t, a[0]); out(f"xorpd {t}, xmmword ptr SIGN[rip]"); store(v, t)
            elif p in ("neg", "inv"): t = target(v, "rax"); load(t, a[0]); out(("neg " if p == "neg" else "not ") + t); store(v, t)
            elif p == "not": x = reg(a[0], "rax"); out(f"test {x}, {x}"); out("sete al"); t = target(v, "rax"); out(f"movzx {r32(t)}, al"); store(v, t)
            elif p == "i2f": t = target(v, "xmm14"); out(f"xorpd {t}, {t}"); out(f"cvtsi2sd {t}, {reg(a[0], 'rax')}"); store(v, t)
            elif p == "bits": t = target(v, "rax"); out(f"movq {t}, {reg(a[0], 'xmm14')}"); store(v, t)
            elif p == "unbits": t = target(v, "xmm14"); out(f"movq {t}, {reg(a[0], 'rax')}"); store(v, t)
            elif p == "math" and v.imm == "sqrt": t = target(v, "xmm14"); out(f"sqrtsd {t}, {where(a[0])}"); store(v, t)
            elif p == "math": call(v, a, v.imm + "@PLT")
            elif p == "f2i": call(v, a, "em_f2i")
            elif p in ("load", "loadx"):
                m = f"[{reg(a[0], 'rax')}+{v.imm[0]}]" if p == "load" else f"[{reg(a[0], 'rax')}+{reg(a[1], 'rcx')}*8]"
                t = target(v, "xmm14" if v.t == "f" else "rax"); out(f"{'movsd' if v.t == 'f' else 'mov'} {t}, qword ptr {m}"); store(v, t)
            elif p in ("store", "storex"):
                x = a[-1]; m = f"[{reg(a[0], 'rax')}+{v.imm[0]}]" if p == "store" else f"[{reg(a[0], 'rax')}+{reg(a[1], 'rcx')}*8]"
                out(f"{'movsd' if x.t == 'f' else 'mov'} qword ptr {m}, {str(x.imm) if imm(x) else reg(x, 'xmm14' if x.t == 'f' else 'rdx')}")
            elif p == "check":
                x = reg(a[0], "rax"); w = where(a[1]) or "rcx"; out(f"cmp {x}, {w}"); l = f".L{name}_c{v.id}"; out(f"jae {l}")
                cold.append([f"{l}:", f"  mov rax, {x}", f"  mov rsi, {w}", "  mov rdi, rax", f"  mov edx, {v.imm}", "  call em_bounds"])
            elif p == "gload": t = target(v, "xmm14" if v.t == "f" else "rax"); out(f"{'movsd' if v.t == 'f' else 'mov'} {t}, qword ptr G[rip+{8 * v.imm}]"); store(v, t)
            elif p == "gstore": x = a[0]; out(f"{'movsd' if x.t == 'f' else 'mov'} qword ptr G[rip+{8 * v.imm}], {str(x.imm) if imm(x) else reg(x, 'xmm14' if x.t == 'f' else 'rax')}")
            elif p == "call": call(v, a, ids[v.imm])
            elif p == "calli": call(v, a, "", True)
            elif p == "rt": call(v, a[:ARGC[v.imm]], "em_" + v.imm)
            elif p in ("new", "list"):
                out(f"mov edi, {len(a)}"); out(f"call em_{'new' if p == 'new' else 'list_new'}")
                if a and p == "list": out("mov rdx, [rax+16]")
                for i, x in enumerate(a): out(f"{'movsd' if x.t == 'f' else 'mov'} qword ptr [{'rax' if p == 'new' else 'rdx'}+{8 * i}], {str(x.imm) if imm(x) else reg(x, 'xmm14' if x.t == 'f' else 'rcx')}")
                store(v, "rax")
            else: raise AssertionError(v.op)
        k, a, s = b.term
        def go(t):
            i = t.preds.index(b); moves([(where(p), source(p.args[i]), p.t) for p in t.phis if where(p)])
        if k == "ret":
            if a: load("xmm0" if a[0].t == "f" else "rax", a[0])
            if frame: out(f"add rsp, {frame}")
            for r in reversed(saved): out(f"pop {r}")
            out("ret")
        elif k == "jmp":
            go(s[0])
            if s[0] is not nxt: out(f"jmp .L{name}_{s[0].id}")
        else:
            yes, no = (f".L{name}_{x.id}" for x in s); c = a[0]
            if c in fused:
                cc = compare(c)
                if c.op[-1] == "f" and cc in ("e", "ne", "b", "be"):    # "unordered" (nan) sets the flags of equal and below at once
                    out(f"jp {yes if cc == 'ne' else no}")
            else: x = reg(c, "rax"); out(f"test {x}, {x}"); cc = "ne"
            if s[0] is nxt: out(f"j{NOT[cc]} {no}")
            else:
                out(f"j{cc} {yes}")
                if s[1] is not nxt: out(f"jmp {no}")
    for c in cold: o += c


def r32(r): return {"rax": "eax", "rbx": "ebx", "rcx": "ecx", "rdx": "edx", "rsi": "esi", "rdi": "edi", "rbp": "ebp"}.get(r, r + "d")


assert RET
