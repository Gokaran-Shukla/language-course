---
title: "Real Threads and a Collector That Stops the World"
part: Part X · A Stronger Language
focus: ★★ Advanced
time: 7 h
summary: Module 21 built tasks and channels on one core. Now they really run at the same time. How a lambda becomes a thread, how a channel is written in the language itself with one small lock, why each thread needs an allocator of its own, and how the garbage collector brings all threads to a halt. And the true story of an error that struck once in some hundred runs. Project - a simulated machine with many cores that finds such errors by itself.
---

## 26.1 What the programmer sees

Five words are enough for most parallel programs: `spawn`, `wait`, `channel`, `send`, `recv`.

```ember
fn work(n: int) -> int { var s = 0; for i in 0..n { s += i * i % 7 }; s }

let a = spawn(|| work(20000))              // begins at once, on another core
let b = spawn(|| work(30000))
print(wait(a) + wait(b))                   // waits, and gives the results

let c: Channel[str] = channel()
let writer = spawn(|| { for i in 0..3 { send(c, "message {i}") }; close(c); 0 })
while true { match recv(c) { Some(m) => print(m), None => { break } } }

print(parallel_map([1, 2, 3, 4], |x| x * x))
```

In this page the tasks run one after the other, because a web page has only one thread for us. The result is the same. As machine code on your computer (`./ember.sh run program.em`) each `spawn` is a thread of the operating system.

**Look at the types.** `spawn(f: fn() -> T) -> Task[T]` and `wait(t: Task[T]) -> T`: nothing about threads had to be added to the checker. A task is a normal generic record, a channel too. That's the reward for closures and generics: large ideas fit into the library.

:::quiz single
Why does `spawn` get a function (`|| work(20000)`), not simply the value `work(20000)`?
- [x] The arguments of a call are calculated before the call: the work would be finished before spawn even begins
- [ ] Functions are smaller than numbers
- [ ] The type checker can't infer the value
- [ ] It's only a matter of taste
> `|| …` wraps the calculation up without doing it. Languages with a keyword for it (`go f(x)`) do the wrapping themselves.
:::

## 26.2 From a lambda to a thread

A lambda is a record: the address of its code and the captured values (Module 12). A new thread needs a function and *one* pointer. That fits exactly:

```c norun
i64 em_thread_start(i64 work) {                  // work: the pointer to the closure
    Thread *t = calloc(1, sizeof *t);
    t->work = work;
    pthread_create(&t->id, 0, thread_main, t);   // thread_main calls the code in the closure
    return (i64)t;
}
```

And where does the result go? `spawn` in the library wraps the function once more: the inner lambda writes the result into a list, and `wait` reads it from there after the thread has ended.

```ember
fn my_spawn[T](f: fn() -> T) -> [T] {      // simplified: without a thread, to see the trick
    let out: [T] = []
    let work = || { push(out, f()) }
    work()
    out
}
print(my_spawn(|| "done")[0])
```

**Channels are Ember code too.** The runtime offers only a *monitor*: a lock with a waiting room (`_mon_enter`, `_mon_leave`, `_mon_wait`, `_mon_wake`). With it `recv` reads like a sentence: enter; while the channel is empty: wait; take the first value; leave. **While, not if:** when a waiting thread wakes up, another one may have been faster.

:::exercise A channel from a monitor
Threads are generators here. `yield "wait"` means: leave the lock, sleep, and go on when somebody wakes the room (then the lock is held again). `yield "wake"` wakes *all* sleepers of the channel. Everything between two yields happens without interruption. Write `send(c, v)`, `close(c)` and `recv(c)` as generators; `c` is a dictionary with `items` (list) and `closed`. `recv` *returns* the value, or `None` when the channel is empty and closed.

```python starter
def send(c, v):
    c["items"].append(v)
    yield "wake"

def close(c):
    c["closed"] = True
    yield "wake"

def recv(c):
    if not c["items"]:
        yield "wait"
    return c["items"].pop(0)
```

