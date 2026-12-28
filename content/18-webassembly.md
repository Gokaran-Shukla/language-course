---
title: "WebAssembly: Your Language in the Browser"
part: Part VII · Down to the Metal
focus: ★★ Core
time: 6 h
summary: One target for all browsers, servers and phones. WebAssembly is a stack machine with types, whose code is checked before it runs and then translated to real machine code. How a module looks byte by byte, why it has no goto, how it talks to its surroundings, and how the Ember programs on this page run. Project - a compiler that writes a real .wasm file, and an interpreter that checks it.
---

## 18.1 Why WebAssembly?

For machine code one needs a back end for each processor and each system. WebAssembly (2017, all four large browsers agreed on it) is a common language underneath: compact, checked, and translated by the browser into machine code within milliseconds. The Run buttons of the Ember programs on these pages work this way: the compiler (Python, in your browser) writes bytes, the browser executes them at nearly full speed.

```ember
fn collatz(n: int) -> int { var x = n; var k = 0; while x != 1 { x = if x % 2 == 0 { x / 2 } else { 3 * x + 1 }; k += 1 }; k }

var best = 0; var at = 0
for i in 1..300000 { let k = collatz(i); if k > best { best = k; at = i } }
print("longest below 300000:", at, "with", best, "steps")
```

That's over 30 million rounds. Look at the time.

## 18.2 The machine

- Types: `i32, i64, f32, f64` (and references).
- A **stack** of values, but typed and checked: at each place its height and types are known in advance.
- **Locals**, numbered variables of a function, parameters first.
- One **linear memory**: a large array of bytes. An "address" is an index into it. A program can never leave its memory: therefore it's safe.
- **Imports and exports**: functions from and for the outside. Without imports a module can *do* nothing but calculate.

```text
(func $gcd (param $a i64) (param $b i64) (result i64)
  (local $t i64)
  (block $end
    (loop $top
      (br_if $end (i64.eqz (local.get $b)))
      (local.set $t (i64.rem_s (local.get $a) (local.get $b)))
      (local.set $a (local.get $b))
      (local.set $b (local.get $t))
      (br $top)))
  (local.get $a))
```

## 18.3 No goto

There are only blocks, and jumps *out of* them:

- `block … end`: `br` jumps to its **end** (like break).
- `loop … end`: `br` jumps to its **beginning** (like continue).
- `if … else … end`.
- `br n`: n says how many enclosing blocks one leaves: 0 = the innermost.

So the structure of a program is always clean, and it can be checked in a *single* pass. For Ember that's pleasant: from the core language with its `if` and `loop` the translation is direct. Compilers that only have a graph of blocks (LLVM) must recover the structure ("relooper", "stackifier").

:::quiz single
In the function above, what does `br $top` do at the end of the loop?
- [x] It jumps back to the beginning of the loop; without it the loop would simply end
- [ ] It ends the loop
- [ ] It leaves the function
- [ ] It calls $top as a function
> A `loop` in WebAssembly repeats nothing by itself. It's only a jump target.
:::

:::exercise How deep?
Structured code is a list of `("block", name, body)`, `("loop", name, body)`, `("br", name)`, `("br_if", name)`, and other instructions as texts. Write `flatten(code)`: a flat list of texts: `"block"`, `"loop"`, `"end"`, `"br 1"`, … with the relative depth. Names may occur twice, nested: the innermost one counts. Unknown names: `KeyError`.

```python starter
def flatten(code):
    out = []
    for c in code:
        if isinstance(c, str): out.append(c)
        elif c[0] in ("block", "loop"): out += [c[0]] + flatten(c[2]) + ["end"]
        else: out.append(c[0] + " 0")
    return out
```

```python solution
def flatten(code, names=()):
    out = []
    for c in code:
        if isinstance(c, str): out.append(c)
        elif c[0] in ("block", "loop"): out += [c[0]] + flatten(c[2], (c[1],) + names) + ["end"]
        else:
            if c[1] not in names: raise KeyError(c[1])
            out.append(f"{c[0]} {names.index(c[1])}")
    return out
```

```python tests
loop = [("block", "end", [("loop", "top", ["get b", "eqz", ("br_if", "end"), "work", ("br", "top")])]), "get a"]
check(flatten(loop) == ["block", "loop", "get b", "eqz", "br_if 1", "work", "br 0", "end", "end", "get a"], "a while loop")
check(flatten([("block", "a", [("block", "b", [("block", "a", [("br", "a"), ("br", "b")])]), ("br", "a")])]) == ["block", "block", "block", "br 0", "br 1", "end", "end", "br 0", "end"], "the innermost a counts")
try: flatten([("block", "a", []), ("br", "a")]); check(False, "outside")
except KeyError: check(True, "a block can't be left from outside")
```

