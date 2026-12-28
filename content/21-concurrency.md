---
title: "Doing Several Things at Once"
part: Part VIII · A Complete Language
focus: ★ Going deeper
time: 5 h
summary: Coroutines that pause and continue, a scheduler that shares the processor, channels through which they talk, async and await, and real threads on several cores with all their dangers. What a language has to offer and what the runtime does for it. Project - a runtime with thousands of light threads, channels, timers, select and deadlock detection.
---

## 21.1 Two different things

- **Concurrency**: *dealing* with many things: a server with 10 000 connections, most of them waiting.
- **Parallelism**: *doing* many things at the same moment, on several cores.

The first is a question of structure, the second of speed. One can have either without the other.

(This module builds the machinery on its own. How Ember got real threads, with a garbage collector that has to stop all of them, is the story of [Module 26](26-threads.html).)

## 21.2 Coroutines

A normal function begins, runs, ends. A **coroutine** can pause in the middle and later go on at the same place with all its variables. Python calls them generators:

```python
def count():
    n = 0
    while True:
        step = yield n            # give n away, wait; later 'step' arrives
        n += step or 1

c = count()
print(next(c), next(c), c.send(10), next(c))
```

How does a language implement that? Two ways:

- **With its own stack** ("stackful"; Go, Lua): each coroutine has its own small stack; switching = save the registers, change the stack pointer. Can pause anywhere, even deep in nested calls. In our bytecode machine: simply another list of frames!
- **As a state machine** ("stackless"; Rust, C#, JavaScript, Python): the compiler cuts the function at each `yield` and puts the variables into an object. Needs very little memory, but only the function itself can pause: therefore `async` "colours" all callers.

:::exercise By hand: a state machine
This generator: `def g(n): i = 0; while i < n: yield i; yield i * i; i += 1`. Write it as a class `G` *without* `yield`, with `__init__(self, n)` and `next(self)`, which returns the next value, and `None` when it's finished. This is what a compiler makes of it.

```python starter
class G:
    def __init__(self, n): self.n, self.i, self.state = n, 0, 0
    def next(self):
        self.i += 1
        return self.i - 1
```

```python solution
class G:
    def __init__(self, n): self.n, self.i, self.state = n, 0, 0
    def next(self):
        if self.state == 0:                       # at the head of the loop
            if self.i >= self.n: self.state = 2
            else: self.state = 1; return self.i
        elif self.state == 1:                     # behind the first yield
            v = self.i * self.i
            self.i += 1; self.state = 0
            return v
        return None                               # finished
```

```python tests
def all_of(g):
    out = []
    while (v := g.next()) is not None and len(out) < 50: out.append(v)
    return out
check(all_of(G(4)) == [0, 0, 1, 1, 2, 4, 3, 9], "the values alternate")
check(all_of(G(0)) == [], "none at all")
g = G(1); all_of(g); check(g.next() is None and g.next() is None, "finished stays finished")
a, b = G(3), G(3); a.next(); a.next(); check((a.next(), b.next()) == (1, 0), "two don't disturb each other")
```

**Line by line.** Local variables became fields, and `state` remembers at which `yield` we stopped. `self.i += 1` belongs *behind* the second yield; since nothing can happen in between that sees i, we may do it early. A compiler cuts the control flow graph at the yields: each piece becomes a state.
:::

## 21.3 A scheduler

Thousands of coroutines, one thread. The **scheduler** has a queue of those that can go on: take the first, let it run to its next pause, put it at the back.

- **Cooperative**: they pause voluntarily (at `await`, when reading, at a channel). Simple; but an endless loop blocks everything.
- **Preemptive**: the scheduler interrupts. A bytecode machine can count instructions and switch after 1000: trivial! With machine code one needs signals or checks in loops (Go did it for years without, and then had to add them).

**Waiting for the outside**: if all are waiting, the runtime asks the operating system "wake me when *any* of these 10 000 connections has something" (`epoll`, `kqueue`). That's the whole magic behind Node.js and Go's network library.

## 21.4 Talking to each other

**Shared memory**: two threads change the same variable. `n = n + 1` consists of three steps, load, add, store; if another thread gets in between, a change is lost. This is a **data race**: the result depends on chance.

:::quiz single
Two threads each execute `n = n + 1` a thousand times without protection. Which final values are possible (n = 0 at the beginning)?
- [ ] Only 2000
- [ ] 1000 or 2000
- [x] Anything from 2 to 2000
- [ ] Only even numbers
> 2? Thread A loads 0; B runs 999 rounds; A stores 1; B loads this 1 for its last round; A runs to its end; B stores 2. Unlikely, but possible.
:::

Protection: **locks** (only one may enter), **atomic instructions** (the processor does load-add-store in one piece). Danger: two threads wait for each other's lock: **deadlock**.

**Channels** (Hoare's CSP, 1978; Go): "don't communicate by sharing memory; share memory by communicating". A channel is a pipe: `send` waits until there's room, `receive` waits until something is there.

**Actors** (Erlang): each process has a mailbox and shares nothing at all. If one crashes, a supervisor starts it again.

:::exercise Find all interleavings
Threads are lists of steps; a step is `("load", register, variable)`, `("add", register, number)` or `("store", variable, register)`. Registers are private to a thread. Write `outcomes(threads)`: the set of all possible final values of the variable `"n"` (starting at 0) over all interleavings. Use memory for states already visited.

```python starter
def outcomes(threads):
    n = 0
    for t in threads:
        for s in t:
            if s[0] == "add": n += s[2]
    return {n}
```

```python solution
def outcomes(threads):
    results, seen = set(), set()
    start = (tuple(0 for _ in threads), 0, tuple(() for _ in threads))      # program counters, n, registers
    work = [start]
    while work:
        state = work.pop()
        if state in seen: continue
        seen.add(state); pcs, n, regs = state
        if all(p == len(t) for p, t in zip(pcs, threads)): results.add(n)
        for i, t in enumerate(threads):
            if pcs[i] == len(t): continue
            s = t[pcs[i]]; r = dict(regs[i]); m = n
            if s[0] == "load": r[s[1]] = n
            elif s[0] == "add": r[s[1]] += s[2]
            else: m = r[s[2]]
            work.append((pcs[:i] + (pcs[i] + 1,) + pcs[i + 1:], m, regs[:i] + (tuple(sorted(r.items())),) + regs[i + 1:]))
    return results
```

```python tests
inc = [("load", "r", "n"), ("add", "r", 1), ("store", "n", "r")]
check(outcomes([inc]) == {1}, "one thread")
check(outcomes([inc, inc]) == {1, 2}, "a change can be lost")
check(outcomes([inc * 2, inc * 2]) == {2, 3, 4}, "two rounds each: never less than 2")
check(outcomes([inc * 3, inc * 3]) == {2, 3, 4, 5, 6}, "three rounds each: still down to 2")
check(outcomes([inc, inc, inc]) == {1, 2, 3}, "three threads")
```

**Line by line.** The state of the whole system is: where is each thread, what's in memory, what's in the registers. From each state there are as many successors as there are threads that can run. A search over all of them *proves* what can happen, instead of hoping to see it in tests. This is a small **model checker**; the big ones (TLA+, SPIN) verify protocols in the same way.
:::

## 21.5 Several cores

Real threads need care everywhere in the runtime: the allocator (one per thread, otherwise all wait for each other), the garbage collector (stop all threads: how, and where?), maps and lists (who protects them?). Python long took the simplest way: one lock for everything (GIL); since version 3.13 there's a build without it.

**Processors reorder memory accesses** too: another core may see your writes in a different order. A language therefore needs a **memory model**: a contract saying what's guaranteed. Java had the first (2004), C++ followed (2011).

**Rust** prevents data races by *types*: either many readers or one writer, checked by the compiler. No other widespread language can do this at no run-time cost.

:::quiz multi
Which statements are right?
- [x] Coroutines on one thread can't have data races inside a step without a pause
- [x] `async` functions become state machines in many languages
- [ ] More threads always make a program faster
- [x] With channels a program can still have deadlocks
> If a waits for b and b for a, no channel helps. But the runtime can notice that nobody can go on, and say so.
:::

## Challenge questions

1. **Amdahl.** 5 % of a program can't be parallelised. How much faster can it become with 8, 64 and infinitely many cores?

:::answer Answer
$S(n)=1/(0.05+0.95/n)$: 8 cores: 5.9; 64: 15.4; infinitely many: 20. The serial part dominates soon. Gustafson's answer: with more cores one solves *larger* problems, for which the serial part is smaller. For runtimes this means: every global lock, every pause of a collector on one core, is such a serial part. A collector that stops all 64 cores for 2 % of the time and works on one core itself limits everything to a factor of 28.
:::

2. **What colour is your function?** In languages with `async`, only async functions can call async functions (comfortably). In Go there's no such division. What does each side pay?

:::answer Answer
Go's goroutines have their own growable stacks (2 KB at the beginning), and *every* function may pause, since a pause just switches the stack. Price: a larger runtime, switching costs somewhat more, calling C is expensive (C needs a large stack), 100 000 goroutines need at least 200 MB. async/await: a paused function is a small object, exactly as large as its variables; no runtime is prescribed, it's even usable in microcontrollers (Rust). Price: the split of the world into two colours, libraries in duplicate, and pauses are visible in the text (some call this an advantage: one sees where something else may run in between).
:::

## Plan your project: a runtime for light threads

Based on generators: `spawn`, `sleep`, channels with a buffer, `select` over several channels, join, and a clear message on deadlock. Simulated time makes it reproducible.

**What to build.** (1) Scheduler with queue and timers. (2) Channels with waiting senders and receivers. (3) `select` with a timeout. (4) Detection of deadlock with a report who waits for what. (5) Examples: a pipeline of primes, producers and consumers, the dining philosophers.

**Milestones.** Prime sieve with one coroutine per prime; 10 000 coroutines at once; the philosophers' deadlock is reported, and the corrected version runs.

:::answer Full solution with line-by-line explanation
```python
import heapq, time
from collections import deque

class Channel:
    def __init__(self, name="channel", room=0): self.name, self.room, self.items, self.senders, self.receivers, self.closed = name, room, deque(), deque(), deque(), False

class Task:
    count = 0
    def __init__(self, gen, name): Task.count += 1; self.gen, self.name, self.waits, self.done, self.result, self.joiners, self.ticket = gen, name, None, False, None, [], 0

CLOSED = "closed"
class Runtime:
    """A task is a generator. It yields requests: ("send", ch, v), ("recv", ch), ("sleep", t), ("select", [requests], timeout), ("join", task), ("spawn", gen, name), ("yield",)"""
    def __init__(self): self.ready, self.timers, self.now, self.switches, self.n, self.tasks, self.most = deque(), [], 0, 0, 0, set(), 0
    def spawn(self, gen, name="task"): t = Task(gen, name); self.tasks.add(t); self.most = max(self.most, len(self.tasks)); self.ready.append((t, None)); return t
    def wake(self, t, value): t.waits = None; t.ticket += 1; self.ready.append((t, value))        # a new ticket: old entries in queues become invalid
    def later(self, dt, t, value): self.n += 1; heapq.heappush(self.timers, (self.now + dt, self.n, t, t.ticket, value))
    @staticmethod
    def first(queue):
        while queue:
            e = queue.popleft()
            if e[0].ticket == e[1]: return e                                                       # still waiting with this ticket?
    def try_send(self, ch, v):
        if ch.closed: raise RuntimeError(f"send on the closed {ch.name}")
        r = self.first(ch.receivers)
        if r: self.wake(r[0], r[2](v)); return True
        if len(ch.items) < ch.room: ch.items.append(v); return True
        return False
    def try_recv(self, ch):
        if ch.items:
            v = ch.items.popleft(); s = self.first(ch.senders)
            if s: ch.items.append(s[2]); self.wake(s[0], s[3](None))                               # room for a waiting sender
            return True, v
        s = self.first(ch.senders)
        if s: self.wake(s[0], s[3](None)); return True, s[2]
        return (True, CLOSED) if ch.closed else (False, None)
    def close(self, ch):
        ch.closed = True
        while (r := self.first(ch.receivers)): self.wake(r[0], r[2](CLOSED))
    def attempt(self, t, req, shape):
        """Do it at once if possible; shape says how the answer looks (for select with the number of the case)"""
        if req[0] == "send":
            if self.try_send(req[1], req[2]): self.wake(t, shape(None)); return True
        else:
            ok, v = self.try_recv(req[1])
            if ok: self.wake(t, shape(v)); return True
        return False
    def park(self, t, req, shape): (req[1].senders.append((t, t.ticket, req[2], shape)) if req[0] == "send" else req[1].receivers.append((t, t.ticket, shape)))
    def step(self, t, value):
        self.switches += 1
        try: req = t.gen.send(value)
        except StopIteration as e:
            t.done, t.result = True, e.value; self.tasks.discard(t); [self.wake(j, e.value) for j in t.joiners]; return
        k = req[0]; same = lambda v: v
        if k == "yield": self.wake(t, None)
        elif k == "sleep": t.waits = f"sleeps until {self.now + req[1]}"; self.later(req[1], t, None)
        elif k == "spawn": self.wake(t, self.spawn(*req[1:]))
        elif k == "join":
            if req[1].done: self.wake(t, req[1].result)
            else: t.waits = f"waits for {req[1].name}"; req[1].joiners.append(t)
        elif k == "select":
            shapes = [(lambda v, i=i: (i, v)) for i in range(len(req[1]))]
            if any(self.attempt(t, r, s) for r, s in zip(req[1], shapes)): return
            t.waits = "waits in select for " + ", ".join(r[1].name for r in req[1]); [self.park(t, r, s) for r, s in zip(req[1], shapes)]
            if len(req) > 2: self.later(req[2], t, (-1, None))
        elif not self.attempt(t, req, same): t.waits = f"waits for {req[1].name} ({k})"; self.park(t, req, same)
    def run(self, until=None):
        while True:
            while self.ready:
                self.step(*self.ready.popleft())
                if until and until.done: return until.result
            while self.timers and self.timers[0][3] != self.timers[0][2].ticket: heapq.heappop(self.timers)       # timers that are no longer needed
            if not self.timers:
                if self.tasks: raise RuntimeError("deadlock: nobody can go on\n" + "\n".join(f"    {t.name} {t.waits}" for t in sorted(self.tasks, key=lambda t: t.name)))
                return None
            self.now = self.timers[0][0]
            while self.timers and self.timers[0][0] == self.now:
                _, _, t, ticket, v = heapq.heappop(self.timers)
                if ticket == t.ticket: self.wake(t, v)

# 1. The prime sieve of Hoare and McIlroy: every prime is a coroutine that lets pass what it doesn't divide
def numbers(out):
    n = 2
    while True: yield "send", out, n; n += 1
def sieve(p, inp, out):
    while True:
        n = yield "recv", inp
        if n % p: yield "send", out, n
def primes(count):
    ch = Channel("numbers"); yield "spawn", numbers(ch), "numbers"; found = []
    for _ in range(count): p = yield "recv", ch; found.append(p); nxt = Channel(f"after {p}"); yield "spawn", sieve(p, ch, nxt), f"filter {p}"; ch = nxt
    return found
rt = Runtime(); t = rt.spawn(primes(25), "main"); print(rt.run(until=t)); print("   ", rt.switches, "switches between tasks")

# 2. Producers, a consumer with a timeout, a buffer
def producer(name, ch, every, n):
    for i in range(n): yield "sleep", every; yield "send", ch, f"{name}{i}"
def consumer(a, b):
    got = []
    while True:
        i, v = yield "select", [("recv", a), ("recv", b)], 50
        if i < 0: return got
        got.append(v)
rt = Runtime(); a, b = Channel("a", 2), Channel("b"); rt.spawn(producer("a", a, 10, 4), "A"); rt.spawn(producer("b", b, 25, 2), "B"); t = rt.spawn(consumer(a, b), "consumer")
rt.run(); print("select:", t.result, "finished at time", rt.now)

# 3. Very many
def small(ch, i): yield "sleep", i % 100; yield "send", ch, i
def adder(ch, n):
    s = 0
    for _ in range(n): s += yield "recv", ch
    return s
rt = Runtime(); ch = Channel("sum"); t = rt.spawn(adder(ch, 10000), "adder"); [rt.spawn(small(ch, i), f"t{i}") for i in range(10000)]; c = time.perf_counter(); rt.run(); print("10000 tasks:", t.result, f"in {time.perf_counter() - c:.2f} s, {rt.most} at the same time")

# 4. The dining philosophers: a fork is a channel with one item
def philosopher(i, forks, polite):
    first, second = forks[i], forks[(i + 1) % len(forks)]
    if polite and i == 0: first, second = second, first                                             # one takes them in the other order: no circle is possible
    for _ in range(3): yield "recv", first; yield "sleep", 1; yield "recv", second; yield "sleep", 2; yield "send", second, 1; yield "send", first, 1
for polite in (False, True):
    rt = Runtime(); forks = [Channel(f"fork {i}", 1) for i in range(4)]; [f.items.append(1) for f in forks]; [rt.spawn(philosopher(i, forks, polite), f"philosopher {i}") for i in range(4)]
    try: rt.run(); print("all have eaten three times, at time", rt.now)
    except RuntimeError as e: print(e)
```

**Tickets** solve the nastiest problem of `select`: a task waits in several queues at once; as soon as one answers, all other entries must become invalid. Instead of removing them everywhere, each wake-up gives a new number; entries with an old number are skipped later.

**`try_send` / `try_recv`**: if somebody is already waiting on the other side, the value goes over directly; if there's room, into the buffer; otherwise `park`.

**Simulated time**: when nobody is ready, the clock jumps to the next timer. So the tests need no real waiting, and every run is exactly the same: a runtime that one can test.

**Deadlock** = nobody is ready, no timer is running, but tasks are left. Since every task notes what it's waiting for, the report shows the circle: philosopher 0 waits for fork 1, 1 for 2 … Real Go says "all goroutines are asleep - deadlock!".

**In your language** `yield "recv", ch` becomes a keyword or a normal function, and instead of a generator the bytecode machine keeps one list of frames per task: thirty more lines in `vm.c`.
:::
