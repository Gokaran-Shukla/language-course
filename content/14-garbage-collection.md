---
title: "Garbage Collection"
part: Part V · A Machine of Your Own
focus: ★★ Core
time: 7 h
summary: Programs create objects and forget them. Who cleans up? Counting references, marking and sweeping, copying the living, young and old generations - with their costs. How an allocator finds memory in a few nanoseconds, how the collector finds pointers on the stack, and how Ember's own collector of two hundred lines of C works. Project - four collectors in a simulated memory, compared.
---

## 14.1 The problem

`free` too early: the memory gets reused, and a program reads somebody else's data (the cause of a large part of all security holes in C). `free` too late or never: memory runs full. A **garbage collector** frees exactly what the program can't reach any more.

**Reachable**: start at the **roots** (variables on the stack, globals, registers), follow all pointers. What isn't found that way can never be used again. "Not reachable" is a safe approximation of "not needed": objects that are reachable but never used again stay (a *memory leak*, also possible with a GC).

## 14.2 Counting references

Each object knows how many pointers lead to it. At 0 it's freed immediately, and its children are decremented.

- **+** Simple, memory is freed at once, no pauses. Python, Swift, C++ `shared_ptr`.
- **−** Each copy of a pointer costs a write. **Circles** are never freed: a points to b, b to a, both have the count 1. Python therefore has a second collector only for circles.

:::exercise Counting
Write a class `Heap` with `new(*children)` (returns the number of a new object with count 1 for the caller; the children get +1), `keep(i)` (+1), `drop(i)` (−1; at 0 the object disappears from `self.live`, a dictionary number → list of children, and its children are dropped too), `count(i)`. A chain of 100 000 objects must not break the recursion limit.

```python starter
class Heap:
    def __init__(self): self.live, self.n, self.rc = {}, 0, {}
    def new(self, *children):
        self.n += 1; self.live[self.n] = list(children); self.rc[self.n] = 1
        return self.n
    def keep(self, i): self.rc[i] += 1
    def count(self, i): return self.rc[i]
    def drop(self, i):
        self.rc[i] -= 1
        if self.rc[i] == 0: del self.live[i]
```

```python solution
class Heap:
    def __init__(self): self.live, self.n, self.rc = {}, 0, {}
    def new(self, *children):
        self.n += 1; self.live[self.n] = list(children); self.rc[self.n] = 1
        for c in children: self.keep(c)
        return self.n
    def keep(self, i): self.rc[i] += 1
    def count(self, i): return self.rc[i]
    def drop(self, i):
        work = [i]
        while work:
            i = work.pop(); self.rc[i] -= 1
            if self.rc[i] == 0: work += self.live.pop(i)
```

```python tests
h = Heap(); a = h.new(); b = h.new(a, a)
check(h.count(a) == 3, "a: the caller and twice b")
h.drop(a); check(a in h.live, "still needed by b")
h.drop(b); check(h.live == {}, "b disappears, and a with it")
x = h.new()
for _ in range(100000): y = h.new(x); h.drop(x); x = y
h.drop(x); check(h.live == {}, "a long chain")
p = h.new(); q = h.new(p); h.live[p].append(q); h.keep(q); h.drop(p); h.drop(q)
check(len(h.live) == 2, "a circle stays forever: that's the weakness")
```

**Line by line.** `work` replaces recursion: freeing one object can start an avalanche. In real systems this avalanche can cause a noticeable pause; some postpone part of the work.
:::

## 14.3 Mark and sweep

John McCarthy, 1960, for Lisp. When memory becomes scarce:

1. **Mark**: from the roots, mark everything reachable (with a work list).
2. **Sweep**: go through *all* objects; free the unmarked ones, remove the marks.

Circles are no problem. The cost: marking ∝ living objects, sweeping ∝ whole memory. The program stands still meanwhile, unless one makes the effort of a concurrent collector.

**Three colours**: white (not seen), grey (seen, children not yet), black (done). Rule: never a pointer from black to white. This picture explains all concurrent collectors: when the program changes a pointer during marking, a small extra code (the *write barrier*) has to keep the rule.

## 14.4 Copying

Divide the memory into two halves. Use one; when it's full, copy everything reachable into the other, close together, and swap the roles. Cheney's algorithm (1970) needs no work list: the copied objects themselves are the queue.