**Line by line.** `names` is the list of the open blocks, the innermost in front. The place in this list *is* the relative depth. Since the list is passed as a new value, nothing has to be taken away at the end.
:::

## 18.4 A module, byte by byte

A `.wasm` file: `00 61 73 6D` ("\0asm"), `01 00 00 00` (version 1), then **sections**: a number, a length, contents. All numbers are LEB128 (Module 13).

| Section | Contents |
|---|---|
| 1 Type | signatures: `60`, parameters, results |
| 2 Import | what's needed from outside |
| 3 Function | for each own function the number of its signature |
| 5 Memory | size in pages of 64 KB |
| 6 Global | global variables |
| 7 Export | what's visible outside, with names |
| 10 Code | for each function: locals, instructions, `0B` |
| 11 Data | initial contents of the memory |

Instructions are one byte plus arguments: `20 00` = local.get 0, `42 05` = i64.const 5, `7C` = i64.add, `10 03` = call 3.

:::exercise Signed LEB128
For constants WebAssembly uses *signed* LEB128: 7 bits per byte, two's complement; the second-highest bit (0x40) of the last byte is the sign. Write `sleb(n)` and `unsleb(data, i)` → `(n, new place)`.

```python starter
def sleb(n):
    return bytes([n & 127])

def unsleb(data, i):
    return data[i], i + 1
```

```python solution
def sleb(n):
    out = bytearray()
    while True:
        b = n & 127; n >>= 7
        if (n == 0 and not b & 64) or (n == -1 and b & 64): out.append(b); return bytes(out)
        out.append(b | 128)

def unsleb(data, i):
    n = shift = 0
    while True:
        b = data[i]; i += 1
        n |= (b & 127) << shift; shift += 7
        if b < 128: return (n - (1 << shift) if b & 64 else n), i
```

```python tests
check(sleb(5) == b"\x05" and sleb(-1) == b"\x7f", "small numbers")
check(sleb(64) == b"\xc0\x00", "64 needs two bytes: otherwise bit 0x40 would look like a minus")
check(sleb(-128) == b"\x80\x7f", "-128")
check(all(unsleb(sleb(n) + b"!", 0) == (n, len(sleb(n))) for n in (0, 63, -64, -65, 1000, -1000, 2**63 - 1, -2**63)), "there and back")
```

**Line by line.** Python shifts negative numbers as if they had infinitely many ones in front: exactly what's needed. Finished is when the rest consists only of copies of the sign *and* the sign bit of the last group says the same.
:::

## 18.5 The runtime

Texts, lists, `print`: where do they come from? Three possibilities: (1) import them from JavaScript (`print` in Ember); (2) write them by hand in WebAssembly; (3) compile the C runtime to WebAssembly as well.

Ember's WebAssembly back end ([wasm.py](https://github.com/Gokaran-Shukla/language-course/blob/main/ember/wasm.py), under 300 lines) chose a middle way: objects lie in the linear memory, `new` takes a block from a list of free ones, and texts, maps and the **garbage collector** are handled by a host in JavaScript. The collector has a special problem here: WebAssembly doesn't let anyone look at its local variables. How does one find the roots then? [Module 28](28-wasm-gc.html) solves it. The test "words" is slow in this version, because every text operation goes over the border to JavaScript and back: an honest entry on the to-do list. Since 2023 browsers also offer **WasmGC**: objects that the browser's own collector takes care of; a wonderful project for you.

:::quiz multi
Which statements about WebAssembly are right?
- [x] A program can only use the outside functions that it's given
- [x] It's checked before running: types, stack heights, jump depths
- [ ] It can access the web page directly
- [x] The same file runs on ARM and x86
> Buttons and texts of the page are reached only through imported JavaScript functions.
:::

## Challenge questions

1. **Safe and fast?** How can the browser guarantee that no access leaves the linear memory, without a check at each access?