```python solution
def send(c, v):
    c["items"].append(v)
    yield "wake"

def close(c):
    c["closed"] = True
    yield "wake"

def recv(c):
    while not c["items"]:
        if c["closed"]: return None
        yield "wait"
    return c["items"].pop(0)
```

```python tests
import random
def run(threads, seed):
    r = random.Random(seed); ready = [[t, None] for t in threads]; asleep = []; results = {}
    while ready:
        i = r.randrange(len(ready)); t = ready[i][0]
        try: m = next(t)
        except StopIteration as e: results[id(t)] = e.value; ready.pop(i); continue
        if m == "wait": asleep.append(ready.pop(i))
        else: ready += asleep; asleep = []
    return [results.get(id(t), "asleep for ever") for t in threads]
def maker(c, xs):
    for x in xs: yield from send(c, x)
def reader(c):
    got = []
    while (v := (yield from recv(c))) is not None: got.append(v)
    return got
def boss(c, makers):
    for m in makers: yield from m
    yield from close(c)
ok = True
for seed in range(200):
    c = {"items": [], "closed": False}; rs = [reader(c) for _ in range(3)]
    out = run(rs + [boss(c, [maker(c, [1, 2, 3]), maker(c, [4, 5, 6])])], seed)[:3]
    ok = ok and all(isinstance(o, list) for o in out) and sorted(sum(out, [])) == [1, 2, 3, 4, 5, 6]
check(ok, "three readers share six values, in 200 different orders")
c = {"items": [], "closed": False}; check(run([reader(c), close(c)], 1)[0] == [], "closed without a value: the reader ends")
c = {"items": [7], "closed": True}; check(run([reader(c)], 1)[0] == [7], "what was sent before closing still arrives")
```

**Line by line.** With `if` instead of `while`, a reader that is woken believes that something must be there; with three readers and one value, two of them are wrong. `closed` is asked only when nothing is left: what was sent before closing isn't lost. `close` must wake everybody, otherwise the last readers sleep for ever.
:::

## 26.3 An allocator for each thread

Ember programs create objects all the time. If every `new` had to take a lock, all threads would queue up there, and two cores would be slower than one.

The remedy is a **cache per thread**: each thread owns, for every size, a chain of free cells. Taking one needs no lock, because nobody else touches this chain. Only when it's empty does the thread go to the common store, take the lock *once*, and fetch a whole block of 64 KB. For small objects that's one lock for some thousand allocations. All fast allocators work so: tcmalloc, jemalloc, mimalloc, and the one of Go.

Every thread finds its cache through a **thread-local** variable: the same name, but another place in memory for each thread. On x86-64 a register (`fs`) points to this area, so an access costs hardly more than a global variable.

:::quiz multi
What do caches per thread cost?
- [x] Memory: free cells in the cache of one thread can't be used by the others
- [x] The collector has to know and empty all caches
- [ ] Every allocation needs an atomic instruction
- [ ] Objects can't be given to other threads
> An object belongs to nobody. Only the *free* cells are divided among the threads.
:::

## 26.4 Stop the world

The collector marks everything that can be reached, from the stacks and the global variables (Module 14). While it's looking, no other thread may change a pointer. The simplest solution, still used at least for short phases by nearly all collectors: **all threads stand still.**

How does one stop a thread that is in the middle of a loop?

| Way | Idea | Price |
|---|---|---|
| Safe points | the compiler puts "shall I stop?" into each loop and function | a little time always |
| Signals | the operating system interrupts the thread | needs care: it can be *anywhere* |
| One big lock | only one thread runs at all (Python for a long time) | no speed-up |

Ember's native runtime uses signals (SIGUSR1), so loops stay as fast as before. The thread that needs a collection sends the signal to all others. Each one saves its registers on its stack, notes where its stack ends, counts itself as **parked**, and waits. When all are parked, the collector looks through every stack; then it lets them go.

**The delicate place**: the signal arrives while a thread is *in the allocator*, with a half-changed chain. If the collector looked at it now, it would see nonsense. So the allocator sets a flag `busy` first. The signal handler sees it, notes only "a stop is wanted" (`pending`), and returns; the allocator finishes, sees the note, and parks then.

