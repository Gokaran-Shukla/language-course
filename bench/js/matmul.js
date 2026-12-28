function mul(a, n) { const c = a.map(() => new Array(n).fill(0)); for (let i = 0; i < n; i++) for (let k = 0; k < n; k++) { const x = a[i][k], ci = c[i], bk = a[k]; for (let j = 0; j < n; j++) ci[j] += x * bk[j]; } return c; }
const n = 500, s = 1 / n / n, a = Array.from({ length: n }, (_, i) => Array.from({ length: n }, (_, j) => s * (i - j) * (i + j))); console.log(mul(a, n)[n / 2][n / 2]);
