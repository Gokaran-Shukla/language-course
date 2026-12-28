import math, numpy as np
from scipy.sparse import csc_matrix
from scipy.sparse.linalg import eigsh
w = l = 200; x = 42; R, C, V = [], [], []
for i in range(w):
    for j in range(l):
        s = i * l + j; x = (x * 1103515245 + 12345) % 2147483648; R.append(s); C.append(s); V.append(x / 2147483648 - 0.5)
        if i + 1 < w: R += [s, s + l]; C += [s + l, s]; V += [-1, -1]
        if j + 1 < l: t = -np.exp(2j * math.pi * 0.125 * i); R += [s, s + 1]; C += [s + 1, s]; V += [t, np.conj(t)]
h = csc_matrix((V, (R, C)), shape=(w * l, w * l), dtype=complex)
print(*[math.floor(v * 1000000 + 0.5) / 1000000 for v in np.sort(eigsh(h, 10, sigma=0.3, which='LM', return_eigenvectors=True)[0])])
