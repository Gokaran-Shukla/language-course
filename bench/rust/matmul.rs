fn matrix(n: usize, s: f64) -> Vec<Vec<f64>> { (0..n).map(|i| (0..n).map(|j| s * (i as f64 - j as f64) * (i + j) as f64).collect()).collect() }
fn main() { let n = 500; let a = matrix(n, 1.0 / n as f64 / n as f64); let mut c = vec![vec![0.0; n]; n]; for i in 0..n { for k in 0..n { let x = a[i][k]; for j in 0..n { c[i][j] += x * a[k][j]; } } } println!("{}", c[n / 2][n / 2]); }
