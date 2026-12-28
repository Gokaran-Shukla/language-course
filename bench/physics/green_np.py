import math, numpy as np
n = 24; h = -(np.eye(n, k=1) + np.eye(n, k=-1)).astype(complex); t = -np.eye(n).astype(complex); s = 0.0
for q in range(60):
    z = complex(-4 + 8 * q / 59, 0.01) * np.eye(n); a, b, es, e = t, t.conj().T, h, h
    for _ in range(12): g = np.linalg.inv(z - e); ag = a @ g; bg = b @ g; agb = ag @ b; es = es + agb; e = e + agb + bg @ a; a = ag @ a; b = bg @ b
    s -= np.trace(np.linalg.inv(z - es)).imag / math.pi
print(math.floor(s * 10000 + 0.5) / 10000)
