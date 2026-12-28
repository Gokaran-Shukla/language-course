---
title: "The Fast Machine: C Under the Hood"
part: Part V · A Machine of Your Own
focus: ★★ Core
time: 6 h
summary: The same machine, a hundred times faster, because it's written in C. Values in 64 bits, a loop that jumps directly from instruction to instruction, a stack that is only a pointer, and how the processor guesses. How to store a program in a file, which measures bring how much - and where the limit of every interpreter lies. Project - a binary format with a verifier.
---

## 13.1 Where are we?

Fibonacci of 35 needs 30 million calls. Our machine in Python takes minutes. The same bytecode in [vm.c](https://github.com/Gokaran-Shukla/language-course/blob/main/ember/native/vm.c), 150 lines of C, takes 0.3 seconds: more than twice as fast as Python itself, which is also a stack machine in C. The reason isn't that we're cleverer than Python's authors: our language has types, so `addi` needn't ask what it's adding.

:::warn You can read this module without C
The C code is short and explained. If you know Python and the idea "a pointer is a place in memory", you can follow. To compile it yourself you need gcc or clang.
:::

## 13.2 Values

How does a machine store "any value"? Three classic ways:

- **Tag + value** (16 bytes): one word says what it is, one contains it. Lua, simple.
- **NaN boxing** (8 bytes): a floating-point number has $2^{52}$ bit patterns that all mean "not a number". Hide pointers and small ints in them. JavaScriptCore, LuaJIT.
- **Tagged pointers**: pointers end in 000 because of alignment; use the last bits: 1 = "small int". Ruby, V8, OCaml.

A **statically typed** language needs none of it: the instruction knows the type. In Ember every value has exactly 64 bits: an int, a float, or a pointer, without a mark. The function `F(p)` in the C code just reads the same bits as a double.

:::exercise NaN boxing
Write `box(v)` and `unbox(bits)` with 64-bit numbers: floats keep their own bits; an int in the range −2³¹ … 2³¹−1 becomes `0xFFFC << 48 | (its lower 32 bits)`; `None` becomes `0xFFFD << 48`; True and False `0xFFFE << 48 | 1` or `| 0`. A NaN is always stored as `0x7FF8 << 48`. The bits of a float: `struct.unpack("<Q", struct.pack("<d", x))[0]`.

```python starter
import struct

def box(v):
    return struct.unpack("<Q", struct.pack("<d", float(v)))[0]

def unbox(b):
    return struct.unpack("<d", struct.pack("<Q", b))[0]
```

```python solution
import struct

def box(v):
    if v is None: return 0xFFFD << 48
    if isinstance(v, bool): return 0xFFFE << 48 | v
    if isinstance(v, int): return 0xFFFC << 48 | (v & 0xFFFFFFFF)
    if v != v: return 0x7FF8 << 48
    return struct.unpack("<Q", struct.pack("<d", v))[0]

def unbox(b):
    tag = b >> 48
    if tag == 0xFFFC: n = b & 0xFFFFFFFF; return n - (1 << 32) if n >> 31 else n
    if tag == 0xFFFD: return None
    if tag == 0xFFFE: return bool(b & 1)
    return struct.unpack("<d", struct.pack("<Q", b))[0]
```

```python tests
for v in (0, 7, -7, 2**31 - 1, -2**31, True, False, None, 1.5, -0.0, 1e300, float("inf"), float("-inf")):
    r = unbox(box(v)); check(type(r) is type(v) and repr(r) == repr(v), repr(v))
check(unbox(box(float("nan"))) != unbox(box(float("nan"))), "NaN stays NaN")
check(all(0 <= box(v) < 1 << 64 for v in (-1, -1.0, None)), "always 64 bits")
```

**Line by line.** Real floating-point numbers never begin with the bits FFFC…FFFE: these patterns would all be NaN. So the top 16 bits are free as a tag. NaN itself is normalised to one pattern, otherwise a strange NaN from a calculation could look like an int. `v & 0xFFFFFFFF` makes the two's complement; when reading, bit 31 tells the sign.
:::

## 13.3 The loop

The simple way in C is a `switch` in a loop:

```c
for (;;) {
  Ins i = *pc++;
  switch (i.op) {
    case ADD: sp--; *sp += sp[1]; break;
    case GET: *++sp = s[i.a]; break;
    ...
```

After every instruction control returns to the *same* jump. The processor must guess where it leads; a single place with 60 targets was hard to predict for older processors. Better: let each instruction jump **itself** to the next one (**computed goto**, an extension of gcc and clang):

```c
#define NEXT  a = pc->a; goto *(pc++)->label
L_addi: sp--; *sp += sp[1]; NEXT;
L_get:  *++sp = s[a]; NEXT;
```

Now every instruction has its own jump with its own prediction: after `get2` often comes `jz_lt`, and the processor learns that. While loading, the numbers of the instructions are replaced by the addresses of the labels (**direct threading**): that saves a table lookup.

**A wrong guess** costs 15–20 cycles, more than ten simple instructions. That's why superinstructions help twice: fewer jumps and fewer guesses.

:::quiz single
Why does the C machine not check at every push whether the stack is full?
- [x] The compiler has calculated how much each function needs at most; one test at the call is enough
- [ ] The stack can't become full
- [ ] The operating system checks it
- [ ] C does it automatically
> See the first challenge question of Module 12: work that the compiler does once needn't be done a billion times.
:::

## 13.4 What brings how much?

Typical gains when building such a machine (rounded, your numbers will differ):

| Measure | Faster by |
|---|---|
| Python → C, same design | 50–100 × |
| Types known, no tests at run time | 1.5–3 × |
| Superinstructions | 1.5–2 × |
| Computed goto instead of switch | 1.0–1.3 × (small on new processors) |
| Keep `pc`, `sp` in registers (local variables) | up to 1.5 × |
| Bounds check as one unsigned comparison | few % |

The last one is a nice trick: `(uint64_t)i >= (uint64_t)len` tests `i < 0` *and* `i ≥ len` at once, because a negative number seen as unsigned is huge.

And the results ([all of them](../benchmarks.html)): Ember's machine in C needs 0.29 s for fib, Python 0.77 s, the machine-code back end 0.04 s. An interpreter spends most of its time not on calculating, but on finding out what to calculate next: 5–10 machine instructions for each useful one. This limit can only be broken by generating machine code (Module 17).

## 13.5 The program in a file

The compiler (in Python) and the machine (in C) are two programs. Between them lies a file: `EMBER001`, then numbers of globals, texts, functions, then everything one after the other. Rules for binary formats:

- Begin with a **magic word** and a **version**.
- Fix the **byte order** (little endian).
- Write lengths *before* contents: so a reader knows how much to allocate.
- Never trust: a damaged or malicious file must not crash the machine. So **verify** it.

:::exercise Numbers of variable length
Most numbers are small. **LEB128** stores 7 bits per byte; the highest bit says "more follows". Write `leb(n)` for n ≥ 0 → `bytes`, and `unleb(data, i)` → `(n, new place)`; if the data end in the middle or the number has more than 64 bits: `ValueError`.

```python starter
def leb(n):
    return bytes([n])

def unleb(data, i):
    return data[i], i + 1
```

```python solution
def leb(n):
    out = bytearray()
    while n > 127: out.append(n & 127 | 128); n >>= 7
    out.append(n)
    return bytes(out)

def unleb(data, i):
    n = shift = 0
    while True:
        if i >= len(data): raise ValueError("the data end in the middle of a number")
        b = data[i]; i += 1
        n |= (b & 127) << shift; shift += 7
        if n >> 64: raise ValueError("too large")
        if b < 128: return n, i
        if shift >= 70: raise ValueError("too long")
```

```python tests
check(leb(5) == b"\x05" and leb(127) == b"\x7f", "small numbers: one byte")
check(leb(300) == b"\xac\x02", "300 needs two")
check(all(unleb(b"xx" + leb(n) + b"y", 2) == (n, 2 + len(leb(n))) for n in (0, 1, 128, 16384, 2**32, 2**64 - 1)), "there and back")
for name, d in (("cut off", b"\x80"), ("endless", b"\x80" * 30 + b"\x01"), ("too large", b"\xff" * 9 + b"\x7f")):
    try: unleb(d, 0); check(False, name)
    except ValueError: check(True, name)
```

**Line by line.** The lowest 7 bits come first. Reading, each group is shifted by 7 more. The tests against broken data matter just as much as the normal way: a reader without a limit could be kept busy forever by a file full of `0x80`. WebAssembly (Module 18) uses this format for all its numbers.
:::

:::quiz multi
What makes an interpreter in C fast?
- [x] Instructions that do several things at once
- [x] Knowing the types in advance
- [ ] Very long functions with many comments
- [x] Predictable jumps
> The number of jumps from instruction to instruction, and their predictability, decide.
:::

## Challenge questions

1. **Why is Python slower than our machine?** Both are stack machines in C. Name three reasons, and why Python can't simply do the same.

:::answer Answer
(1) `a + b` must first look at the types: int, float, text, or a class with its own `__add__`. Newer versions specialise instructions while running (Module 19), but must still check. (2) Every number is an object on the heap with a reference counter: an addition can mean allocating memory. Ember's ints lie directly on the stack. (3) Ints of any size: no wrap-around, so overflow has to be detected. In addition names of globals and attributes can change at any time. All this *is* the flexibility for which people love Python. A design decision of the language determines its speed long before the first line of the implementation.
:::

2. **Interpreters and safety.** A web page delivers bytecode. What must a verifier check so that the machine can run it without tests?

:::answer Answer
Every instruction exists and its argument lies in range (variables, texts, functions). Every jump leads to the beginning of an instruction in the same function. At each place the stack has the same height and the same types, no matter from where one arrives, and never goes below zero. Calls get the right number and types of arguments. The last instruction can't be run past. The height doesn't exceed the stated maximum. That can be done in one or a few passes through the code. What remains for the run time are tests that depend on values: indices, division by zero, depth of recursion.
:::

## Plan your project: a binary format with a verifier

Use Ember's real compiler to get bytecode, write it to bytes, read it back, **check** it, and run it. Then attack it with random damage.

**What to build.** (1) A writer with LEB128. (2) A reader that never crashes with anything else than `ValueError`. (3) A verifier: ranges, jump targets, stack heights along all ways. (4) A test: change random bytes in 3000 copies; each must be refused, or run without damaging the machine.

**Milestones.** The original passes and runs; random damage never leads to an unexpected exception.

:::answer Full solution with line-by-line explanation
```python
import random
import ember
from ember.lower import lower
from ember.bytecode import Compiler, OPS, VM, Code
from ember.values import Panic

SRC = '''
fn gcd(a: int, b: int) -> int { var x = a; var y = b; while y != 0 { let t = x % y; x = y; y = t }; x }
var s = 0
for i in 1..40 { if gcd(i, 12) == 1 { s += i } }
print("sum of numbers without a common factor with 12:", s)
'''
core = lower(ember.check(SRC)); codes = Compiler(core).codes
small = sorted({op for c in codes for op, _ in c.code})                 # the instructions that this small format knows
print(len(codes), "functions;", "instructions used:", " ".join(small))

def leb(n):
    out = bytearray()
    while n > 127: out.append(n & 127 | 128); n >>= 7
    return bytes(out) + bytes([n])
zig = lambda n: n * 2 if n >= 0 else -n * 2 - 1                          # signed numbers: 0, -1, 1, -2 ... → 0, 1, 2, 3 ...
zag = lambda z: z // 2 if z % 2 == 0 else -(z + 1) // 2

def write(codes):
    out = b"EMBC\x01" + leb(len(codes))
    for c in codes:
        name = c.name.encode(); out += leb(len(name)) + name + leb(c.nparams) + leb(c.nslots) + leb(c.ret != None and c.ret != "-") + leb(len(c.code))
        for op, a in c.code: out += bytes([OPS.index(op)]) + leb(zig(int(a or 0)))
    return out

def read(data):
    i = 0
    def byte():
        nonlocal i
        if i >= len(data): raise ValueError("the file ends too early")
        i += 1; return data[i - 1]
    def num(most=1 << 63):
        n = shift = 0
        while True:
            b = byte(); n |= (b & 127) << shift; shift += 7
            if n > most or shift > 70: raise ValueError("number out of range")
            if b < 128: return n
    if bytes(byte() for _ in range(5)) != b"EMBC\x01": raise ValueError("not a program of version 1")
    out = []
    for _ in range(num(1000)):
        name = bytes(byte() for _ in range(num(200))).decode("utf-8", "strict"); np, ns, ret, n = num(255), num(4096), num(1), num(100000); code = []
        for _ in range(n):
            o = byte()
            if o >= len(OPS): raise ValueError(f"unknown instruction {o}")
            code.append((OPS[o], zag(num())))
        c = Code(name, np, ns, "i" if ret else "-"); c.code = code; out.append(c)
    if i != len(data): raise ValueError("superfluous bytes at the end")
    return out

GROW = {"const": 1, "get": 1, "get2": 2, "gget": 1, "set": -1, "gset": -1, "pop": -1, "inc": 0, "addc": 0, "jmp": 0, "jz": -1, "jnz": -1, "str": 1, "ret": 0, "retv": 0}
NEED = {"set": 1, "gset": 1, "pop": 1, "addc": 1, "jz": 1, "jnz": 1, "retv": 1}
for op in OPS:
    if op.startswith("jz_"): GROW[op], NEED[op] = -2, 2
    if op in ("addi", "subi", "muli", "divi", "remi", "eqi", "nei", "lti", "lei", "gti", "gei"): GROW[op], NEED[op] = -1, 2
RTS = {"str_i": (1, 1), "print": (1, 0), "concat": (2, 1)}                # name: takes, gives
from ember.bytecode import RT

def verify(codes, nstrings, nglobals):
    def bad(c, pc, why): raise ValueError(f"{c.name}, instruction {pc}: {why}")
    if not codes or codes[0].nparams: raise ValueError("no start function")
    for c in codes:
        if c.nparams > c.nslots: bad(c, 0, "more parameters than variables")
        height, work = {0: 0}, [0]
        while work:
            pc = work.pop(); h = height[pc]
            if pc >= len(c.code): bad(c, pc, "the code runs past its end")
            op, a = c.code[pc]; grow, need = GROW.get(op), NEED.get(op, 0)
            if op in ("get", "set") and not 0 <= a < c.nslots: bad(c, pc, f"variable {a} doesn't exist")
            if op == "get2" and not (0 <= a & 65535 < c.nslots and 0 <= a >> 16 < c.nslots) or op == "inc" and not a & 65535 < c.nslots: bad(c, pc, "a variable doesn't exist")
            if op in ("gget", "gset") and not 0 <= a < nglobals: bad(c, pc, "a global doesn't exist")
            if op == "str" and not 0 <= a < nstrings: bad(c, pc, "a text doesn't exist")
            if op == "call":
                if not 0 <= a < len(codes): bad(c, pc, "a function doesn't exist")
                need = codes[a].nparams; grow = (codes[a].ret == "i") - need
            if op == "rt":
                if not 0 <= a < len(RT) or RT[a] not in RTS: bad(c, pc, "forbidden runtime function")
                need, give = RTS[RT[a]]; grow = give - need
            if grow is None: bad(c, pc, f"the instruction {op} isn't allowed here")
            if op in ("ret", "retv") and (op == "retv") != (c.ret == "i"): bad(c, pc, "wrong kind of return")
            if h < need: bad(c, pc, "the stack is too low")
            nexts = [] if op in ("ret", "retv") else [a] if op == "jmp" else [a, pc + 1] if op[0] == "j" else [pc + 1]
            for n in nexts:
                if not 0 <= n <= len(c.code): bad(c, pc, "a jump leaves the function")
                if n not in height: height[n] = h + grow; work.append(n)
                elif height[n] != h + grow: bad(c, pc, "different heights of the stack")
    return codes

data = write(codes); print(len(data), "bytes")
back = verify(read(data), len(core.strings), len(core.globals)); print("identical after reading:", [c.code for c in back] == [[(o, int(a or 0)) for o, a in c.code] for c in codes])
VM(core, back).run()
rng = random.Random(5); result = {"refused by the reader": 0, "refused by the verifier": 0, "ran": 0}; reasons = {}
for _ in range(3000):
    d = bytearray(data)
    for _ in range(rng.randint(1, 3)): d[rng.randrange(len(d))] = rng.randrange(256)
    try: cs = read(bytes(d))
    except ValueError: result["refused by the reader"] += 1; continue
    try: verify(cs, len(core.strings), len(core.globals))
    except ValueError as e: result["refused by the verifier"] += 1; w = str(e).split(": ")[-1]; reasons[w] = reasons.get(w, 0) + 1; continue
    try: VM(core, cs, out=lambda s: None).run(limit=3000)
    except (Panic, TypeError): pass                                        # e.g. a division by zero, or a text used as a number
    result["ran"] += 1
print(result); print("most frequent reasons:", sorted(reasons, key=reasons.get, reverse=True)[:4])
```

**`zig`/`zag`** turn signed numbers into unsigned ones, so that −1 also needs only one byte.

**`read`** has an upper limit for every number. Otherwise a damaged length would make it reserve gigabytes: a classic security hole.

**`verify`** walks along *all* ways through the code, like a machine that knows only the height of the stack. Each place gets one height; a second way with a different height is refused. That's the same method as in Java's verifier (which also tracks types; ours doesn't: therefore a `TypeError` can still happen, when a text is taken for a number).

**The attack** (this kind of test is called *fuzzing*) is the best friend of everyone who reads files: thousands of damaged programs, and none leads to an exception that we didn't foresee.
:::
