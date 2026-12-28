#!/usr/bin/env python3
"""NAME_orb.dat for Bloch's modern orbital moment, made from the files of a Wannier90 calculation.

    python3 orbital_data.py NAME [--fermi E] [--wannier90] [--curl] [--no-uhu]

reads  NAME_tb.dat, NAME.chk, NAME.mmn, NAME.eig, NAME.uHu (text or binary) and, if there is one, NAME.uIu
writes NAME_orb.dat with, for each lattice vector R,
    H = <n0|H|mR>, A = <n0|r|mR>, B = <n0|H (r-R)|mR> (x, y, z), C = i <d_a u|H|d_b u> - (a<->b) and F = i <d_a u|d_b u> - (a<->b)
in eV and nm. Without uHu (VASP has none) C is summed over the calculated bands only; the program says so, because that can be badly wrong.
F comes from uIu, or else from the curl of A.

The zero of energy matters! On a finite mesh the differences that give A are not exactly Hermitian (by some 0.0005 nm). B = <H r> contains the same error times the
energy, and energies in a DFT program are counted from an arbitrary zero, often 10 to 25 eV below the Fermi level: enough to turn the sign of an orbital Hall
conductivity. So B is calculated with energies from the Fermi level (--fermi, or fermi_energy in NAME.win), and the rest is added with the Hermitian A.
--wannier90 leaves this out, to reproduce postw90 digit by digit. For the same reason write uIu, not only uHu.
 Orbitals must be spinors or scalars in one cell; use_ws_distance is not used."""
import os, sys, numpy as np

def records(f):                                                            # the records of a Fortran binary file
    while True:
        h = f.read(4)
        if len(h) < 4: return
        n = int(np.frombuffer(h, '<i4')[0]); yield f.read(n); f.read(4)

class Checkpoint:
    def __init__(s, file):
        r = list(records(open(file, 'rb'))); I = lambda b: np.frombuffer(b, '<i4'); F = lambda b: np.frombuffer(b, '<f8'); Z = lambda b, *sh: np.frombuffer(b, '<c16').reshape(sh, order='F')
        s.nb = int(I(r[1])[0]); s.rec = F(r[5]).reshape(3, 3, order='F'); s.nk = int(I(r[6])[0]); s.k = F(r[8]).reshape(-1, 3); s.nn = int(I(r[9])[0]); s.nw = int(I(r[10])[0]); s.V = np.zeros((s.nk, s.nb, s.nw), complex)
        if I(r[12])[0]:                                                    # disentangled: V = (optimal subspace) x (rotation)
            inside = I(r[14]).reshape(s.nk, s.nb) != 0; many = I(r[15]); opt = Z(r[16], s.nb, s.nw, s.nk); u = Z(r[17], s.nw, s.nw, s.nk)
            for k in range(s.nk): s.V[k][inside[k]] = opt[:many[k], :, k] @ u[:, :, k]
        else: s.V = Z(r[13], s.nw, s.nw, s.nk).transpose(2, 0, 1).copy()

def pairs(file, nk, nn, nb):                                               # <u_n,k+b1| H or 1 |u_m,k+b2>, one [n, m] after the other: k, then b2, then b1
    raw = open(file, 'rb'); start = raw.read(4); raw.seek(0)
    if start[:4] == np.int32(60).tobytes() or start[:1] < b' ':
        it = records(raw); next(it); next(it)
        for b in it: yield np.frombuffer(b, '<c16').reshape(nb, nb)
    else:
        raw.readline(); raw.readline(); t = np.array(raw.read().split(), float); t = (t[::2] + 1j * t[1::2]).reshape(-1, nb, nb)
        for m in t: yield m

