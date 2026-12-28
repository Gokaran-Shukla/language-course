// every feature of the language once; all engines must print the same
struct Point { x: float, y: float }
struct Node[T] { value: T, next: Option[Node[T]] }
enum Shape { Circle(float), Rect(float, float), Empty }
enum Color { Red, Green, Blue }
enum Expr { Num(int), Add(Expr, Expr), Mul(Expr, Expr), Neg(Expr) }
fn area(s: Shape) -> float {
  match s {
    Circle(r) => 3.14159 * r * r,
    Rect(w, h) if w == h => { print("square"); w * w }
    Rect(w, h) => w * h,
    Empty => 0.0,
  }
}
fn eval(e: Expr) -> int {
  match e {
    Num(n) => n,
    Add(Num(0), b) => eval(b),
    Add(a, b) => eval(a) + eval(b),
    Mul(a, b) => eval(a) * eval(b),
    Neg(a) => -eval(a),
  }
}
fn adder(n: int) -> fn(int) -> int { |x| x + n }
fn fib(n: int) -> int { if n < 2 { n } else { fib(n - 1) + fib(n - 2) } }
fn early(xs: [int]) -> int {
  for x in xs { if x > 2 { return x } }
  -1
}
fn choose(a: int) -> str {
  let s = if a == 1 { "one" } else if a == 2 { "two" } else { return "many" }
  s + "!"
}
let names = ["pear", "apple", "fig"]
var count = 0
fn main() {
  let p = Point(1.0, 2.0)
  p.x += 2.5
  print(p, p.y, p == Point(3.5, 2.0))
  let xs = [1, 2, 3, 4, 5].map(|x| x * x).filter(|x| x % 2 == 1)
  print(xs, len(xs), xs.fold(0, |a, b| a + b), sum(xs))
  let m = ["a": 1, "b": 2]
  m["c"] = 3
  m["a"] += 10
  print(m, m["a"], has(m, "z"), get(m, "b"), get(m, "q"))
  remove(m, "b")
  print(len(m), keys(m))
  let sq: [int: float] = [:]
  for i in 0..4 { sq[i * i] = float(i) / 2.0 }
  print(sq)
  for i in 0..len(xs) { count += xs[i] }
  print("count {count} {if count > 5 { "big" } else { "small" }} {adder(3)(4)}")
  print(sort(names), sort([3.5, -1.0, 2.25]), names)
  print(area(Circle(2.0)), area(Rect(2.0, 2.0)), area(Rect(2.0, 3.0)), area(Empty))
  print([Red, Blue], Red == Blue, Circle(1.0) == Circle(1.0), Empty)
  let e = Add(Mul(Num(6), Num(7)), Neg(Add(Num(0), Num(2))))
  print(e, " = ", eval(e))
  print(fib(15), early([1, 2, 3, 4]), early([]), choose(1), choose(2), choose(3))
  print(7 / 2, -7 / 2, -7 % 3, 7 % -3, 1 << 10, -16 >> 2, 6 & 3, 6 | 3, 6 ^ 3, ~5)
  print(9223372036854775807 + 1, 0xff, 1_000_000)
  print(1.0 / 3.0, 1e100, 1e16, 123456789.125, 1e-7, 100000.0, 0.1 + 0.2, 1.0 / 0.0, -0.0, 1e15, 5e-324)
  print(int(3.99), int(-3.99), int(1e300), int(-1e300), int(0.0 / 0.0), float(3), sqrt(2.0), floor(-1.5), pow(2.0, 0.5), exp(1.0), log(10.0), sin(1.0), cos(1.0))
  let s = "héllo, wörld"
  print(len(s), slice(s, 0, 3), chars("aé€"), byte("A", 0), chr(8364), s[0], "abc" < "abd", "b" > "abc", ["q\"\n"])
  print(split("a,b,,c", ","), join(["x", "y", "z"], "-"), repeat("ab", 3), parse_int("-42"), parse_int("4x"), or_else(parse_int("7"), 0))
  print(contains(xs, 9), contains(xs, 8), reverse(xs), min(3, 2), max("a", "b"), abs(-5), abs(2.5))
  var node: Option[Node[int]] = None
  for i in 0..3 { node = Some(Node(i, node)) }
  print(node)
  var n = 0
  while true { n += 1; if n % 2 == 0 { continue }; if n > 7 { break }; print("n", n) }
  let grid = [[0; 3], [1; 3]]
  grid[0][1] = 5
  print(grid, grid[0] == [0, 5, 0], pop(grid[1]), grid)
  let fs = [adder(1), adder(10), fib]
  for f in fs { print(f(10)) }
  let ok = n > 0 and (match node { Some(q) => q.value == 2, None => false })
  print(ok, not ok, float("2.5") * 2.0)
  let k = [1, 2, 3].map(|x| { let y = x * count; y + 1 })
  print(k, str(k) == "[36, 71, 106]")
}