:::answer Answer
By a trick with virtual memory: addresses are 32 bits, plus a constant offset of up to 32 bits: at most 8 GB. The browser reserves 8 GB of address space and lets only the really existing part be accessible. Each access beyond it causes a page fault, which the processor detects for free; the browser turns it into an exception ("out of bounds memory access"). No additional instruction is needed. With 64-bit addresses (Memory64) the trick no longer works, and explicit checks return: programs get somewhat slower. Ember's own list bounds are checked additionally: an index can be wrong without leaving the memory.
:::

2. **Why a stack machine as a means of transport,** although all processors have registers?

:::answer Answer
Compactness: operands needn't be named, so instructions often have only one byte. Easy checking: one pass with a stack of types. Easy generation: from a tree by walking over it. And it costs nothing at run time, because the browser doesn't interpret the stack but translates it: the first quick compiler (Liftoff in V8) knows at compile time for each stack place in which register it lies; the second one (TurboFan) builds SSA from it and allocates registers anew. A register format would have forced a number of registers on everyone that fits no real machine.
:::

## Plan your project: a compiler to .wasm

A small language with functions, loops and two types. The output are real bytes: checked by an interpreter of your own, and executed by the browser itself if the program runs there.

**What to build.** (1) A code generator from trees. (2) The sections of a module. (3) An import `log` and exported functions. (4) A decoder with interpreter, that also checks the types on the stack. (5) Run it with the real `WebAssembly` and compare.

**Milestones.** gcd, Fibonacci and a square root by Newton (floats) are right in both; the file is under 400 bytes.

