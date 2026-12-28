import math, numpy as np
n = 64; low = edge = 0.0
for s in range(100):
    k = 2 * math.pi * s / 100; h = np.zeros((n, n), complex)
    for i in range(n - 1): t = -1 - np.exp(-1j * k) if i % 2 == 0 else -1.0 + 0j; h[i, i + 1] = t; h[i + 1, i] = np.conj(t)
    e, v = np.linalg.eigh(h); low += e[0]; edge += abs(e[n // 2])
print(math.floor(low * 10000 + 0.5) / 10000, math.floor(edge * 10000 + 0.5) / 10000)
