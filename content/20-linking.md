---
title: "Linking, Files and Talking to C"
part: Part VII · Down to the Metal
focus: ★ Going deeper
time: 5 h
summary: What's between "the compiler has finished" and "the program runs"? Object files with holes, a linker that fills them, an executable file that you can write by hand in 170 bytes, a loader, dynamic libraries. And the bridge that makes a new language useful from the first day - calling C functions. Project - an assembler, a linker and an ELF file, all from scratch.
---

## 20.1 The last metres

```text
program.em → program.s → program.o ─┐
                                    ├─ linker → program → loader → running process
             runtime.c → runtime.o ─┘
                         libc.so  ──────────────────────↗ (only at the start)
```

An **object file** contains machine code with holes. `call em_print` can't be finished, because the compiler doesn't know where `em_print` will be. So it writes zeros and an entry: "at byte 17, put in the distance to em_print". Such an entry is called a **relocation**.

The **linker** collects all pieces, gives each a place, and fills the holes. "undefined reference to …" is its message when a name isn't found anywhere.

:::quiz single
Why are jumps and calls on x86-64 mostly stored as a *distance* and not as an absolute address?
- [x] Then the whole program can be loaded at any address without changing anything
- [ ] Distances are more exact
- [ ] Absolute addresses are forbidden
- [ ] For the garbage collector
> "Position-independent code": the system loads programs at random addresses (ASLR), which makes attacks harder.
:::

## 20.2 Fill the holes

A `call` is the byte `E8` and 4 bytes of distance, counted from the *end* of the instruction: `target − (place + 4)`, where place is the address of the 4 bytes.

:::exercise A mini linker
Object files are dictionaries: `code` (bytes), `symbols` (name → offset), `relocations` (list of `(offset, name)`: there go 4 bytes, little endian, signed, relative as above). Write `link(objects, base)`: joins the codes in order, each aligned to 16 bytes (filled with `0x90`), returns `(code, addresses)` with absolute addresses of all symbols. Doubly defined or missing names: `ValueError` with the name in the text.

```python starter
def link(objects, base):
    code = b"".join(o["code"] for o in objects)
    return code, {}
```

```python solution
import struct

def link(objects, base):
    code, starts, where = bytearray(), [], {}
    for o in objects:                                             # pass 1: give places
        while len(code) % 16: code.append(0x90)
        starts.append(len(code)); code += o["code"]
        for name, off in o["symbols"].items():
            if name in where: raise ValueError(f"{name} is defined twice")
            where[name] = base + starts[-1] + off
    for o, s in zip(objects, starts):                             # pass 2: fill the holes
        for off, name in o["relocations"]:
            if name not in where: raise ValueError(f"undefined reference to {name}")
            at = s + off
            struct.pack_into("<i", code, at, where[name] - (base + at + 4))
    return bytes(code), where
```

```python tests
a = {"code": b"\xe8\0\0\0\0\xc3", "symbols": {"main": 0}, "relocations": [(1, "f")]}
b = {"code": b"\x90\x90\xe8\0\0\0\0\xc3", "symbols": {"f": 2}, "relocations": [(3, "main")]}
code, at = link([a, b], 0x1000)
check(at == {"main": 0x1000, "f": 0x1012}, "places, aligned to 16")
check(len(code) == 24 and code[6:16] == b"\x90" * 10, "filled with nop")
check(code[1:5] == (0x12 - 5).to_bytes(4, "little"), "forward")
check(int.from_bytes(code[19:23], "little", signed=True) == -(16 + 3 + 4), "backwards: a negative distance")
for objs, name in (([a], "f"), ([a, b, a], "main")):
    try: link(objs, 0); check(False, name)
    except ValueError as e: check(name in str(e), str(e))
```

**Line by line.** Two passes, because a call can point forward: only when all places are known can the holes be filled. The distance doesn't depend on `base`: that's position independence. Real linkers know dozens of kinds of relocations, throw away unused functions, and merge equal texts; the skeleton stays the same.
:::

