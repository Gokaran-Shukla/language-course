def mul(a, n):
    c = [[0.0] * n for _ in range(n)]
    for i in range(n):
        ci, ai = c[i], a[i]
        for k in range(n):
            x, bk = ai[k], a[k]
            for j in range(n): ci[j] += x * bk[j]
    return c
n = 500; s = 1.0 / n / n
print(mul([[s * (i - j) * (i + j) for j in range(n)] for i in range(n)], n)[n // 2][n // 2])