- **+** The cost depends *only on the living*; garbage costs nothing at all. Allocation is trivial: advance a pointer. The memory stays compact.
- **−** Half of the memory lies idle; pointers change, so one must know them all precisely.

**Generations**: most objects die young. So collect a small "nursery" often, by copying, and the old ones rarely. Java, C#, V8, OCaml, Haskell do that. Pointers from old to young must be recorded (again a write barrier).

:::quiz single
A program creates 10 GB of short-lived objects, never more than 1 MB alive. Which method has the least work in collecting?
- [x] Copying: it touches only the 1 MB of living objects each time
- [ ] Reference counting
- [ ] Mark and sweep
- [ ] All the same
> That's the reason why functional languages can create objects so cheaply.
:::

:::exercise Cheney's algorithm
Memory is a list. An object at address p: `mem[p]` = number of fields n, then n fields. A field is `("ptr", address)`, or any other value. Write `copy(mem, roots)`: returns `(new memory, new roots)` with only the reachable objects, in the order of Cheney (first the objects of the roots in order, then breadth-first). Shared objects may be copied only once.

```python starter
def copy(mem, roots):
    return mem, roots
```

```python solution
def copy(mem, roots):
    new, moved = [], {}
    def move(v):
        if not (isinstance(v, tuple) and v[0] == "ptr"): return v
        p = v[1]
        if p not in moved:
            moved[p] = len(new)
            new.extend(mem[p:p + 1 + mem[p]])
        return ("ptr", moved[p])
    roots = [move(r) for r in roots]
    scan = 0
    while scan < len(new):
        n = new[scan]
        for i in range(scan + 1, scan + 1 + n): new[i] = move(new[i])
        scan += 1 + n
    return new, roots
```

```python tests
P = lambda a: ("ptr", a)
mem = [1, 99,  2, 7, P(8),  2, 0, 0,  2, 8, P(2)]                # 0: garbage; 2: (7, → 8); 5: garbage; 8: (8, → 2)
new, roots = copy(mem, [P(2), 5])
check(new == [2, 7, P(3), 2, 8, P(0)] and roots == [P(0), 5], "a circle of two, the garbage is gone")
mem = [1, "x", 2, P(0), P(0)]
check(copy(mem, [P(2)]) == ([2, P(3), P(3), 1, "x"], [P(0)]), "a shared object is copied once")
check(copy(mem, [3]) == ([], [3]), "no pointers, no memory")
```

**Line by line.** `scan` walks through the new memory; behind it everything is finished (black), between `scan` and the end lie copied objects whose fields still point to the old memory (grey). When `scan` reaches the end, no grey is left. `moved` is a dictionary here; in a real memory one writes the new address into the old object ("forwarding pointer").
:::

## 14.5 Finding memory fast

`malloc` must find a hole of the right size. A good allocator uses **size classes**: blocks of 64 KB contain only cells of one size: 16, 32, 48 … bytes. An allocation takes the next free cell of its class. Waste: a few percent. No search, no fragmentation between sizes.

**Ember's collector** ([runtime.c](https://github.com/Gokaran-Shukla/language-course/blob/main/ember/native/runtime.c)) uses a pretty combination: one mark byte per cell in a table outside. After marking, "unmarked" *means* "free". There's no sweep at all: the allocator walks along the marks and takes the next cell with a 0. The work of sweeping disappears in the allocations. (Go and the Immix family work similarly.)

**When to collect?** When as much has been allocated since the last time as was alive then (at least 64 MB). So the cost per allocated byte stays constant, no matter how large the memory is.

## 14.6 Finding the roots

The hardest question in a compiler to machine code: which registers and stack places contain *pointers*?

- **Precise**: the compiler writes tables ("at this call, slot 3 and rbx are pointers"). Necessary if objects are to be moved.
- **Conservative** (Boehm): look at every word on the stack; if it *looks like* the address of a cell, treat it as a pointer. A random number can keep garbage alive now and then, but nothing living is ever freed. No tables are needed, and it works even with code from the C compiler.

Ember chooses the second way. That's why its C and x86 back ends needn't know anything about the collector.

