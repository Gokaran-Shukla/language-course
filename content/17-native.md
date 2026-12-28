---
title: "Machine Code: x86-64"
part: Part VII · Down to the Metal
focus: ★★ Core
time: 8 h
summary: No machine in between any more - your compiler writes instructions for the processor itself. Sixteen registers, the rules for calls, how a+b becomes three bytes, and the central puzzle - hundreds of values, but few registers. Live ranges, linear scan and colouring. Project - a back end with a register allocator, and a small simulated processor on which you count what memory accesses cost.
---

## 17.1 A machine in one page

An x86-64 processor has 16 registers for whole numbers (`rax, rbx, rcx, rdx, rsi, rdi, rbp, rsp, r8 … r15`) and 16 for floats (`xmm0 … xmm15`). An access to a register costs nothing, one to memory some cycles (from the nearest cache 4–5, from main memory over 200).

```nasm
mov  rax, rdi          ; rax = rdi
add  rax, rsi          ; rax = rax + rsi          (two operands: the left one is overwritten)
imul r8, rsi, 3        ; r8 = rsi * 3
cmp  rax, 100          ; compare: sets flags
jl   .L2               ; jump if less
mov  rcx, [rbx+8*rdi]  ; load from the address rbx + 8·rdi
call f
ret
```

That's almost everything Ember uses. ARM64 (phones, Apple computers) has 31 registers and three operands, `add x0, x1, x2`, otherwise the same ideas.

See the assembly of your program in the [Studio, tab "Assembly"](../studio.html?tab=asm).

## 17.2 The contract of a call

So that your code can work together with C (our runtime!), it must follow the **calling convention** of the system. On Linux and macOS (System V):

- Arguments: `rdi, rsi, rdx, rcx, r8, r9`; floats `xmm0–7`; the rest on the stack.
- Result: `rax` or `xmm0`.
- **Callee-saved**: `rbx, rbp, r12–r15`: whoever uses them must restore them.
- **Caller-saved**: all others may be destroyed after a call. *All* xmm registers belong here.
- At a `call` the stack pointer must be divisible by 16.

The last rule is a favourite trap: everything works, until some C function uses an SSE instruction and crashes.

:::quiz single
A value is needed both before and after a call. Where does it best live meanwhile?
- [x] In a callee-saved register such as rbx, or in memory
- [ ] In rax
- [ ] In rdi
- [ ] In xmm1
> Ember's allocator therefore asks for each value: does a call lie within its life? If so, only the callee-saved registers come into question.
:::

## 17.3 From SSA to instructions

**Instruction selection**: for every SSA operation a pattern. With two-operand instructions, `v3 = v1 + v2` becomes `mov r3, r1; add r3, r2`; if v1 dies here, it can share its register with v3 and the `mov` disappears.

Some patterns that save much:

- Comparison + jump: don't compute 0 or 1 first, but `cmp; jl` directly.
- Constants that fit into 32 bits directly into the instruction.
- `xs[i]`: address calculation inside of the load: `[rbx+8*rdi+16]`.
- Division by a constant power of two by shifts (with a correction for negative numbers; look at `x / 2` in the Studio).

**Moves in parallel.** At calls and phis several values must change places at once: `rdi ← rsi, rsi ← rdi`. A small puzzle:

:::exercise Parallel moves
Write `sequence(moves, spare)`: `moves` is a dictionary target → source, all meant at the same time. Returns a list of `(target, source)` that has the same effect one after the other. The register `spare` is free for cycles. No unnecessary moves (`a ← a`).

```python starter
def sequence(moves, spare):
    return list(moves.items())
```

```python solution
def sequence(moves, spare):
    todo = {t: s for t, s in moves.items() if t != s}
    out = []
    while todo:
        ready = [t for t in todo if t not in todo.values()]        # nobody still needs the old value of t
        if ready:
            t = ready[0]; out.append((t, todo.pop(t)))
        else:                                                      # only cycles are left: save one value
            t = next(iter(todo)); out.append((spare, t))
            todo = {a: spare if s == t else s for a, s in todo.items()}
    return out
```

