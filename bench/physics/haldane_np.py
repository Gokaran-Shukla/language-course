import numpy as np
N = 1000; t2 = 0.1
def chern(m):
    k = 2 * np.pi / N * np.arange(N + 1); k1, k2 = np.meshgrid(k, k, indexing="ij"); h = 1 + np.exp(-1j * k1) + np.exp(-1j * k2); d = m + 2 * t2 * (np.sin(k1) - np.sin(k2) - np.sin(k1 - k2)); h2 = abs(h) ** 2; c = d - np.sqrt(d * d + h2); s = 1 / np.sqrt(c * c + h2)
    v = np.stack([c * s, s * h.conj()]); L = lambda a, b: (a.conj() * b).sum(0); r, n = v[:, :-1], v[:, 1:]
    x = np.angle(L(r[..., :-1], n[..., :-1]) * L(n[..., :-1], n[..., 1:]) * L(n[..., 1:], r[..., 1:]) * L(r[..., 1:], r[..., :-1])).sum()
    return float(np.floor(x / (2 * np.pi) * 1000 + 0.5) / 1000 + 0.0)
print(chern(0.0), chern(1.0))