:::quiz multi
Which statements are right?
- [x] A conservative collector can't move objects, since a "pointer" might be a number
- [x] With tracing collectors circles are no problem
- [ ] A garbage collector prevents all memory leaks
- [x] Reference counting frees memory immediately
> Whoever puts everything into a global list and never takes it out has a leak in every language.
:::

## Challenge questions

1. **How much memory for speed?** With mark-and-sweep, L is the living memory and H the total. How does the marking cost per allocated byte depend on H/L?

:::answer Answer
Each collection costs ∝ L and frees H − L. So the cost per allocated byte is c·L/(H − L) = c/(h − 1) with h = H/L. For h = 2: c; for h = 1.1: 10 c; for h = 5: c/4. Memory buys speed; close to the limit a program with GC becomes terribly slow. That's why most collectors let the memory grow to twice the living, and why comparisons "GC against manual" always have to state the memory. Measurements from research: with three to five times the memory a good collector is as fast as malloc/free.
:::

2. **Rust does without.** How does Rust manage without a collector and without counting, and what does the programmer pay?

:::answer Answer
Every value has exactly one owner; when the owner goes out of scope, the compiler inserts the `free` at this place. References are borrowed, and the compiler proves that none lives longer than its owner. No cost at run time, no pauses, memory is freed immediately. The price: the programmer must structure data so that ownership is a tree; graphs and doubly linked lists need indices, counters or unsafe code; lifetimes become part of the signatures; learning takes longer. It's a shift of work from run time to thinking time. For systems with hard limits an excellent trade, for a script a poor one.
:::

## Plan your project: four collectors compared

A simulated memory with real addresses and four strategies, driven by the same programs: many short-lived objects, a large long-lived structure, and circles.

**What to build.** (1) A test program that works with an abstract heap (new, read, write, roots). (2) Reference counting, mark-sweep, copying, and generational copying. (3) Count the *work*: words read or written by the collector, and the longest pause. (4) Check after each run that the results are right.

**Milestones.** All give the same results; reference counting leaks with circles; generational has the least work for short-lived objects beside a large old structure.