```python tests
def effect(seq, regs):
    r = {x: x for x in regs}
    for t, s in seq: r[t] = r[s]
    return r
def ok(moves, name, most):
    regs = set(moves) | set(moves.values()) | {"tmp"}; seq = sequence(dict(moves), "tmp"); r = effect(seq, regs)
    check(all(r[t] == s for t, s in moves.items()) and all(r[x] == x for x in regs if x not in moves and x != "tmp") and len(seq) <= most, name)
ok({"a": "b", "b": "c"}, "a chain: the right order is enough", 2)
ok({"a": "b", "b": "a"}, "a swap needs the spare register", 3)
ok({"a": "b", "b": "c", "c": "a", "d": "a"}, "a circle of three with a branch", 5)
ok({"a": "a", "b": "a"}, "nothing to do for a", 1)
ok({"a": "b", "b": "a", "c": "d", "d": "c"}, "two swaps", 6)
```

**Line by line.** A target may be overwritten as soon as nobody needs it as a source any more. If there's no such target, every remaining one lies on a cycle: save one value in the spare register, let its readers read from there, and the cycle is broken. The same function serves calls, phis and returns in Ember's back end.
:::

## 17.4 Register allocation

SSA produces hundreds of values. Which one goes into which register? Two values may share a register if they're never alive at the same time.

**Liveness**: a value lives from its definition to its last use. In loops it goes around: what's needed in the next round lives through the whole loop. It's computed backwards, as a fixed point over the blocks.

**Two methods:**

- **Colouring** (Chaitin, 1981): a graph with an edge between any two values that live at the same time; colour it with 14 colours. Good results, slow.
- **Linear scan** (Poletto and Sarkar, 1999): each value has *one* interval; walk from left to right; if none is free, one goes to memory (**spill**): the one that's needed longest. 20 lines, fast; for JIT compilers and for Ember.

:::exercise Linear scan
`intervals` maps names to `(start, end)`; k registers. Two intervals may share a register if one ends before or exactly when the other begins. Write `scan(intervals, k)`: returns a dictionary name → register number 0…k−1, or `None` for spilled. Always take the lowest free register; if none is free, spill the one (among the active ones and the new one) with the latest end; if it's an active one, the new value inherits its register. Order: by start, then by name.

```python starter
def scan(intervals, k):
    return {n: i % k for i, n in enumerate(intervals)}
```

```python solution
def scan(intervals, k):
    place, active = {}, []
    for n in sorted(intervals, key=lambda n: (intervals[n][0], n)):
        a, b = intervals[n]
        active = [m for m in active if intervals[m][1] > a]
        free = set(range(k)) - {place[m] for m in active}
        if free: place[n] = min(free); active.append(n); continue
        longest = max(active, key=lambda m: intervals[m][1], default=None)
        if longest is not None and intervals[longest][1] > b:
            place[n] = place[longest]; place[longest] = None
            active.remove(longest); active.append(n)
        else: place[n] = None
    return place
```

```python tests
iv = {"a": (0, 9), "b": (1, 3), "c": (2, 4), "d": (3, 6), "e": (4, 8)}
check(scan(iv, 3) == {"a": 0, "b": 1, "c": 2, "d": 1, "e": 2}, "three registers are enough for five values")
r = scan(iv, 2)
check(r["a"] is None and r["b"] == 1 and r["c"] == 0, "with two, a (needed longest) goes to memory")
def valid(iv, r): return all(r[x] is None or r[x] != r[y] or iv[x][1] <= iv[y][0] or iv[y][1] <= iv[x][0] for x in iv for y in iv if x != y)
import random; g = random.Random(1); ok = True
for _ in range(200):
    iv = {i: (s := g.randint(0, 50), s + g.randint(1, 20)) for i in range(20)}; ok &= valid(iv, scan(iv, 4))
check(ok, "200 random cases: never two living values in one register")
check(scan({"x": (0, 5)}, 0) == {"x": None}, "no registers at all")
```

**Line by line.** `active` holds the living values in registers. The heuristic "the latest end goes" frees a register for the longest time. Exactly like in Ember's `allocate`, except that there two classes of registers (with and without calls in between) and floats are distinguished.
:::

## 17.5 From text to bytes