## 20.3 The executable file

On Linux it's called **ELF**. The minimum: a header of 64 bytes ("this is a program for x86-64, start at address …") and one **program header** of 56 bytes ("load the bytes 0 … n of the file to the address 0x400000, readable and executable"). Then the code. Windows (PE) and macOS (Mach-O) have the same ideas in other clothes.

Without the C library the program talks directly to the kernel, with **system calls**: number in `rax`, arguments in `rdi, rsi, rdx`, then the instruction `syscall`. On Linux x86-64: 1 = write, 60 = exit.

## 20.4 The bridge to C

A new language has no libraries. But C has fifty years of them: graphics, databases, linear algebra. An **FFI** (*foreign function interface*) makes them usable at once:

```text
extern "sqlite3" fn sqlite3_open(path: cstr, db: ptr) -> int
```

What the compiler has to do:

- Follow the **calling convention** exactly (Module 17).
- Convert **values**: Ember's text knows its length, C's ends with a zero byte. (What if there's a zero in the middle?)
- **Layout** of records as in C: fields aligned, with gaps.
- **Garbage collection**: C holds a pointer to an object; the collector doesn't know it and frees or moves it. Pin objects, or copy.
- **Callbacks**: C calls an Ember function: the wrapper has to set up everything that Ember expects.

Python offers this in its library: `ctypes`. Many great libraries (NumPy, SQLite) are used that way.

:::exercise Records as in C
C places each field at the next address divisible by its size; the whole is divisible by its largest alignment. Write `layout(fields)`: `fields` is a list of `(name, size)` with sizes 1, 2, 4, 8; returns `(offsets, total size)`. And `best(fields)`: an order with the smallest total size.

```python starter
def layout(fields):
    out, at = {}, 0
    for name, size in fields: out[name] = at; at += size
    return out, at

def best(fields):
    return fields
```

```python solution
def layout(fields):
    up = lambda n, a: (n + a - 1) // a * a
    out, at = {}, 0
    for name, size in fields: at = up(at, size); out[name] = at; at += size
    return out, up(at, max((s for _, s in fields), default=1))

def best(fields):
    return sorted(fields, key=lambda f: -f[1])
```

```python tests
f = [("flag", 1), ("value", 8), ("kind", 1), ("count", 4)]
check(layout(f) == ({"flag": 0, "value": 8, "kind": 16, "count": 20}, 24), "24 bytes for 14 bytes of data")
check(layout(best(f))[1] == 16, "well ordered: 16")
check(layout([]) == ({}, 0), "an empty record")
import struct
check(layout([("a", 2), ("b", 4), ("c", 2)])[1] == struct.calcsize("@hih0i") == 12, "agrees with the C compiler")
```

**Line by line.** `up` rounds up to a multiple. The end is rounded too, so that in an array the next record is aligned again. Sorting by decreasing size leaves no gaps inside, since every size is a multiple of the following ones. Rust reorders fields by itself; C must not.
:::

## 20.5 Dynamic libraries

`libc.so` exists once in memory for all programs. At the start the **loader** finds the libraries, and calls to them go through a table (GOT/PLT) that it fills. Advantage: small programs, security updates for all at once. Disadvantage: "works on my machine": the right version must be there. Go and Rust therefore put (almost) everything into one file.

Ember programs contain the runtime statically and use the system's libc.

:::quiz multi
What does the linker do?
- [x] Give each function its address
- [x] Fill in the distances of the calls
- [ ] Check types across files
- [x] Report names that are defined nowhere
> Types aren't its business: C object files know only names. That's why C++ encodes the types *into* the names ("name mangling").
:::

## Challenge questions

1. **Link-time optimisation.** Why can a linker optimise what the compiler couldn't?

:::answer Answer
It's the first to see the *whole* program: which functions are never called, which are called only once, from another file (inline!), which parameters are always the same constant. For that the object files must contain not only machine code but the intermediate code (LLVM's "bitcode"); the linker then calls the optimiser once more. Gains of 5–15 % are typical, at the price of long and memory-hungry final steps; "ThinLTO" uses summaries of each module and works in parallel. Ember always compiles everything at once, with the prelude: "whole-program compilation" gives this for free, as long as programs are small.
:::