:::exercise How long until the world stands still?
A thread is described by a text: one character for each tick, `.` = normal code, `b` = busy in the allocator. The signal reaches all threads at tick `s`. A thread parks at the first tick `>= s` at which it isn't busy; a thread whose text has ended by then no longer runs and isn't waited for. Write `stop(threads, s)`: the tick at which all are parked (or `s`, if none is running), and the list of the ticks at which each one parked (`None` for those that had ended).

```python starter
def stop(threads, s):
    return s, [s for t in threads]
```

```python solution
def stop(threads, s):
    parked = []
    for t in threads:
        rest = t[s:]
        n = len(rest) - len(rest.lstrip("b"))
        parked.append(None if n == len(rest) else s + n)
    return max([p for p in parked if p is not None], default=s), parked
```

```python tests
check(stop(["......", "......"], 2) == (2, [2, 2]), "nobody is busy: at once")
check(stop(["..bbb..", "......."], 2) == (5, [5, 2]), "one has to finish its allocation")
check(stop(["...", "....bb.."], 5) == (6, [None, 6]), "a thread that has ended isn't waited for")
check(stop(["..", "."], 5) == (5, [None, None]), "nobody runs")
check(stop(["bbbb", "...."], 1) == (1, [None, 1]), "ends while busy")
check(stop(["..b.b.b."], 3) == (3, [3]), "between two allocations")
```

**Line by line.** From the moment of the signal we skip the `b`s; the first other character is the parking place. The world stands still when the *slowest* has parked: that's why everything done with the flag set must be short. A thread that waits for the disk while busy would make all others wait.
:::

**Threads that sleep** (in `recv`, in `wait`) don't run Ember code, so nobody needs to stop them. But their stacks contain pointers. Before sleeping they note the end of their stack, as if they had parked in advance.

## 26.5 The error that struck once in some hundred runs

This is a true story from the making of this course. All tests were green. Then a stress test ran the same program with eight threads some hundred times, with a collection after every few kilobytes. One run crashed.

The cause was this gap:

```text
thread A: spawn(work)        creates the record Thread with malloc, and writes the closure into it
          ...                the compiler no longer needs 'work': its register is used again
thread B:                    needs memory: stop the world, mark
          ...                Thread isn't in the list yet, and malloc'ed memory isn't searched
                             → nobody knows the closure → its cell is given back
thread A: puts Thread into the list, starts it → the code pointer is rubbish
```

Between the line that writes the closure into the record and the line that puts the record into the list, the only pointer lay in a place that the collector doesn't search. Three machine instructions long. The repair is one line: a variable `volatile i64 seen = work`, which forces the compiler to keep a copy on the stack until the record is in the list.

**What can be learned from it:**

1. The question for a collector is always: *is there a moment at which the only pointer to an object lies somewhere I don't look?*
2. Such errors aren't found by thinking alone, and not by normal tests. **Make the rare event frequent**: collect at every opportunity, start many threads, run it hundreds of times.
3. **Poison** freed memory (fill it with a strange pattern): then an error shows up at once instead of much later.

:::quiz single
Why is "it ran 100 times without an error" no proof for a parallel program?
- [x] The order of steps is different in every run; the bad order may simply not have come up yet
- [ ] Computers make random errors
- [ ] 100 is too few for sorting programs
- [ ] The compiler changes the program each time
> With an error probability of 1 in 200, a series of 100 good runs has a chance of 60 %.
:::

## 26.6 What is gained

On the machine that built this course, with two cores, a program of independent calculations ran 1.94 times as fast with two tasks as with one. Memory-hungry programs gain less, because all stand still during a collection. The large runtimes work here for decades: marking with several threads at once, marking while the program runs (Go, ZGC), an own small heap per thread (OCaml 5, Erlang).

**Data races stay possible** in Ember: two tasks may write to the same list. `locked(l, || …)` protects them, but nobody forces you to use it. Rust's checker does (a value has one owner), Erlang and JavaScript forbid common memory altogether. That's a decision for *your* language.

