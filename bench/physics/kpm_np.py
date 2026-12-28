import math, numpy as np
L = 200; seed = 7
def rnd():
    global seed; seed = (seed * 1103515245 + 12345) & 2147483647; return seed / 2147483648.0
w = np.array([rnd() - 0.5 for _ in range(L * L)]).reshape(L, L); r = np.array([-1.0 if rnd() < 0.5 else 1.0 for _ in range(L * L)]).reshape(L, L)
def H(v): return 0.2 * (w * v - np.roll(v, 1, 0) - np.roll(v, -1, 0) - np.roll(v, 1, 1) - np.roll(v, -1, 1))
a, b = r, H(r); mu = [(r * a).sum(), (r * b).sum()]
for k in range(2, 512): a, b = b, 2 * H(b) - a; mu.append((r * b).sum())
print(float(math.floor(mu[0])), math.floor(mu[2] * 1000) / 1000, math.floor(mu[511] * 1000) / 1000)
