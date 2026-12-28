// The part of the standard library that's written in Ember itself.
enum Option[T] { Some(T), None }
enum Result[T, E] { Ok(T), Err(E) }

fn map[T, U](xs: [T], f: fn(T) -> U) -> [U] {
  let out: [U] = []
  for x in xs { push(out, f(x)) }
  return out
}
fn filter[T](xs: [T], keep: fn(T) -> bool) -> [T] {
  let out: [T] = []
  for x in xs { if keep(x) { push(out, x) } }
  return out
}
fn fold[T, A](xs: [T], start: A, f: fn(A, T) -> A) -> A {
  var acc = start
  for x in xs { acc = f(acc, x) }
  return acc
}
fn range(a: int, b: int) -> [int] {
  let out: [int] = []
  for i in a..b { push(out, i) }
  return out
}
fn min[T: Ord](a: T, b: T) -> T { if b < a { b } else { a } }
fn max[T: Ord](a: T, b: T) -> T { if b > a { b } else { a } }
fn abs[T: Num](x: T) -> T { if x < x - x { -x } else { x } }
fn sum[T: Num](xs: [T]) -> T {
  if len(xs) == 0 { panic("sum of an empty list") }
  var s = xs[0]
  for i in 1..len(xs) { s += xs[i] }
  return s
}
fn contains[T](xs: [T], v: T) -> bool {
  for x in xs { if x == v { return true } }
  return false
}
fn reverse[T](xs: [T]) -> [T] {
  let out: [T] = []
  var i = len(xs) - 1
  while i >= 0 { push(out, xs[i]); i -= 1 }
  return out
}
fn sort_by[T](xs: [T], less: fn(T, T) -> bool) -> [T] {
  let n = len(xs)
  if n < 2 { return slice_list(xs, 0, n) }
  let a = sort_by(slice_list(xs, 0, n / 2), less)
  let b = sort_by(slice_list(xs, n / 2, n), less)
  let out: [T] = []
  var i = 0
  var j = 0
  while i < len(a) and j < len(b) {
    if less(b[j], a[i]) { push(out, b[j]); j += 1 } else { push(out, a[i]); i += 1 }
  }
  while i < len(a) { push(out, a[i]); i += 1 }
  while j < len(b) { push(out, b[j]); j += 1 }
  return out
}
fn sort[T: Ord](xs: [T]) -> [T] { sort_by(xs, |a: T, b: T| a < b) }
fn slice_list[T](xs: [T], a: int, b: int) -> [T] {
  let out: [T] = []
  for i in a..b { push(out, xs[i]) }
  return out
}
fn join(xs: [str], sep: str) -> str {
  // pairwise, so that the work grows like n log n and not like n * n
  if len(xs) == 0 { return "" }
  var parts = map(range(0, len(xs)), |i| if i == 0 { xs[i] } else { sep + xs[i] })
  while len(parts) > 1 {
    let next: [str] = []
    var i = 0
    while i + 1 < len(parts) { push(next, parts[i] + parts[i + 1]); i += 2 }
    if i < len(parts) { push(next, parts[i]) }
    parts = next
  }
  return parts[0]
}
fn split(s: str, sep: str) -> [str] {
  let out: [str] = []
  var from = 0
  var i = 0
  while i + len(sep) <= len(s) {
    if slice(s, i, i + len(sep)) == sep { push(out, slice(s, from, i)); i += len(sep); from = i } else { i += 1 }
  }
  push(out, slice(s, from, len(s)))
  return out
}
fn repeat(s: str, n: int) -> str {
  var out = ""
  for i in 0..n { out += s }
  return out
}
fn get[K, V](m: [K: V], k: K) -> Option[V] { if has(m, k) { Some(m[k]) } else { None } }
fn or_else[T](o: Option[T], other: T) -> T { match o { Some(v) => v, None => other } }
fn parse_int(s: str) -> Option[int] {
  let neg = len(s) > 0 and byte(s, 0) == 45
  let from = if neg { 1 } else { 0 }
  if len(s) == from { return None }
  var n = 0
  for i in from..len(s) {
    let d = byte(s, i) - 48
    if d < 0 or d > 9 { return None }
    n = n * 10 + d
  }
  return Some(if neg { -n } else { n })
}

// Tasks. In a native program each one is a thread of its own; the other engines run a task at once, when it's started.
struct Task[T] { handle: int, out: [T] }
fn spawn[T](f: fn() -> T) -> Task[T] {
  let out: [T] = []
  let work = || { push(out, f()) }
  let h = _thread_start(work)
  if h < 0 { work() }
  return Task(h, out)
}
fn wait[T](t: Task[T]) -> T {
  if t.handle >= 0 { _thread_join(t.handle) }
  return t.out[0]
}
// A channel: whoever sends puts a value in at the back, whoever receives takes one from the front and waits if there's none.
struct Channel[T] { items: [T], head: int, lock: int, closed: bool }
fn channel[T]() -> Channel[T] { Channel([], 0, _mon_new(), false) }
fn send[T](c: Channel[T], v: T) {
  _mon_enter(c.lock)
  push(c.items, v)
  _mon_wake(c.lock)
  _mon_leave(c.lock)
}
fn close[T](c: Channel[T]) {
  _mon_enter(c.lock)
  c.closed = true
  _mon_wake(c.lock)
  _mon_leave(c.lock)
}
fn recv[T](c: Channel[T]) -> Option[T] {
  _mon_enter(c.lock)
  while c.head == len(c.items) {
    if c.closed { _mon_leave(c.lock); return None }
    if not _mon_wait(c.lock) { panic("recv would wait forever: nothing was sent, and here tasks run one after the other") }
  }
  let v = c.items[c.head]
  c.head += 1
  if c.head > 1000 and c.head * 2 > len(c.items) { c.items = slice_list(c.items, c.head, len(c.items)); c.head = 0 }
  _mon_leave(c.lock)
  return Some(v)
}
struct Lock { id: int }
fn lock() -> Lock { Lock(_mon_new()) }
fn locked[T](l: Lock, f: fn() -> T) -> T {
  _mon_enter(l.id)
  let r = f()
  _mon_leave(l.id)
  return r
}
fn parallel_map[A, B](xs: [A], f: fn(A) -> B) -> [B] {
  let n = min(cores(), len(xs))
  if n < 2 { return map(xs, f) }
  let tasks: [Task[[B]]] = []
  for k in 0..n {
    let part = slice_list(xs, len(xs) * k / n, len(xs) * (k + 1) / n)
    push(tasks, spawn(|| map(part, f)))
  }
  let out: [B] = []
  for t in tasks { for v in wait(t) { push(out, v) } }
  return out
}