## Challenge questions

1. **Deadlock.** Ember stops with "deadlock, every task is waiting for another one" when nothing can go on any more. How can the runtime know this without understanding the program?

:::answer Answer
It counts. Each thread that lies down in a waiting room lowers the number of running threads by one. If this number reaches zero while threads still exist, nobody is left who could wake anybody: only a running thread can send or leave a lock. The last one that wants to lie down notices it and reports. This finds only *complete* standstill: if two threads block each other while a third calculates on, the number doesn't become zero. For that one needs the graph "who waits for whom" and a search for circles, as databases do it. And threads that wait for input or for a clock must not be counted as asleep, because the world outside can wake them.
:::

2. **Why not signals for everything?** The JVM, Go and .NET use safe points in the compiled code instead of (or besides) signals. What do they gain?

:::answer Answer
Ember's collector is *conservative*: it takes every word on the stack that looks like the address of an object for a pointer. So it may stop a thread at any instruction. The price: it can't move objects (it would have to change the word, and perhaps that's just a number), and now and then a number keeps an object alive. An *exact* collector knows for each place on the stack whether it's a pointer: from tables that the compiler writes. Such tables for *every* instruction would be huge, so they're written only for certain places, the safe points, and threads must be stopped exactly there. In return objects can be moved, which allows generations and compaction. Go does both since version 1.14: signals to interrupt long loops, and tables for nearly all instructions.
:::

## Plan your project: a machine with many cores, in slow motion

Real threads show an error once in hundreds of runs. A simulation shows it in a second, and always again: because it decides itself which core makes the next step.

**What to build.** (1) Threads as generators that yield after every small step. (2) A heap with a cache of free cells per thread. (3) A collector that stops the world, respects `busy`, and searches the stacks and the list of threads. (4) `spawn` with the gap from section 26.5, and a repaired version. (5) A search through many random orders that reports the first bad one.

**Milestones.** Without the gap 400 orders are fine; with the gap the search finds a bad one and prints the seed; the same seed shows the same error again; forgetting the caches in the collector is found, too.

:::answer Full solution with line-by-line explanation
```python
import random

class Broken(Exception): pass

class Machine:
    def __init__(self, seed, cells=12, spawn_ok=True, busy_ok=True):
        self.r = random.Random(seed); self.heap = [None] * cells; self.store = list(range(cells)); self.threads = []; self.listed = []; self.spawn_ok, self.busy_ok = spawn_ok, busy_ok
        self.world = None; self.collections = 0; self.trace = []
    # ---- the heap: a cell is None (free) or a list of references to other cells
    def new(self, me, *refs):
        me.busy = True
        if not me.cache:                                                    # fetch some cells from the common store
            if len(self.store) < 2: me.busy = False; yield from self.collect(me); me.busy = True
            if not self.store: raise Broken("out of memory")
            me.cache = [self.store.pop() for _ in range(min(2, len(self.store)))]
        c = me.cache[-1]; yield                                             # half done: the cell is still in the chain, and will be taken in the next step
        if not me.cache or me.cache[-1] != c: raise Broken("the chain of free cells was changed in the middle of an allocation")
        me.cache.pop(); self.heap[c] = list(refs); me.regs.append(c); me.busy = False; yield
        return c
    def use(self, c):
        if self.heap[c] is None: raise Broken(f"cell {c} is used, but it was given back")
        return self.heap[c]
    # ---- stop the world, mark, sweep
    def collect(self, me):
        while self.world is not None: yield                                 # somebody else is collecting: I'm parked
        self.world = me; me.regs = me.regs[-8:]
        while any(t.alive and t is not me and t.busy and self.busy_ok for t in self.threads): yield "stop"
        seen, todo = set(), [c for t in self.threads if t.alive or t in self.listed for c in t.stack + (t.regs if t.alive else [])] + [t.work for t in self.listed if t.work is not None]
        while todo:
            c = todo.pop()
            if c not in seen and self.heap[c] is not None: seen.add(c); todo += self.heap[c]
        for t in self.threads: t.cache = []                                 # the caches are thrown away; their cells are free like all others
        self.heap = [h if i in seen else None for i, h in enumerate(self.heap)]; self.store = [i for i, h in enumerate(self.heap) if h is None]
        self.collections += 1; self.world = None; yield
    # ---- threads
    def spawn(self, me, body, payload):
        work = yield from self.new(me, payload); t = Thread(body)
        t.work = work                                                       # the only pointer is now in the record of the thread ...
        if not self.spawn_ok: me.regs.remove(work)                          # ... because the compiler uses the register for something else
        yield; yield
        self.listed.append(t); self.threads.append(t); t.gen = body(self, t); t.alive = True; yield
        return t
    def run(self, main):
        m = Thread(main); self.threads.append(m); self.listed.append(m); m.gen = main(self, m); m.alive = True; steps = 0
        while any(t.alive for t in self.threads):
            can = [t for t in self.threads if t.alive and (self.world is None or t is self.world or t.busy and self.busy_ok)]
            t = self.r.choice(can); steps += 1; self.trace.append(self.threads.index(t))
            try: next(t.gen)
            except StopIteration: t.alive = False; t.work = None; t.stack = []; t.regs = []
        return steps

class Thread:
    def __init__(self, body): self.body, self.stack, self.regs, self.cache, self.busy, self.alive, self.work, self.gen = body, [], [], [], False, False, None, None

# ---- the program: a chain of threads, each builds a small list and checks it
def worker(m, me):
    me.stack.append(m.use(me.work)[0]); me.work = None                      # the parameter
    head = me.stack[0]
    for _ in range(20):
        c = yield from m.new(me, head); me.regs = [c]; me.stack[0] = head = c if len(chain(m, c)) < 3 else m.use(c)[0]
    chain(m, head)
def chain(m, c):
    out = [c]
    while m.use(c): c = m.use(c)[0]; out.append(c)
    return out
def main(m, me):
    for _ in range(4):
        p = yield from m.new(me); me.stack = [p]; me.regs = []
        yield from m.spawn(me, worker, p); me.regs = []

def search(n, **how):
    """Tries n orders. Returns the first bad seed with its message, or the number of good runs."""
    gc = 0
    for seed in range(n):
        m = Machine(seed, cells=34, **how)
        try: m.run(main); gc += m.collections
        except Broken as e: return f"seed {seed}: {e} (after {len(m.trace)} steps)"
    return f"{n} orders are fine, with {gc} collections"

print("correct:            ", search(400))
bad = search(4000, spawn_ok=False); print("the gap in spawn:   ", bad)
again = Machine(int(bad.split()[1][:-1]), cells=34, spawn_ok=False)
try: again.run(main)
except Broken as e: print("the same seed again:", e, "| last steps by the threads", again.trace[-8:])
print("busy is ignored:    ", search(4000, busy_ok=False))
```

**`yield` is the clock.** Between two yields nothing can interrupt a thread; so every place where something could go wrong needs a yield. That's the art of such models: too few, and the error can't happen.

**`run`** chooses at random who makes the next step. The random numbers come from a seed: a bad order can be repeated as often as you like, with more output each time. With real threads that's hardly possible.

**While the world stands still** (`self.world`) only the collector may run, and those threads that are still `busy`. Without this exception the collector would wait for ever for a thread that isn't allowed to finish.

**`spawn_ok=False`** removes the pointer from the registers before the thread is in the list: exactly the gap. The object is freed, and later `use` finds an empty cell. In a real program there would be no message, but wrong data or a crash somewhere else.

**`busy_ok=False`** collects without waiting for the allocators: a thread has read the first cell of its chain, the collector throws the chain away, and the thread goes on with old knowledge.

**Tools for real programs** follow the same idea: ThreadSanitizer (C, C++, Go), Loom (Rust), CHESS, rr with its "chaos mode". They control or watch the order instead of hoping for luck.
:::
