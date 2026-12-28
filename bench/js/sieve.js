const n = 20000000, p = new Array(n + 1).fill(true); let c = 0; for (let i = 2; i <= n; i++) if (p[i]) { c++; for (let j = i * i; j <= n; j += i) p[j] = false; } console.log(c);
