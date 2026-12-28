import math, numpy as np
w, l = 24, 25; n = w * l; h = np.zeros((n, n), complex); x = 42
for a in range(w):
    for b in range(l):
        i = a * l + b; x = (x * 1103515245 + 12345) % 2147483648; h[i, i] = x / 2147483648 - 0.5
        if a + 1 < w: h[i, i + l] = h[i + l, i] = -1
        if b + 1 < l: t = -np.exp(2j * math.pi * a / 8); h[i, i + 1] = t; h[i + 1, i] = np.conj(t)
e, v = np.linalg.eigh(h); p = (abs(v[:, 0]) ** 4).sum()
print(*[math.floor(q * 10000 + 0.5) / 10000 for q in (e[0], e[n // 2], p)])