2. **How does the debugger know the lines?** A program was compiled to machine code; it crashes at address 0x4011f2. Where does the debugger get "line 17, x = 3" from?

:::answer Answer
From an additional table in the file, in the format DWARF: a compact program that yields a list "address → file, line, column", and descriptions of the variables: "from 0x4011d0 to 0x4011e8 x lies in rbx, then at rsp+16", with types and layout. The compiler must keep this knowledge through all passes; after strong optimisation gaps remain ("optimized out"). In assembly text it's easy to begin with: write `.file 1 "program.em"` and `.loc 1 17` in front of the instructions, and the assembler builds the table of lines. For Ember's x86 back end that would be an evening's work, and gdb would show Ember lines.
:::

## Plan your project: from text to an ELF file

An assembler for a dozen instructions, a linker, and a writer for executables. The result is a real Linux program without any other tool.

**What to build.** (1) An assembler: labels, `mov`, `add`, `sub`, `cmp`, jumps, `call`, `ret`, `syscall`, `lea` for data. (2) Object files with relocations for names from other files. (3) The linker from the exercise. (4) The ELF writer. (5) A small processor simulator, so that one can check the result in the browser too.

**Milestones.** Two files together print the squares of 1 to 5; the file is under 400 bytes; on a Linux computer it really runs.