:::answer Full solution with line-by-line explanation
```python
import struct, time

def leb(n):
    out = bytearray()
    while n > 127: out.append(n & 127 | 128); n >>= 7
    return bytes(out) + bytes([n])
def sleb(n):
    out = bytearray()
    while True:
        b = n & 127; n >>= 7
        if n == 0 and not b & 64 or n == -1 and b & 64: return bytes(out) + bytes([b])
        out.append(b | 128)
vec = lambda items: leb(len(items)) + b"".join(items)
text = lambda s: leb(len(s)) + s.encode()
section = lambda n, body: bytes([n]) + leb(len(body)) + body

I, F = 0x7E, 0x7C                                                        # i64, f64
BIN = {I: {"+": 0x7C, "-": 0x7D, "*": 0x7E, "/": 0x7F, "%": 0x81, "==": 0x51, "!=": 0x52, "<": 0x53, ">": 0x55}, F: {"+": 0xA0, "-": 0xA1, "*": 0xA2, "/": 0xA3, "<": 0x63, ">": 0x64}}

class Gen:
    """Functions: (name, [(parameter, type)], result, body). Statements: let set while if return log. Expressions: int, float, name, (op, a, b), ("call", f, args)"""
    def __init__(self, funs):
        self.sig = {n: (i + 1, [t for _, t in ps], r) for i, (n, ps, r, _) in enumerate(funs)}          # function 0 is the import
        self.bytes = b"\0asm\1\0\0\0"
        types = [b"\x60" + vec([bytes([F])]) + vec([])] + [b"\x60" + vec([bytes([t]) for t in ps]) + vec([bytes([r])]) for _, ps, r in self.sig.values()]
        self.bytes += section(1, vec(types)) + section(2, vec([text("host") + text("log") + b"\0" + leb(0)])) + section(3, vec([leb(i + 1) for i in range(len(funs))]))
        self.bytes += section(7, vec([text(n) + b"\0" + leb(i) for n, (i, _, _) in self.sig.items()])) + section(10, vec([self.function(f) for f in funs]))
    def function(self, f):
        self.vars = {n: (i, t) for i, (n, t) in enumerate(f[1])}; self.out = bytearray(); self.block(f[3]); self.out += b"\0"               # 'unreachable': the end is never reached without return
        own = [bytes([1, t]) for _, t in list(self.vars.values())[len(f[1]):]]
        body = vec(own) + bytes(self.out) + b"\x0b"; return leb(len(body)) + body
    def block(self, ss):
        for s in ss:
            k = s[0]
            if k == "let": t = self.expr(s[2]); self.vars.setdefault(s[1], (len(self.vars), t)); self.out += b"\x21" + leb(self.vars[s[1]][0])
            elif k == "return": self.expr(s[1]); self.out.append(0x0F)
            elif k == "log":
                if self.expr(s[1]) == I: self.out.append(0xB9)                                          # i64 → f64
                self.out += b"\x10\0"
            elif k == "if": self.expr(s[1]); self.out += b"\x04\x40"; self.block(s[2]); self.out.append(0x05); self.block(s[3]); self.out.append(0x0B)
            else:                                                                                       # while: block loop (if not condition: br 1) body (br 0) end end
                self.out += b"\x02\x40\x03\x40"; self.expr(s[1]); self.out += b"\x45\x0d\x01"; self.block(s[2]); self.out += b"\x0c\0\x0b\x0b"
    def expr(self, e):
        if isinstance(e, int): self.out += b"\x42" + sleb(e); return I
        if isinstance(e, float): self.out += b"\x44" + struct.pack("<d", e); return F
        if isinstance(e, str): i, t = self.vars[e]; self.out += b"\x20" + leb(i); return t
        if e[0] == "call": [self.expr(a) for a in e[2]]; i, _, r = self.sig[e[1]]; self.out += b"\x10" + leb(i); return r
        t = self.expr(e[1]); u = self.expr(e[2]); assert t == u, "both sides need the same type"
        self.out.append(BIN[t][e[0]]); return 0x7F if e[0] in ("==", "!=", "<", ">") else t               # comparisons give an i32

class Module:
    """Reads the bytes, and runs them. Every value on the stack carries its type: so mistakes of the generator show up."""
    def __init__(self, data, log):
        self.d, self.i, self.log = data, 8, log; assert data[:8] == b"\0asm\1\0\0\0"; self.exports, self.codes = {}, []
        while self.i < len(data):
            n = self.byte(); size = self.num(); end = self.i + size
            if n == 1: self.types = [(self.byte(), self.list(self.byte), self.list(self.byte))[1:] for _ in range(self.num())]
            elif n == 3: self.fun = [0] + self.list(self.num)
            elif n == 7:
                for _ in range(self.num()): name = self.d[self.i + 1:self.i + 1 + self.d[self.i]].decode(); self.i += 1 + len(name); self.byte(); self.exports[name] = self.num()
            elif n == 10:
                for _ in range(self.num()): size2 = self.num(); stop = self.i + size2; loc = [t for _ in range(self.num()) for k, t in [(self.num(), self.byte())] for _ in range(k)]; self.codes.append((loc, self.i, stop)); self.i = stop
            self.i = end
        self.ends = {}
    def byte(self): self.i += 1; return self.d[self.i - 1]
    def num(self, signed=False):
        n = s = 0
        while True:
            b = self.byte(); n |= (b & 127) << s; s += 7
            if b < 128: return n - (1 << s) if signed and b & 64 else n
    def list(self, f): return [f() for _ in range(self.num())]
    def skip(self, i):
        """The matching else and end for the block that begins at i"""
        if i in self.ends: return self.ends[i]
        keep, self.i = self.i, i; depth, other = 1, None
        while depth:
            op = self.byte()
            if op in (2, 3, 4): self.byte(); depth += 1
            elif op == 0x0B: depth -= 1
            elif op == 5 and depth == 1: other = self.i
            elif op in (0x20, 0x21, 0x10, 0x0C, 0x0D, 0x42): self.num()
            elif op == 0x44: self.i += 8
        self.ends[i] = (other, self.i); self.i = keep; return self.ends[i]
    def call(self, f, args):
        params, res = self.types[self.fun[f]]; assert [t for t, _ in args] == params, "wrong types of arguments"
        if f == 0: self.log(args[0][1]); return []
        loc, start, stop = self.codes[f - 1]; var = list(args) + [(t, 0 if t == I else 0.0) for t in loc]; st, blocks = [], []; back = self.i; self.i = start; wrap = lambda n: (n + 2**63) % 2**64 - 2**63
        def pop(t): u, v = st.pop(); assert u == t, f"type {u:x} on the stack, expected {t:x}"; return v
        def br(n):
            for _ in range(n): blocks.pop()
            kind, begin = blocks[-1]
            if kind == 3: self.i = begin
            else: blocks.pop(); self.i = self.skip(begin)[1]
        table = {b: (t, o) for t, ops in BIN.items() for o, b in ops.items()}
        while True:
            op = self.byte()
            if op == 0x20: st.append(var[self.num()])
            elif op == 0x21: n = self.num(); var[n] = (var[n][0], pop(var[n][0]))
            elif op == 0x42: st.append((I, self.num(True)))
            elif op == 0x44: st.append((F, struct.unpack_from("<d", self.d, self.i)[0])); self.i += 8
            elif op in table:
                t, o = table[op]; b, a = pop(t), pop(t)
                if o in ("==", "!=", "<", ">"): st.append((0x7F, int({"==": a == b, "!=": a != b, "<": a < b, ">": a > b}[o])))
                elif t == F: st.append((F, a + b if o == "+" else a - b if o == "-" else a * b if o == "*" else a / b))
                else: q = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1) if o in "/%" else 0; st.append((I, wrap(a + b if o == "+" else a - b if o == "-" else a * b if o == "*" else q if o == "/" else a - q * b)))
            elif op == 0x10: n = self.num(); k = len(self.types[self.fun[n]][0]); args2 = st[len(st) - k:]; del st[len(st) - k:]; st += self.call(n, args2)
            elif op == 0x45: st.append((0x7F, int(pop(0x7F) == 0)))
            elif op == 0xB9: st.append((F, float(pop(I))))
            elif op in (2, 3): self.byte(); blocks.append((op, self.i))
            elif op == 4:
                self.byte(); c = pop(0x7F); blocks.append((4, self.i))
                if not c: other, end = self.skip(self.i); self.i = other if other else end - 1
            elif op == 5: k, b = blocks.pop(); self.i = self.skip(b)[1]
            elif op == 0x0C: br(self.num())
            elif op == 0x0D: n = self.num(); br(n) if pop(0x7F) else None
            elif op == 0x0B: blocks.pop()
            elif op == 0x0F: self.i = back; return [(res[0], pop(res[0]))]
            else: raise AssertionError(f"instruction {op:x}")

funs = [("gcd", [("a", I), ("b", I)], I, [("while", ("!=", "b", 0), [("let", "t", ("%", "a", "b")), ("let", "a", "b"), ("let", "b", "t")]), ("return", "a")]),
        ("fib", [("n", I)], I, [("if", ("<", "n", 2), [("return", "n")], []), ("return", ("+", ("call", "fib", [("-", "n", 1)]), ("call", "fib", [("-", "n", 2)])))]),
        ("root", [("x", F)], F, [("let", "y", "x"), ("let", "i", 0), ("while", ("<", "i", 8), [("let", "y", ("*", 0.5, ("+", "y", ("/", "x", "y")))), ("log", "y"), ("let", "i", ("+", "i", 1))]), ("return", "y")])]
data = Gen(funs).bytes; print(len(data), "bytes:", data[:28].hex(" "), "...")
logged = []; m = Module(data, logged.append); run = lambda f, *a: m.call(m.exports[f], [(F if isinstance(x, float) else I, x) for x in a])[0][1]
mine = [run("gcd", 1071, 462), run("fib", 15), run("root", 2.0)]; print("own interpreter:", mine, " Newton's steps:", [round(v, 6) for v in logged[:4]])
try:
    import js; from pyodide.ffi import to_js, create_proxy; from pyodide.code import run_js            # only in the browser
    log2 = []; proxy = create_proxy(log2.append); mod = js.WebAssembly.Module.new(to_js(data))
    ex = js.WebAssembly.Instance.new(mod, to_js({"host": {"log": proxy}}, dict_converter=js.Object.fromEntries)).exports
    call = run_js("(ex, f, ...a) => Number(ex[f](...a.map(x => f == 'root' ? x : BigInt(x))))")         # JavaScript wants BigInt for i64
    print("the browser:    ", [int(call(ex, "gcd", 1071, 462)), int(call(ex, "fib", 15)), call(ex, "root", 2.0)], " same steps:", log2 == logged)
    t = time.perf_counter(); r = int(call(ex, "fib", 32)); print(f"fib(32) = {r} in {(time.perf_counter() - t) * 1000:.0f} ms")
except ImportError: print("(no browser here: only the own interpreter)")
```

**`Gen`** is Module 1's idea again: operands, then the operation, here directly as bytes. `self.expr` returns the type, so that the right instruction can be chosen (`7C` for i64, `A0` for f64).

**`while`** becomes `block loop … end end`: `45` (eqz) and `0D 01` (br_if 1) leave the outer block if the condition is false; `0C 00` (br 0) jumps to the beginning of the loop.

**`unreachable`** at the end of each function: the checker of the browser demands that a result lies on the stack at the end; after `unreachable` it accepts anything.

**`Module`** reads the same file as a browser. Each value carries its type along: a wrong instruction is noticed at once, with a clear message, instead of "invalid module at byte 173".

**In the browser** the last part instantiates the same bytes with the real `WebAssembly`. fib(32), about seven million calls, takes some milliseconds: the interpreter above would need minutes.
:::
