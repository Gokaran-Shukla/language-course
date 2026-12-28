---
title: "Garbage Collection Without Seeing the Stack"
part: Part X · A Stronger Language
focus: ★★ Advanced
time: 7 h
summary: In WebAssembly nobody can look at the stack, not even the program itself. How does a garbage collector find its roots then? With a second stack in the memory. Which functions need one, which pointers must be stored and when, how free cells are chained up in blocks of 64 KB, and how one tests a collector so hard that errors have no place to hide. Project - a complete heap in one array of bytes, with a collector that runs at every safe point.
---

## 28.1 The problem

A collector starts from the **roots**: local variables, intermediate results, global variables. On x86-64 Ember's collector simply looks through the stack (Module 14). In WebAssembly that's impossible *by design*: local variables and the operand stack lie somewhere in the browser, and no instruction gives their address. That's what makes WebAssembly safe: no program can overwrite its return addresses.

What can one do?

| Way | Idea | Who does it |
|---|---|---|
| Never free anything | fine for programs that run a second | Ember until version 1.0 |
| Collect only when the stack is empty | between two events of a web page there are no local variables | TinyGo offers something similar |
| **Shadow stack** | copy the pointers to a stack of one's own, in the linear memory | Ember now, many others |
| WasmGC | let the browser's collector do it | Kotlin, Dart, Java compilers since 2023 |

:::quiz single
Ember's WebAssembly programs run in a web page. Why isn't "collect when the stack is empty" enough for us?
- [x] A program that calculates for ten seconds never returns to the page in this time, so nothing would be freed while it runs
- [ ] The stack is never empty in a browser
- [ ] JavaScript forbids it
- [ ] It would free too much
> For a game that draws 60 pictures a second it's a wonderful way: a collection between two pictures, and no work for the compiler.
:::

## 28.2 The shadow stack

Each function that may trigger a collection gets a **frame** on the second stack: one place for each local variable that's a pointer.

```text
fn join3(a: str, b: str, c: str) -> str { a + b + c }

$join3:  sp = sp + 32                            a frame with four places
         mem[fp+0] = a ; mem[fp+8] = b ; mem[fp+16] = c
         t = concat(a, b)                        may collect: a, b, c are visible
         mem[fp+24] = t                          t is waiting while the next call runs
         r = concat(t, c)
         sp = sp - 32
```

The rule behind it: **at every place where a collection can happen, each pointer that's still needed must lie in a place that the collector searches.** Two kinds are easily forgotten:

- **Waiting intermediate results.** In `f(new A, new B)` A already exists while B is created. No variable contains it. Ember stores it in a free place of the frame first (`keep()` in wasm.py).
- **Old values.** After the end of a function its places must no longer count: that's why `sp` goes down. And a new frame must be cleared, otherwise rubbish from earlier calls keeps dead objects alive.

Since our collector doesn't move objects, storing is enough. A *moving* collector would also change the places, and the program would have to read every pointer back after each call.

## 28.3 Who needs a frame?

A frame costs time at every call. `fib` creates nothing, so it shouldn't pay. The question "can this function lead to an allocation?" is answered over the **call graph**: yes, if it allocates itself, or calls one that does.

:::exercise Who can trigger a collection?
`funs` maps a name to `(allocates, [called functions])`. A call of `"?"` means: a function value, nobody knows which one. Write `makes(funs)`: the set of all functions that can lead to an allocation. For `"?"` assume the worst: it may be any function whose name is in `values` — if one of *those* makes something, the caller does too.

```python starter
def makes(funs, values=()):
    return {f for f, (a, _) in funs.items() if a}
```

```python solution
def makes(funs, values=()):
    out = {f for f, (a, _) in funs.items() if a}
    while True:
        more = {f for f, (_, calls) in funs.items() if f not in out
                and (out & set(calls) or "?" in calls and out & set(values))}
        if not more: return out
        out |= more
```

```python tests
g = {"fib": (False, ["fib"]), "node": (True, []), "build": (False, ["node", "build"]), "main": (False, ["build", "fib"]), "size": (False, ["size"])}
check(makes(g) == {"node", "build", "main"}, "through calls")
even = {"even": (False, ["odd"]), "odd": (False, ["even", "log"]), "log": (True, [])}
check(makes(even) == {"even", "odd", "log"}, "in a circle of calls")
h = {"map": (False, ["?"]), "twice": (False, []), "pair": (True, []), "main": (False, ["map"])}
check(makes(h, ["twice"]) == {"pair"}, "only twice is used as a value: harmless")
check(makes(h, ["twice", "pair"]) == {"pair", "map", "main"}, "pair may be behind the ?")
check(makes({"a": (False, ["b"]), "b": (False, ["a"])}) == set(), "a circle that makes nothing")
```

