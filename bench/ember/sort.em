// lambdas, generic functions, many short-lived lists
fn main() {
  var x = 12345
  let xs: [int] = []
  for _i in 0..500000 { x = (x * 1103515245 + 12345) % 2147483648; push(xs, x) }
  let ys = sort_by(xs, |a: int, b: int| a < b)
  var ok = true
  for i in 1..len(ys) { if ys[i - 1] > ys[i] { ok = false } }
  print(ok, ys[0], ys[len(ys) - 1])
}