def main():
    name = sys.argv[1]; c = Checkpoint(name + '.chk'); nb, nk, nn, nw = c.nb, c.nk, c.nn, c.nw
    t = np.loadtxt(name + '.eig'); E = t[:, 2].reshape(nk, nb); f = open(name + '.mmn'); f.readline(); f.readline(); S = np.zeros((nk, nn, nb, nb), complex); near = np.zeros((nk, nn), int); G = np.zeros((nk, nn, 3), int)
    for k in range(nk):
        for j in range(nn):
            h = f.readline().split(); near[k, j] = int(h[1]) - 1; G[k, j] = [int(x) for x in h[2:]]; x = np.fromstring(''.join(f.readline() for _ in range(nb * nb)), sep=' '); S[k, j] = (x[::2] + 1j * x[1::2]).reshape(nb, nb).T
    b = np.array([(c.k[near[k]] + G[k] - c.k[k]) @ c.rec for k in range(nk)]) * 10                                     # 1/nm
    d = np.linalg.norm(b[0], axis=1); shells = np.unique(np.round(d, 4)); M = np.array([[sum(b[0][j, p] * b[0][j, q] for j in range(nn) if abs(d[j] - s) < 1e-3) for s in shells] for p in range(3) for q in range(3)])
    w = np.linalg.lstsq(M, np.eye(3).ravel(), rcond=None)[0]; assert np.allclose(M @ w, np.eye(3).ravel(), atol=1e-5), 'the shells of neighbours do not give a gradient'
    X = np.array([w[np.argmin(abs(shells - x))] for x in d])[None, :, None] * b; V = c.V; Vn = V[near]; Vd = V.conj().transpose(0, 2, 1); W = np.einsum('kjbc,kjcd->kjbd', S, Vn, optimize=True)
    zero = 0.0
    if '--wannier90' not in sys.argv:
        found = [l.split('=')[1].split()[0] for l in open(name + '.win') if l.strip().lower().startswith('fermi_energy') and '=' in l] if os.path.exists(name + '.win') else []
        if '--fermi' in sys.argv: zero = float(sys.argv[sys.argv.index('--fermi') + 1])
        elif found: zero = float(found[0].replace('d', 'e'))
        else: sys.exit('Give the Fermi energy: --fermi E (or fermi_energy in NAME.win), or --wannier90')
    H = np.einsum('kab,kb,kbc->kac', Vd, E, V); A = 1j * np.einsum('kjx,kab,kjbd->xkad', X, Vd, W, optimize=True); B = 1j * np.einsum('kjx,kab,kb,kjbd->xkad', X, Vd, E - zero, W, optimize=True); A = (A + A.conj().transpose(0, 1, 3, 2)) / 2; B += zero * A
    def curl(T): return np.array([1j * (T[a, q] - T[q, a]) for a, q in ((1, 2), (2, 0), (0, 1))])
    def summed(e): return np.einsum('kix,kiba,kb,kjy,kjbd->xykad', X, W.conj(), e, X, W, optimize=True)
    def exact(file):
        T = np.zeros((3, 3, nk, nw, nw), complex); it = pairs(file, nk, nn, nb)
        for k in range(nk):
            for j in range(nn):
                for i in range(nn): T[:, :, k] += np.multiply.outer(np.outer(X[k, i], X[k, j]), Vn[k, i].conj().T @ next(it) @ Vn[k, j])
        return T
    if os.path.exists(name + '.uHu') and '--no-uhu' not in sys.argv: C = curl(exact(name + '.uHu')); how = 'exact (uHu)'
    else: C = curl(summed(E)); how = 'summed over the %d calculated bands: NOT complete' % nb
    L = open(name + '_tb.dat').read().split('\n'); cell = np.array([l.split() for l in L[1:4]], float); nr = int(L[5]); weight = []; i = 6
    while len(weight) < nr: weight += [int(x) for x in L[i].split()]; i += 1
    R = np.array([L[i + 1 + q * (nw * nw + 2)].split() for q in range(nr)], int); ph = np.exp(-2j * np.pi * R @ c.k.T) / nk; back = lambda O: np.tensordot(ph, O, axes=(1, O.ndim - 3)) / np.array(weight).reshape((-1,) + (1,) * (O.ndim - 1))
    H = back(H); A = back(A); B = back(B); C = back(C); x = R @ cell / 10
    file = np.array([l.split()[2:4] for q in range(nr) for l in L[i + 2 + q * (nw * nw + 2):i + 2 + q * (nw * nw + 2) + nw * nw]], float); file = (file[:, 0] + 1j * file[:, 1]).reshape(nr, nw, nw).transpose(0, 2, 1) / np.array(weight)[:, None, None]
    assert abs(file - H).max() < 1e-4, 'NAME.chk and NAME_tb.dat belong to different calculations'
    if os.path.exists(name + '.uIu') and '--curl' not in sys.argv: F = back(curl(exact(name + '.uIu'))); hf = 'exact (uIu)'
    else: F = np.array([1j * (x[:, a, None, None] * A[:, q] - x[:, q, None, None] * A[:, a]) for a, q in ((1, 2), (2, 0), (0, 1))]).transpose(1, 0, 2, 3); hf = 'from the curl of A'
    with open(name + '_orb.dat', 'w') as o:
        o.write('orbital data for Bloch: H A(xyz) B(xyz) C(xyz) F(xyz), eV and nm; C %s; F %s\n' % (how, hf)); o.write('\n'.join(' '.join('%.10f' % v for v in r) for r in cell / 10) + '\n%d\n%d\n' % (nw, nr)); T = np.concatenate([H[:, None], A, B, C, F], axis=1)
        for q in range(nr):
            o.write('%d %d %d\n' % tuple(R[q])); t = T[q].transpose(1, 2, 0).reshape(nw * nw, 13); o.write('\n'.join(' '.join('%.7g' % v for v in np.column_stack([r.real, r.imag]).ravel()) for r in t) + '\n')
    print('B with energies from', zero, 'eV;', name + '_orb.dat', nw, 'orbitals,', nr, 'vectors R; C', how, '; F', hf)
main()