**Line by line.** A **fixed point**: begin with the obvious ones, add those that call one of them, until nothing changes. That's the same scheme as FIRST sets (Module 6) and live variables (Module 15). It ends because the set only grows and there are only finitely many functions.
:::

Ember itself uses a simpler rule that needs no call graph: a function gets a frame only if it holds pointers *and* calls something. `fib` holds only numbers. So `fib(35)` takes the same time in WebAssembly, 0.1 s, before and after the collector came in. The rule with the graph would save some more frames: a good first improvement if you want to work on Ember. A binary tree test, on the other hand, has become slower: from 0.5 to 1.2 s; but its memory no longer grows without end.

## 28.4 Safe points

When may the collector run? One could allow it at every allocation. Then *every* call of `new` would have to store everything first. Ember is more modest: `new` never collects; if it finds that much has been allocated since the last time, it only sets a **flag**. The flag is asked at two kinds of places: at the entry of a function and at the head of a loop (both only if there's an allocation inside). There all local pointers lie in the frame anyway.

Is this enough? A program that allocates without ever calling a function or going round a loop doesn't exist for long: every long calculation contains one of the two.

:::quiz multi
What is true about safe points?
- [x] Between two of them the collector can't run, so the compiler may be careless there
- [x] A loop without one could make the program wait for memory for ever, or run out of it
- [ ] They're needed only for programs with threads
- [ ] The more, the better
> With threads they get a second task: the place where a thread can be stopped (Module 26).
:::

## 28.5 Cells of equal size

The memory is cut into **blocks** of 64 KB. A block contains only cells of *one* size: 16, 32, 48 … 2048 bytes. Larger objects get whole blocks. This has three advantages:

- **Taking a cell is very cheap.** The free cells of a size are chained: each one contains the address of the next. `new` takes the first and makes the next one the head: four instructions.
- **From an address to its object.** The collector may meet a pointer *into* an object. Block number = address / 65536; the table says the size of its cells; division gives the cell.
- **No crumbs.** A freed cell fits the next object of this size exactly.

:::exercise Chain them up
`marks` is a list of booleans for the cells of a block: alive or not. Write `chain(marks, base, size)`: the address of the first free cell (0 if there's none), and a dictionary that contains for each free cell the address of the next (0 at the end). The chain should run from low to high addresses. And `cell_class(n)`: the size of the cell for `n` bytes: the next multiple of 16, at least 16; for more than 2048 the next multiple of 65536.

```python starter
def chain(marks, base, size):
    return base, {}

def cell_class(n):
    return n
```

```python solution
def chain(marks, base, size):
    head, memory = 0, {}
    for i in reversed(range(len(marks))):
        if not marks[i]:
            p = base + i * size
            memory[p] = head
            head = p
    return head, memory

def cell_class(n):
    unit = 16 if n <= 2048 else 65536
    return max(1, (n + unit - 1) // unit) * unit
```

```python tests
check(chain([False] * 3, 1000, 32) == (1000, {1000: 1032, 1032: 1064, 1064: 0}), "an empty block")
check(chain([True, False, True, False], 0x10000, 16) == (0x10010, {0x10010: 0x10030, 0x10030: 0}), "with living cells between")
check(chain([True, True], 500, 16) == (0, {}), "full")
check([cell_class(n) for n in (0, 1, 16, 17, 100, 2048, 2049, 65537)] == [16, 16, 16, 32, 112, 2048, 65536, 131072], "sizes")
```

**Line by line.** Going *backwards* gives the right order without a second list: each new cell becomes the head and points to the previous head. The chain lies in the free cells themselves, so it needs no memory at all. Neighbouring cells are handed out one after the other: good for the cache of the processor.
:::

**Sweeping lazily.** After marking nothing is swept at once. Only when somebody needs cells of a certain size is *one* block of this size gone through. So the pause contains only the marking, and blocks that nobody asks for cost nothing. Blocks without any living cell go back to the common store and can get another size.

## 28.6 Testing without mercy

The first version ran all examples correctly. Then came the test that counts: **a collection at every single safe point**, with some hundred random programs, and freed cells overwritten at once. It found three errors within minutes. The nicest one: cells of maps had been put in the class for cells *with* contents that the collector doesn't look into, so the keys of a map were freed although the map was alive. In normal runs that would have shown up perhaps once in a thousand programs, as a wrong word in the output, and nobody would have found the cause.

The general recipe has a name: **stress mode**. Every serious runtime has such a switch (`gcstress` in .NET, `ZEAL` in Firefox, `--gc-interval` in V8).

## Challenge questions

1. **Caller or callee?** Our functions store their *own* pointers. Could instead the caller store all of its pointers before each call?

:::answer Answer
Yes, that's the usual question of who saves registers (Module 17). "Before each call" would store the same value again and again in a loop with calls. Storing at each *assignment* (Ember's way) is cheaper if a variable rarely changes but is alive over many calls. The best way needs an analysis: store a pointer only if it's alive over a call that can collect, and only once per value: that's what a register allocator does when it spills. Ember's simple rule costs about a factor of two in programs that do nothing but create trees, and nothing in those that calculate.
:::

2. **The host's pointers.** `concat` runs in JavaScript and creates a new text. It holds pointers to the two old ones in JavaScript variables. Are they safe?

:::answer Answer
In Ember yes, for a simple reason: a collection runs only at safe points, never inside a host function. If `new` collected directly, then `concat` would have to register its two arguments first, or read their contents before it allocates. In runtimes with a moving collector this is a constant source of errors: a C function holds a pointer, calls something that allocates, and its pointer now points to the old place. JNI (Java) and Python's C interface therefore give *handles* or counted references to foreign code instead of bare pointers.
:::

## Plan your project: a heap in one array

Real bytes, real addresses, no help from Python's own memory management: a heap with cells of equal size, a shadow stack, marking and lazy sweeping, and a stress mode with poison.

**What to build.** (1) A `bytearray` with a region for the shadow stack and blocks behind it. (2) `new(size)` with chains and a flag. (3) Marking from the shadow stack, also for pointers into the middle of an object. (4) Sweeping block by block when needed. (5) A test program with trees, in a correct version and in one that forgets a waiting result.

**Milestones.** The memory stays small while millions of bytes are allocated; at stress the right program gives the same result; the careless one is caught.

:::answer Full solution with line-by-line explanation
```python
import struct

BLOCK, SHADOW, POISON = 4096, 4096, 0xDEADDEADDEAD
class Heap:
    def __init__(self, limit, stress=False):
        self.mem = bytearray(SHADOW); self.sp = 8; self.size, self.marks, self.todo, self.pool = [], [], {}, []       # per block: cell size (0 = empty), marks
        self.head = {}; self.flag, self.since, self.limit, self.stress = False, 0, limit, stress; self.count = self.total = 0
    def get(self, p): return struct.unpack_from("<Q", self.mem, p)[0]
    def put(self, p, v): struct.pack_into("<Q", self.mem, p, v)
    # ---- allocation
    def new(self, *words):
        size = max(1, (len(words) * 8 + 15) // 16) * 16; p = self.head.get(size) or self.refill(size)
        self.head[size] = self.get(p)
        for i in range(size // 8): self.put(p + 8 * i, words[i] if i < len(words) else 0)
        self.total += size; return p
    def refill(self, size):
        """Chain the free cells of one block: one that has waited since the last collection, an empty one, or a new one."""
        while True:
            waiting = self.todo.get(size)
            if waiting: b = waiting.pop()
            else:
                if self.pool: b = self.pool.pop()
                else: b = len(self.size); self.mem += bytes(BLOCK); self.size.append(0); self.marks.append([])
                self.size[b] = size; self.marks[b] = [False] * (BLOCK // size)
            head = 0
            for i in reversed(range(BLOCK // size)):
                if not self.marks[b][i]:
                    p = SHADOW + b * BLOCK + i * size; self.put(p, head); head = p; self.since += size
                    for o in range(8, size, 8): self.put(p + o, POISON)      # whoever still uses this cell will notice it
            if self.since > self.limit: self.flag = True
            if head: return head
    # ---- the collector
    def look(self, v, grey):
        """Is v an address in the heap? Then mark its cell; v may point into the middle."""
        if not SHADOW <= v < len(self.mem): return
        b, o = divmod(v - SHADOW, BLOCK); size = self.size[b]
        if size and (i := o // size) < len(self.marks[b]) and not self.marks[b][i]: self.marks[b][i] = True; grey.append((SHADOW + b * BLOCK + i * size, size))
    def collect(self):
        self.count += 1; self.flag, self.since, self.head, self.todo, self.pool = False, 0, {}, {}, []; grey = []
        self.marks = [[False] * len(m) for m in self.marks]
        for p in range(8, self.sp, 8): self.look(self.get(p), grey)
        while grey:
            p, size = grey.pop()
            for o in range(0, size, 8): self.look(self.get(p + o), grey)
        for b, m in enumerate(self.marks):
            if any(m): self.todo.setdefault(self.size[b], []).append(b)
            else: self.size[b] = 0; self.pool.append(b)
            if self.stress and self.size[b]:                                 # poison at once, not only when the block is needed again
                for i, alive in enumerate(m):
                    if not alive:
                        for o in range(0, self.size[b], 8): self.put(SHADOW + b * BLOCK + i * self.size[b] + o, POISON)
    def safepoint(self):
        if self.flag or self.stress: self.collect()
    # ---- frames on the shadow stack
    def enter(self, n):
        fp = self.sp; self.sp += 8 * n
        for i in range(n): self.put(fp + 8 * i, 0)                           # clear: rubbish of earlier calls must not keep anything alive
        return fp
    def leave(self, fp): self.sp = fp

# ---- 'compiled' code: a tree is a record (left, right, number), numbered 1, then 2 and 3, 4 to 7 ...; 0 is the empty tree
def build(h, depth, n=1, careful=True):
    fp = h.enter(2); h.safepoint()
    if depth == 0: r = h.new(0, 0, n)
    else:
        a = build(h, depth - 1, 2 * n, careful)
        if careful: h.put(fp, a)                                            # a is waiting while the right side is built
        b = build(h, depth - 1, 2 * n + 1, careful); r = h.new(a, b, n)                # new never collects, so b needn't be stored
    h.leave(fp); return r
def total(h, t):
    if t == 0: return 0
    if h.get(t + 16) == POISON or t == POISON: raise MemoryError("a freed object was used")
    return h.get(t + 16) + total(h, h.get(t)) + total(h, h.get(t + 8))
def main(h, rounds, depth, careful=True):
    fp = h.enter(1); long = build(h, depth, 1, careful); h.put(fp, long); s = 0
    for _ in range(rounds): h.safepoint(); s += total(h, build(h, depth - 2, 1, careful))
    s += total(h, long); h.leave(fp); return s

h = Heap(limit=40000); print("result", main(h, 200, 6), "| allocated", h.total, "bytes, memory", len(h.mem), "bytes,", h.count, "collections")
h = Heap(limit=10**9); print("result", main(h, 200, 6), "| without collections the memory grows to", len(h.mem))
h = Heap(limit=10**9, stress=True); print("result", main(h, 12, 5), "| stress:", h.count, "collections, memory", len(h.mem))
def attempt(h, *a):
    try: return main(h, *a, careful=False)
    except (MemoryError, struct.error, RecursionError) as e: return e
right = main(Heap(limit=10**9), 3, 6)
print("careless, a short normal run:", attempt(Heap(limit=40000), 3, 6), "- right is", right)
print("careless under stress:       ", attempt(Heap(limit=10**9, stress=True), 3, 6), "- right is", right)
```

**`new`** never collects; it only takes from the chain. `refill` sets the flag when enough has been handed out.

**`look`** treats every number as a possible address (conservative). `divmod` gives the block, a second division the cell: so pointers into the middle work.

**`enter`** clears the frame. Try it without: the program stays right, but old rubbish keeps trees alive, and the memory grows. Errors of this kind have a name: *memory leaks in spite of a garbage collector*.

**`careful=False`** leaves out exactly one line, `h.put(fp, a)`. In a normal, short run nothing happens, because no collection falls into the gap: the result is right. In stress mode it's wrong at once: the cell of a finished left half is given to another node, so parts of the tree belong to two parents. That's the whole argument for stress tests in two lines of output.

**Real numbers from Ember:** the test with 17 million tree nodes needs 818 MB without a collector and 115 MB with it, and is even a little faster, because fresh memory has to be fetched from the browser, while used memory is already there.
:::