Ember writes assembly *text* and lets the system's assembler do the rest. What does it do? `add rax, rsi` becomes `48 01 F0`:

- `48`: prefix "64 bits" (with extra bits for r8–r15)
- `01`: "add register to register"
- `F0`: binary `11 110 000`: both registers; 110 = rsi, 000 = rax

An assembler of your own for thirty instructions has about 150 lines. A JIT (Module 19) needs one, because it writes directly into memory.

## 17.6 How good is it?

On eight tests ([Benchmarks](../benchmarks.html)) Ember's own back end is between "equal to C" and three to four times slower; Ember through the C compiler is mostly at C's level. What does gcc do better? Vector instructions, better scheduling, tail calls, finer allocation (splitting intervals), ten thousand patterns. For 280 lines of Python, ours is quite respectable.

:::quiz multi
What's true?
- [x] A spilled value costs a memory access at each use
- [x] Shorter lives of values make allocation easier
- [ ] The processor renames registers, therefore allocation doesn't matter
- [x] Inlining makes calls disappear, so that more registers are usable
> Processors do rename registers internally (about 200–500 physical ones), but the program can only *name* sixteen.
:::

## Challenge questions

1. **Bounds checks in machine code.** What does `xs[i]` cost with its check, and why is it less than one fears?

:::answer Answer
`cmp i, [xs+len]; jae panic; mov r, [data+8*i]`: two additional instructions (often joined into one internally), of which the comparison may need a load of the length. The jump is practically never taken, so it's predicted perfectly; a modern processor executes 4–8 instructions per cycle and does the check beside the actual work. Typical cost: 0–10 %. The larger damage is indirect: checks prevent vectorisation, because every single access could stop. That's why removing them in simple loops (Module 16) is worth it. Ember uses one unsigned comparison for "negative" and "too large".
:::

2. **Colouring is hard, but.** Deciding whether a graph can be coloured with k colours is NP-complete. Why can one nevertheless allocate optimally in SSA form without spilling in polynomial time?

:::answer Answer
In SSA the lives of the values are subtrees of the dominator tree. Graphs of intersecting subtrees are *chordal*: they have no long cycles without a shortcut. For chordal graphs a greedy colouring in the right order (along the dominator tree) is optimal, and the number of colours equals the greatest number of values living at the same time (Hack, Brisk and others, 2005). So one can first spill until at most k live at each place, then colour. The hardness hides in the other questions: *which* values to spill, and how to avoid the copies for the phis.
:::

## Plan your project: a back end with a simulated processor

Generate x86-like instructions from a small SSA-like code, allocate registers, and run them on a simulated CPU that counts cycles. How much does each register gain?

**What to build.** (1) Straight code with loops as input (three-address code). (2) Liveness by a fixed point. (3) Linear scan with k registers. (4) Code generation with spills, two-operand form, joined comparisons. (5) A simulator: register 1 cycle, memory 4. (6) Compare k = 2 … 10.

**Milestones.** The results are right for every k; the curve of cycles falls and becomes flat; the real x86 encoding of some instructions agrees with the assembler.

