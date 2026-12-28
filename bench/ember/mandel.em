// pure arithmetic
fn main() {
  let n = 800
  var inside = 0
  for y in 0..n {
    for x in 0..n {
      let cr = 2.0 * float(x) / float(n) - 1.5
      let ci = 2.0 * float(y) / float(n) - 1.0
      var zr = 0.0
      var zi = 0.0
      var i = 0
      while i < 100 and zr * zr + zi * zi <= 4.0 {
        let t = zr * zr - zi * zi + cr
        zi = 2.0 * zr * zi + ci
        zr = t
        i += 1
      }
      if i == 100 { inside += 1 }
    }
  }
  print(inside)
}
