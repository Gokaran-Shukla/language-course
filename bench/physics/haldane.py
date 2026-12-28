import cmath, math
N = 1000; t2 = 0.1
def lower(k1, k2, m):
    h = 1 + cmath.exp(-1j * k1) + cmath.exp(-1j * k2); d = m + 2 * t2 * (math.sin(k1) - math.sin(k2) - math.sin(k1 - k2)); h2 = h.real ** 2 + h.imag ** 2; c = d - math.sqrt(d * d + h2); s = 1 / math.sqrt(c * c + h2); return c * s + 0j, s * h.conjugate()
def link(a, b): return a[0].conjugate() * b[0] + a[1].conjugate() * b[1]
def chern(m):
    q = 2 * math.pi / N; s = 0.0; r = [lower(0.0, q * j, m) for j in range(N + 1)]
    for i in range(1, N + 1):
        n = [lower(q * i, q * j, m) for j in range(N + 1)]
        for j in range(N): s += cmath.phase(link(r[j], n[j]) * link(n[j], n[j + 1]) * link(n[j + 1], r[j + 1]) * link(r[j + 1], r[j]))
        r = n
    return math.floor(s / (2 * math.pi) * 1000 + 0.5) / 1000 + 0.0
print(chern(0.0), chern(1.0))