:::answer Full solution with line-by-line explanation
```python
class Base:
    """Objects are Python lists of fields; pointers are Ref objects, so a collector can move what they mean. Work is counted in words."""
    def __init__(self, size): self.size, self.work, self.pause, self.runs, self.used, self.peak = size, 0, 0, 0, 0, 0
    def account(self, w): self.work += w; self.pause = max(self.pause, w); self.runs += 1

class Obj:
    __slots__ = ("f", "rc", "mark", "old")
    def __init__(self, f): self.f, self.rc, self.mark, self.old = f, 0, False, False

def reach(start, look=lambda o: True):
    """Everything reachable, with the number of words that were read."""
    seen, work, words = set(), [o for o in start if isinstance(o, Obj)], 0
    out = []
    while work:
        o = work.pop()
        if id(o) in seen or not look(o): continue
        seen.add(id(o)); out.append(o); words += 1 + len(o.f); work += [x for x in o.f if isinstance(x, Obj)]
    return out, words

class Counting(Base):
    name = "reference counting"
    def __init__(self, size, roots): super().__init__(size); self.roots = roots
    def new(self, f):
        o = Obj(f); self.used += 1 + len(f); self.peak = max(self.peak, self.used)
        for x in f: self.up(x)
        return o
    def up(self, x):
        if isinstance(x, Obj): x.rc += 1; self.work += 1
    def down(self, x):
        stack, w = [x], 0
        while stack:
            x = stack.pop()
            if isinstance(x, Obj):
                x.rc -= 1; w += 1
                if x.rc == 0: self.used -= 1 + len(x.f); w += len(x.f); stack += x.f
        self.work += w; self.pause = max(self.pause, w)
    def write(self, o, i, x): self.up(x); self.down(o.f[i]); o.f[i] = x
    def root(self, i, x): self.up(x); self.down(self.roots[i]); self.roots[i] = x

class Tracing(Base):
    def __init__(self, size, roots): super().__init__(size); self.roots, self.all = roots, []
    def new(self, f):
        if self.used + 1 + len(f) > self.limit(): self.collect(f)
        o = Obj(f); self.all.append(o); self.used += 1 + len(f); self.peak = max(self.peak, self.used); return o
    def limit(self): return self.size
    def write(self, o, i, x): o.f[i] = x
    def root(self, i, x): self.roots[i] = x

class MarkSweep(Tracing):
    name = "mark and sweep"
    def collect(self, extra):
        live, words = reach(self.roots + extra); self.account(words + len(self.all)); self.all = live; self.used = sum(1 + len(o.f) for o in live)      # marking + one look at every object
        if self.used > self.size * 0.8: raise MemoryError

class Copying(Tracing):
    name = "copying"
    def limit(self): return self.size // 2
    def collect(self, extra):
        live, words = reach(self.roots + extra); self.account(2 * words); self.all = live; self.used = sum(1 + len(o.f) for o in live)                  # read and write
        if self.used > self.limit() * 0.8: raise MemoryError

class Generations(Tracing):
    name = "two generations"
    def __init__(self, size, roots): super().__init__(size, roots); self.nursery, self.young, self.remembered, self.oldwords = size // 8, 0, [], 0
    def new(self, f):
        n = 1 + len(f)
        if self.young + n > self.nursery: self.minor(f)
        o = Obj(f); self.young += n; self.peak = max(self.peak, self.young + self.oldwords); return o
    def write(self, o, i, x):                                             # the write barrier
        o.f[i] = x; self.work += 1
        if o.old and isinstance(x, Obj) and not x.old: self.remembered.append(o)
    def minor(self, extra):
        start = self.roots + extra + [x for o in self.remembered for x in o.f]
        live, words = reach(start, lambda o: not o.old); self.account(2 * words + sum(len(o.f) for o in self.remembered)); self.remembered = []; self.young = 0
        for o in live: o.old = True; self.oldwords += 1 + len(o.f)
        if self.oldwords > self.size * 0.7:
            live, words = reach(self.roots + extra); self.account(2 * words); self.oldwords = sum(1 + len(o.f) for o in live)
            if self.oldwords > self.size * 0.7: raise MemoryError

def short_lived(h):                                                       # lists that are thrown away at once
    s = 0
    for r in range(3000):
        l = None
        for i in range(4): l = h.new([i + r, l]); h.root(0, l)
        while l: s += l.f[0]; l = l.f[1]
    h.root(0, None); return s
def with_old(h):                                                          # a large tree lives all the time, beside it short-lived objects
    def tree(d, slot):
        if d == 0: return h.new([1, None, None])
        a = tree(d - 1, slot); h.root(slot, a); b = tree(d - 1, slot + 1); o = h.new([1, a, b]); return o
    t = tree(9, 1); h.root(0, t)
    for i in range(1, 12): h.root(i, None)
    s = short = 0
    for r in range(30000): x = h.new([r, None]); h.root(1, x); s += x.f[0]
    objs, _ = reach([t]); return s + len(objs)
def circles(h):
    for r in range(8000): a = h.new([r, None]); h.root(0, a); b = h.new([r, a]); h.write(a, 1, b)
    return h.roots[0].f[1].f[0]

print(f"{'':22s}{'result':>10s}{'work':>9s}{'longest pause':>15s}{'collections':>13s}{'peak memory':>13s}")
for prog in (short_lived, with_old, circles):
    print(prog.__name__.replace("_", " "))
    for cls in (Counting, MarkSweep, Copying, Generations):
        h = cls(16000, [None] * 14)
        try: r = prog(h)
        except MemoryError: r = "memory full"
        print(f"  {cls.name:20s}{r!s:>10s}{h.work:9d}{h.pause:15d}{h.runs:13d}{h.peak:13d}")
```

**The model.** Objects are Python objects, but the collectors count their work in words, as they'd have in real memory. So the comparison doesn't depend on Python's own speed.

**`extra`**: the fields of the object that's just being created must count as roots too. Forgetting this is *the* classic GC bug: the collector runs in the middle of an allocation and frees what the program holds only in its hand. In Ember the conservative look at the registers takes care of it.

**Read the table.** *Short-lived*: copying and generations have almost nothing to do, since almost nothing lives; counting pays for each pointer; mark-sweep pays for each dead object. *With an old tree*: mark-sweep and copying go through the tree again and again; the generations copy it once. *Circles*: counting never gets anything back: look at its peak memory, far above the limit of 16 000 words that the others keep.

**No method wins everywhere.** The table is the reason why each language chooses differently.
:::
