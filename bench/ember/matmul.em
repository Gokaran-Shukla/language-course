// three loops over lists of lists
fn matrix(n: int, seed: float) -> [[float]] { range(0, n).map(|i: int| range(0, n).map(|j: int| seed * float(i - j) * float(i + j))) }
fn mul(a: [[float]], b: [[float]]) -> [[float]] {
  let n = len(a)
  let c = range(0, n).map(|_i: int| [0.0; n])
  for i in 0..n {
    let ci = c[i]
    let ai = a[i]
    for k in 0..n {
      let x = ai[k]
      let bk = b[k]
      for j in 0..n { ci[j] += x * bk[j] }
    }
  }
  c
}
fn main() {
  let n = 500
  let a = matrix(n, 1.0 / float(n) / float(n))
  let c = mul(a, a)
  print(c[n / 2][n / 2])
}