:::answer Full solution with line-by-line explanation
```python
import os, platform, struct, subprocess, sys, tempfile

R = {r: i for i, r in enumerate("rax rcx rdx rbx rsp rbp rsi rdi r8 r9 r10 r11 r12 r13 r14 r15".split())}
JUMPS = {"je": 0x84, "jne": 0x85, "jl": 0x8C, "jge": 0x8D, "jg": 0x8F, "jle": 0x8E}
rex = lambda reg, rm: bytes([0x48 | (reg >> 3) << 2 | rm >> 3])
modrm = lambda mod, reg, rm: bytes([mod << 6 | (reg & 7) << 3 | rm & 7])

def assemble(src):
    """Text → object file. Every name that isn't defined here becomes a relocation."""
    code, symbols, relocs = bytearray(), {}, []
    def hole(name): relocs.append((len(code), name)); code.extend(b"\0\0\0\0")
    for line in src.split("\n"):
        line = line.split(";")[0].strip()
        if not line: continue
        if line.endswith(":"): symbols[line[:-1]] = len(code); continue
        op, _, rest = line.partition(" "); a = [x.strip() for x in rest.split(",")] if op != ".text" else [rest.strip()]
        num = lambda x: int(x) if x.lstrip("-").isdigit() else None
        if op == ".text": code += eval(a[0]).encode()                                 # a text as bytes
        elif op == "ret": code += b"\xc3"
        elif op == "syscall": code += b"\x0f\x05"
        elif op == "call": code += b"\xe8"; hole(a[0])
        elif op == "jmp": code += b"\xe9"; hole(a[0])
        elif op in JUMPS: code += bytes([0x0F, JUMPS[op]]); hole(a[0])
        elif op == "push": code += (b"\x41" if R[a[0]] > 7 else b"") + bytes([0x50 | R[a[0]] & 7])
        elif op == "pop": code += (b"\x41" if R[a[0]] > 7 else b"") + bytes([0x58 | R[a[0]] & 7])
        elif op == "lea": code += rex(R[a[0]], 0) + b"\x8d" + modrm(0, R[a[0]], 5); hole(a[1])          # the address of a name, relative to rip
        elif op == "store": code += (bytes([0x40 | (R[a[1]] >> 3) << 2 | R[a[0]] >> 3])) + b"\x88" + modrm(0, R[a[1]], R[a[0]])       # one byte to [a]; a must not be rsp, rbp, r12, r13
        elif op == "div": code += rex(0, R[a[0]]) + b"\xf7" + modrm(3, 6, R[a[0]])      # rdx:rax / a → rax, rest rdx
        elif op == "imul": code += rex(R[a[0]], R[a[1]]) + b"\x0f\xaf" + modrm(3, R[a[0]], R[a[1]])
        elif num(a[1]) is not None:
            k = {"add": 0, "sub": 5, "cmp": 7}.get(op); r = R[a[0]]
            code += rex(0, r) + (b"\xc7" + modrm(3, 0, r) if op == "mov" else b"\x81" + modrm(3, k, r)) + struct.pack("<i", num(a[1]))
        else: code += rex(R[a[1]], R[a[0]]) + {"mov": b"\x89", "add": b"\x01", "sub": b"\x29", "cmp": b"\x39"}[op] + modrm(3, R[a[1]], R[a[0]])
    return {"code": bytes(code), "symbols": symbols, "relocations": relocs}

def link(objects, base):
    code, starts, where, local = bytearray(), [], {}, []
    for o in objects:
        while len(code) % 16: code.append(0x90)
        starts.append(len(code)); code += o["code"]; mine = {}
        for name, off in o["symbols"].items():
            if name[0] == ".": mine[name] = base + starts[-1] + off; continue          # .names are private to their file
            if name in where: raise ValueError(f"{name} is defined twice")
            where[name] = base + starts[-1] + off
        local.append(mine)
    for o, s, mine in zip(objects, starts, local):
        for off, name in o["relocations"]:
            to = mine.get(name, where.get(name))
            if to is None: raise ValueError(f"undefined reference to {name}")
            struct.pack_into("<i", code, s + off, to - (base + s + off + 4))
    return bytes(code), where

def elf(code, entry, base=0x400000):
    n = 64 + 56 + len(code)
    head = b"\x7fELF" + bytes([2, 1, 1]) + bytes(9) + struct.pack("<HHIQQQIHHHHHH", 2, 62, 1, entry, 64, 0, 0, 64, 56, 1, 0, 0, 0)     # 64 bit, little endian; type: program; machine: x86-64
    return head + struct.pack("<IIQQQQQQ", 1, 7, 0, base, base, n, n, 0x1000) + code                    # load everything; readable, writable, executable (for simplicity)

MAIN = """
_start:
  mov rbx, 1
.loop:
  mov rdi, rbx
  imul rdi, rbx
  call print_number
  add rbx, 1
  cmp rbx, 5
  jle .loop
  mov rax, 60          ; exit(0)
  mov rdi, 0
  syscall
"""
PRINT = """
print_number:          ; rdi as decimal digits and a line end, built from the back
  lea rsi, buffer
  add rsi, 23
  mov rcx, 10
  store rsi, rcx       ; the byte 10 is the line end
  mov rax, rdi
  mov r8, 1
.next:
  mov rdx, 0
  div rcx
  add rdx, 48          ; digit → character
  sub rsi, 1
  store rsi, rdx
  add r8, 1
  cmp rax, 0
  jne .next
  mov rdx, r8          ; write(1, rsi, length)
  mov rax, 1
  mov rdi, 1
  syscall
  ret
buffer:
  .text "........................"
"""

def simulate(file):
    """A tiny x86-64 processor: decodes exactly the bytes that the assembler can write."""
    base = 0x400000; mem = bytearray(file) + bytes(4096); top = len(mem) + base; r = [0] * 16; r[4] = top - 8; ip = struct.unpack_from("<Q", file, 24)[0]; out = b""; diff = steps = 0
    i32 = lambda a: struct.unpack_from("<i", mem, a - base)[0]; M = 2**64; s64 = lambda v: (v + 2**63) % M - 2**63
    while True:
        steps += 1; b = mem[ip - base]; w = 0
        if 0x40 <= b < 0x50: w = b; ip += 1; b = mem[ip - base]
        ip += 1; mr = mem[ip - base]; reg, rm = mr >> 3 & 7 | (w & 4) << 1, mr & 7 | (w & 1) << 3
        if b == 0xC3: ip = struct.unpack_from("<Q", mem, r[4] - base)[0]; r[4] += 8
        elif b == 0xE8: ip += 4; r[4] -= 8; struct.pack_into("<Q", mem, r[4] - base, ip); ip += i32(ip - 4)
        elif b == 0xE9: ip += 4 + i32(ip)
        elif b == 0x0F and mr == 0x05:
            ip += 1
            if r[0] == 60: return out, r[7], steps
            out += bytes(mem[r[6] - base:r[6] - base + r[2]])
        elif b == 0x0F and mr == 0xAF: m2 = mem[ip + 1 - base]; ip += 2; a, c = m2 >> 3 & 7 | (w & 4) << 1, m2 & 7 | (w & 1) << 3; r[a] = r[a] * r[c] % M
        elif b == 0x0F: ip += 5; go = {0x84: diff == 0, 0x85: diff != 0, 0x8C: diff < 0, 0x8D: diff >= 0, 0x8F: diff > 0, 0x8E: diff <= 0}[mr]; ip += i32(ip - 4) if go else 0
        elif b == 0x8D: ip += 5; r[reg] = ip + i32(ip - 4)
        elif b == 0x88: ip += 1; mem[r[rm] - base] = r[reg] & 255
        elif b == 0xF7: ip += 1; r[0], r[2] = divmod(r[2] * M + r[0], r[rm])
        elif b == 0xC7: ip += 5; r[rm] = i32(ip - 4) % M
        elif b in (0x81, 0x89, 0x01, 0x29, 0x39):
            if b == 0x81: ip += 5; x = i32(ip - 4); k = reg & 7
            else: ip += 1; x = s64(r[reg]); k = {0x89: 9, 0x01: 0, 0x29: 5, 0x39: 7}[b]
            if k == 7: diff = s64(r[rm]) - x
            else: r[rm] = (x if k == 9 else r[rm] + x if k == 0 else r[rm] - x) % M
        else: raise AssertionError(f"unknown byte {b:x} at {ip:x}")

objs = [assemble(MAIN), assemble(PRINT)]
for n, o in zip(("main", "print"), objs): print(f"{n}.o: {len(o['code'])} bytes, defines {[s for s in o['symbols'] if s[0] != '.']}, needs {sorted({x for _, x in o['relocations'] if x not in o['symbols']})}")
try: link(objs[:1], 0)
except ValueError as e: print("linker without print.o:", e)
code, where = link(objs, 0x400000 + 120); file = elf(code, where["_start"])
print("addresses:", {k: hex(v) for k, v in where.items()}); print(len(file), "bytes; it begins with", file[:20].hex(" "))
out, status, steps = simulate(file); print(f"simulated: {out.split()} after {steps} instructions, exit code {status}")
if platform.system() == "Linux" and platform.machine() == "x86_64":
    path = os.path.join(tempfile.mkdtemp(), "squares"); open(path, "wb").write(file); os.chmod(path, 0o755); print("really executed:", subprocess.run([path], capture_output=True).stdout.split())
else: print("(here is no Linux with x86-64; save the bytes to a file, chmod +x, and run it there)")
```

**`assemble`** needs only one pass, since every jump leaves a hole; also the ones inside the file are filled by the linker. Names with a dot in front stay private to their file.

**`elf`** consists of two `struct.pack`. Entry 24 of the header is the start address: the simulator reads it from there, exactly like the kernel.

**`print_number`** builds the digits from the back, because the division by 10 yields the last digit first: the way every language prints numbers.

**`simulate`** decodes the bytes, not the text. So it checks the assembler: a wrong bit in the prefix would show up here. The prefix `48`–`4F` contains the fourth bits of the register numbers.

**On Linux** the program is really started, without a C library, without another assembler or linker: every byte in this file comes from you.
:::