:::answer Full solution with line-by-line explanation
```python
import random

# three-address code: (op, target, a, b); jumps ("if<", None, a, b, label), ("goto", None, label), ("label", None, name), ("ret", None, a)
POLY = """n x | s=0 i=0 c1=3 c2=5 c3=7 c4=11 c5=13 : top ;  t=i*x ; u=t+c1 ; v=u*t ; w=v+c2 ; q=w*c3 ; r=q-u ; z=r+c4 ; y=z*c5 ; s=s+y ; i=i+1 ; if i<n top ; ret s"""
FIBO = """n | a=0 b=1 i=0 : top ; t=a+b ; a=b+0 ; b=t+0 ; i=i+1 ; if i<n top ; ret a"""

def parse(text):
    params, rest = text.split("|"); code = []; val = lambda w: int(w) if w.lstrip("-").isdigit() else w
    head, body = rest.split(":")
    for w in head.split(): t, v = w.split("="); code.append(("mov", t, int(v)))
    for s in body.split(";"):
        w = s.split()
        if w[0] == "if": a, b = w[1].split("<"); code.append(("if<", None, val(a), val(b), w[2]))
        elif w[0] == "ret": code.append(("ret", None, val(w[1])))
        elif "=" not in w[0]: code.append(("label", None, w[0]))
        else:
            t, e = w[0].split("="); op = next(c for c in "+-*" if c in e); a, b = e.split(op); code.append((op, t, val(a), val(b)))
    return params.split(), code

uses = lambda s: [x for x in s[2:4] if isinstance(x, str)] if s[0] in ("+", "-", "*", "if<", "ret", "mov") else []

def liveness(params, code):
    where = {s[2]: i for i, s in enumerate(code) if s[0] == "label"}; live = [set() for _ in range(len(code) + 1)]; again = True
    while again:                                                    # backwards until nothing changes
        again = False
        for i in range(len(code) - 1, -1, -1):
            s = code[i]; out = set() if s[0] == "ret" else set(live[i + 1])
            if s[0] == "if<": out |= live[where[s[4]]]
            now = (out - {s[1]}) | set(uses(s))
            if now != live[i]: live[i] = now; again = True
    span = {}
    def touch(v, at): a, b = span.get(v, (at, at)); span[v] = (min(a, at), max(b, at))
    for p in params: touch(p, -1)
    for i, s in enumerate(code):
        for v in live[i]: touch(v, 2 * i)
        if s[1]: touch(s[1], 2 * i + 1)
    return span, max(map(len, live))

def allocate(span, regs):
    place, active, slots = {}, [], 0
    for v, (a, b) in sorted(span.items(), key=lambda x: (x[1][0], x[0])):
        active = [o for o in active if span[o][1] >= a]; free = [r for r in regs if r not in {place[o] for o in active}]
        if free: place[v] = free[0]; active.append(v); continue
        o = max(active, key=lambda o: span[o][1], default=None)
        if o is not None and span[o][1] > b: place[v] = place[o]; place[o] = f"[rsp+{8 * slots}]"; active.remove(o); active.append(v)
        else: place[v] = f"[rsp+{8 * slots}]"
        slots += 1
    return place, slots

REGS = ["rcx", "rsi", "rdi", "r8", "r9", "r10", "r11", "rbx", "r12", "r13", "r14", "r15"]             # rax and rdx stay free as helpers

def generate(params, code, k):
    span, pressure = liveness(params, code); place, slots = allocate(span, REGS[:k]); out = []
    at = lambda x: str(x) if isinstance(x, int) else place[x]; mem = lambda p: p[0] == "["
    def mov(t, s):
        if t == s: return
        if mem(t) and mem(s): out.append(("mov", "rax", s)); s = "rax"                                # never two memory operands
        out.append(("mov", t, s))
    for i, p in enumerate(params): mov(at(p), f"[arg+{8 * i}]")
    names = {"+": "add", "-": "sub", "*": "imul"}
    for s in code:
        op, t = s[0], s[1]
        if op == "mov": mov(at(t), at(s[2]))
        elif op in names:
            a, b, d = at(s[2]), at(s[3]), at(t)
            if op in "+*" and b == d: a, b = b, a                                                     # x = y + x: take x on the left
            work = "rax" if mem(d) and (op == "*" or mem(b)) or b == d else d
            if work == "rax" or a != d: mov(work, a)
            out.append((names[op], work, b)); mov(d, work)
        elif op == "if<":
            a, b = at(s[2]), at(s[3])
            if mem(a) and mem(b) or a.lstrip("-").isdigit(): out.append(("mov", "rax", a)); a = "rax"
            out += [("cmp", a, b), ("jl", s[4])]
        elif op == "label": out.append(("label", s[2]))
        else: mov("rax", at(s[2])); out.append(("ret",))
    return out, sum(mem(p) for p in place.values()), pressure

def cpu(asm, args):
    r, m = {}, {f"[arg+{8 * i}]": a for i, a in enumerate(args)}; labels = {s[1]: i for i, s in enumerate(asm) if s[0] == "label"}; pc = cycles = memory = 0; flag = False
    def get(x): return int(x) if x.lstrip("-").isdigit() else (m if x[0] == "[" else r)[x]
    wrap = lambda n: (n + 2**63) % 2**64 - 2**63
    while True:
        op, *a = asm[pc]; pc += 1
        if op == "label": continue
        n = sum(x[0] == "[" for x in a); memory += n; cycles += (3 if op == "imul" else 1) + 4 * n
        if op == "ret": return r["rax"], cycles, memory
        if op == "jl": pc = labels[a[0]] if flag else pc; continue
        x = get(a[1])
        if op == "cmp": flag = get(a[0]) < x; continue
        v = x if op == "mov" else wrap({"add": lambda p: p + x, "sub": lambda p: p - x, "imul": lambda p: p * x}[op](get(a[0])))
        (m if a[0][0] == "[" else r)[a[0]] = v

def direct(params, code, args):
    e = dict(zip(params, args)); where = {s[2]: i for i, s in enumerate(code) if s[0] == "label"}; pc = 0; g = lambda x: x if isinstance(x, int) else e[x]; wrap = lambda n: (n + 2**63) % 2**64 - 2**63
    while True:
        s = code[pc]; pc += 1
        if s[0] == "mov": e[s[1]] = g(s[2])
        elif s[0] == "if<": pc = where[s[4]] if g(s[2]) < g(s[3]) else pc
        elif s[0] == "ret": return g(s[2])
        elif s[0] != "label": a, b = g(s[2]), g(s[3]); e[s[1]] = wrap(a + b if s[0] == "+" else a - b if s[0] == "-" else a * b)

p, c = parse(FIBO); asm, _, _ = generate(p, c, 8)
print("fibonacci:", "; ".join(" ".join([s[0], ", ".join(s[1:])]) for s in asm)); print("fib(50) =", cpu(asm, [50])[0])
p, c = parse(POLY); want = direct(p, c, [100, 3])
print("\nregisters  in memory  memory accesses   cycles"); 
for k in range(1, 12):
    asm, spilled, pressure = generate(p, c, k); v, cy, mem = cpu(asm, [100, 3]); assert v == want
    print(f"{k:9d}{spilled:11d}{mem:17d}{cy:9d}  " + "#" * (cy // 150))
print("most values alive at the same time:", pressure)

NUM = {r: i for i, r in enumerate("rax rcx rdx rbx rsp rbp rsi rdi r8 r9 r10 r11 r12 r13 r14 r15".split())}
def encode(op, a, b):
    """register, register for 64 bits: prefix REX.W with the high bits, the instruction, and the byte ModRM = 11 bbb aaa"""
    if op == "imul": a, b = b, a                                                                       # imul has its target in the other field
    code = {"mov": b"\x89", "add": b"\x01", "sub": b"\x29", "cmp": b"\x39", "imul": b"\x0f\xaf"}[op]
    return bytes([0x48 | (NUM[b] >> 3) << 2 | NUM[a] >> 3]) + code + bytes([0xC0 | (NUM[b] & 7) << 3 | NUM[a] & 7])
for i in (("add", "rax", "rsi"), ("mov", "r8", "rdi"), ("imul", "rcx", "r9"), ("cmp", "rdi", "r15")): print(f"{i[0]:5s}{i[1]}, {i[2]:4s}", encode(*i).hex(" "))
```

**`liveness`** goes backwards: "alive before the instruction" = "alive after it, without the target, plus the operands". At the conditional jump both successors count. Because of the loop it's repeated until nothing changes. The odd numbers (`2 * i + 1`) for targets let a value begin just *after* the operands are read: so `x = x + y` can stay in the same register.

**`allocate`** is the scan from the exercise, with places in memory.

**`generate`** knows the rules of the machine: the target is overwritten; never two memory operands; `imul` can't have a memory target. `x = y + x` is turned around; for `x = y - x` the helper register `rax` is used.

**The table.** With one register almost every operand comes from memory; with each further one the cycles fall, and at the maximum number of simultaneously living values the curve becomes flat. Sixteen registers are a good compromise: more would need longer instructions.

**`encode`** is the beginning of an assembler of your own. Compare: `48 01 f0` is what every disassembler shows for `add rax, rsi`.
:::
