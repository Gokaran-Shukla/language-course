---
title: "From Wannier90 to the Hall Effects"
part: Part X · A Stronger Language
focus: ★★ Advanced
time: 9 h
summary: The language does real research work. Berry curvature, and the anomalous, spin and orbital Hall conductivities of a material, directly from a Wannier90 file, in 200 lines of Bloch. How to get velocities and operators right, how a sum over a million k-points becomes fast, and above all how one makes sure that the numbers are true - against Wannier90 itself, against a second program, against symmetry and against publications. The orbital moment beyond the atoms, after three papers of 2026. Project - the quantum spin Hall effect, calculated in two independent ways.
---

## 31.1 What is calculated?

An electric field in the direction $y$ drives a current in the direction $x$: the Hall effect. Even without a magnetic field the electrons can do this by themselves, because of the geometry of their states. Depending on *what* flows, it's called

- **anomalous** Hall effect: charge flows (in magnets),
- **spin** Hall effect: spin flows, but no charge (large in platinum),
- **orbital** Hall effect: orbital angular momentum flows.

One formula covers all three. For an operator $O$ (1, $S_z$ or $L_z$) with the current $j=\frac12(Ov_x+v_xO)$:

$$\sigma_{xy}^{O}=-\frac{e^2}{\hbar}\frac1{VN_k}\sum_{\mathbf k,\,n\ \text{occ.}}\ \sum_{m\neq n}\frac{2\,\mathrm{Im}\,\langle n|j|m\rangle\langle m|\hbar v_y|n\rangle}{(E_n-E_m)^2+\eta^2}$$

In Bloch the whole calculation for platinum looks like this:

```bloch
let m = material("Pt_tb.dat")                                    // a sample from the Wannier90 project
let shells = ["s", "p", "d"]
let Sz = spin(m, 2, "interleaved")
let Lz = moment(m, shells, 2, "interleaved")
let E = linspace(8.0, 24.0, 81)
let h = hall(m, [Sz, Lz], 0, 1, [10, 10, 10], E, 0.1)            // x, y, mesh, Fermi energies, broadening
plot("Pt: spin (red) and orbital (blue) Hall conductivity, hbar/e S/cm", E, h.values)
print("Fermi energy for 10 electrons:", fermi_energy(h, 10.0))
```

A mesh of 10 × 10 × 10 is enough for a first impression; for publications one needs 60³ and more. All chemical potentials come at once: each state contributes from its own energy on, so one collects the contributions in bins and adds them up at the end.

## 31.2 Velocities

$H(\mathbf k)=\sum_{\mathbf R}e^{i\mathbf k\cdot\mathbf R}H(\mathbf R)$, so the derivative seems easy: a factor $i\mathbf R$ under the sum. But the Wannier functions aren't points. Inside of a cell, an orbital and its neighbour are connected by the position operator, $\mathbf A_{nm}=\sum_{\mathbf R}e^{i\mathbf k\cdot\mathbf R}\langle 0n|\mathbf r|\mathbf Rm\rangle$, and the true velocity is

$$\hbar\mathbf v_{nm}=\Big(U^\dagger\frac{\partial H}{\partial\mathbf k}U\Big)_{nm}+i(E_n-E_m)\,(U^\dagger\mathbf AU)_{nm}$$

The file `seedname_tb.dat` (`write_tb = true` in Wannier90) contains the cell, $H(\mathbf R)$ *and* the positions. With `seedname_hr.dat` alone the second term is missing: `material_from(wannier("name_hr.dat"), cell)`.

Is that important? For platinum, on a mesh of 60³:

| At $E=18.0$ eV | with positions | without |
|---|---|---|
| spin Hall conductivity | 2226 | 2212 |
| **orbital Hall conductivity** | **630** | **2893** |

(in $\hbar/e$ S/cm). The spin Hall effect hardly notices; the orbital one changes by a factor of more than four! Between $p$ and $d$ orbitals of the *same* atom $\mathbf r$ is large, and $L$ is sensitive to exactly this mixing. The same strong reduction in platinum was published in 2023 by Go and co-workers ([arXiv:2309.13996](https://arxiv.org/abs/2309.13996)): from about 3000 to 144 at the Fermi energy. They warn themselves not to trust the exact value, because the curve is very steep there. Ours shows it: 1220 at 17.9 eV, 279 at 18.1 eV.

:::quiz single
You calculate an orbital Hall conductivity from a `_hr.dat` file only. What should you say when you publish the number?
- [x] That the matrix elements of the position between the Wannier functions are left out, and that this can change the result by a large factor
- [ ] Nothing: the file contains the complete information
- [ ] That the mesh was fine enough
- [ ] That the spin Hall conductivity is wrong as well
> The bands are exact without the positions, the response isn't. For the spin part the error is small here, but nobody guarantees it for other materials.
:::

## 31.3 Operators, and a test for the order of the orbitals

$S_z$ is half a Pauli matrix for each orbital, *if* the Wannier functions have pure spins. $L_z$ is known for atomic orbitals: in the order of Wannier90 ($p_z,p_x,p_y$ and $d_{z^2},d_{xz},d_{yz},d_{x^2-y^2},d_{xy}$) for example $L_z|p_x\rangle=i|p_y\rangle$. So one needs atom-like Wannier functions (`num_iter = 0`), not maximally localised hybrids. Taking $L$ only inside of each atom is called **atom-centred approximation**.

But in which *order* do spins and orbitals stand in the file? Wannier90 with Quantum ESPRESSO writes up, down, up, down …; some programs first all ups. A wrong guess gives numbers that look perfectly normal. So let the material itself answer: spin–orbit coupling on an atom is $\lambda\,\mathbf L\cdot\mathbf S$ with a *positive* λ.

```bloch
let m = material("Pt_tb.dat")
for layout in ["interleaved", "blocks"] {
    let c = spin_orbit(m, ["s", "p", "d"], "d", layout)
    print(layout, " lambda =", c.lambda, "eV,  explained:", c.share)
}
```

`explained: 0.99999` says: the spin-mixing part of the on-site matrix *is* λ L·S. This one line checks the order of the orbitals, the order of the spins, and the sign of $L$. For the 5d electrons of platinum λ ≈ 0.59 eV comes out, a reasonable value.

:::exercise Real orbitals
Build $L_z$ and $L^2$ for a shell with angular momentum `l` (1 or 2) in the basis of the real orbitals of Wannier90: first $m=0$, then for $m=1\dots l$ the pairs (cosine, sine): $c_m=\frac1{\sqrt2}(|{-m}\rangle+(-1)^m|m\rangle)$ and $s_m=\frac i{\sqrt2}(|{-m}\rangle-(-1)^m|m\rangle)$. Write `real_basis(l)`: the matrix whose columns are the real orbitals, with rows $m=-l\dots l$; and `lz(l)`: $L_z$ in the real basis. (For p this gives the order z, x, y.)

```python starter
import numpy as np

def real_basis(l):
    return np.eye(2 * l + 1, dtype=complex)

def lz(l):
    return np.diag(np.arange(-l, l + 1)).astype(complex)
```

```python solution
import numpy as np

def real_basis(l):
    c = np.zeros((2 * l + 1, 2 * l + 1), complex)
    c[l, 0] = 1
    for m in range(1, l + 1):
        sign, h = (-1) ** m, 1 / np.sqrt(2)
        c[l - m, 2 * m - 1], c[l + m, 2 * m - 1] = h, sign * h
        c[l - m, 2 * m], c[l + m, 2 * m] = 1j * h, -1j * sign * h
    return c

def lz(l):
    c = real_basis(l)
    return c.conj().T @ np.diag(np.arange(-l, l + 1)) @ c
```

```python tests
near = lambda a, b: np.allclose(a, b, atol=1e-12)
for l in (1, 2):
    c = real_basis(l); check(near(c.conj().T @ c, np.eye(2 * l + 1)), f"l = {l}: the new orbitals are orthonormal")
    check(near(lz(l), lz(l).conj().T) and near(np.linalg.eigvalsh(lz(l)), np.arange(-l, l + 1)), f"l = {l}: the eigenvalues stay")
    check(near(lz(l).real, 0), f"l = {l}: purely imaginary, as for all real orbitals")
check(near(lz(1)[2, 1], 1j), "Lz |px> = i |py>")
check(near(lz(2)[4, 3], 2j) and near(lz(2)[2, 1], 1j), "Lz |x2-y2> = 2i |xy>, Lz |xz> = i |yz>")
```

**Line by line.** A real orbital mixes $m$ and $-m$, the factor $(-1)^m$ comes from the usual phase of the spherical harmonics. $L_z$ between *real* functions must be imaginary: $L=-i\hbar\,\mathbf r\times\nabla$. That's also why its average in a real orbital is zero: "quenched". Only the mixing by spin–orbit coupling, or a current, brings it to life.
:::

## 31.4 A fast sum

For each of 216 000 k-points one needs $H$, two derivatives and two position matrices, each a sum over 93 vectors R with 18 × 18 numbers. Done naively, this costs far more than diagonalising. The trick:

$$\sum_{R_1R_2R_3}e^{2\pi i(k_1R_1+k_2R_2+k_3R_3)}H(R)=\sum_{R_3}e^{2\pi ik_3R_3}\Big[\sum_{R_2}e^{2\pi ik_2R_2}\Big[\sum_{R_1}e^{2\pi ik_1R_1}H(R)\Big]\Big]$$

The inner bracket is calculated once for each $k_1$, the next one once for each pair $(k_1,k_2)$; in the innermost loop only the few values of $R_3$ remain. The function `squeeze` carries out one of these sums; `hall` calls it three times, one in each loop. And since the slices $k_1$ don't need each other, `parallel_map` divides them among the cores.

With two cores: 48 s for 60³ points, three operators and 201 Fermi energies.

:::exercise Collect in bins
State `n` with energy `e[n]` contributes `w[n]` to the conductivity at all Fermi energies $\mu\ge e_n$. Write `scan(e, w, mus)` for rising `mus`: the list of sums for each μ, in one walk over the states (not one per μ). Use a binary search (`bisect`).

```python starter
def scan(e, w, mus):
    return [sum(w) for mu in mus]
```

```python solution
from bisect import bisect_left

def scan(e, w, mus):
    bins = [0.0] * (len(mus) + 1)
    for energy, x in zip(e, w):
        bins[bisect_left(mus, energy)] += x
    out, s = [], 0.0
    for b in bins[:-1]:
        s += b
        out.append(s)
    return out
```

```python tests
import random, time
check(scan([1.0, 2.0, 3.0], [10, 20, 30], [0.5, 1.0, 2.5, 9.0]) == [0, 10, 30, 60], "a state counts from its own energy on")
r = random.Random(1); e = [r.random() for _ in range(20000)]; w = [r.random() - 0.5 for _ in e]; mus = [i / 500 for i in range(501)]
t = time.perf_counter(); s = scan(e, w, mus); t = time.perf_counter() - t
check(all(abs(s[i] - sum(x for y, x in zip(e, w) if y <= mus[i])) < 1e-9 for i in (0, 77, 250, 500)), "the same as adding up directly")
check(t < 1.0, "fast enough for 20 000 states and 501 energies")
check(scan([5.0], [1], [1.0, 2.0]) == [0, 0], "above all Fermi energies")
```

**Line by line.** `bisect_left` finds the first μ that isn't below the energy: from there on the state is occupied. The last bin collects what lies above everything and is thrown away. Cost: states · log(energies) instead of states · energies. So a scan with 500 energies costs hardly more than a single one.
:::

## 31.5 Is it true?

A number from an own program is worth nothing until something independent agrees. For this module four different things were compared.

**1. Wannier90 itself.** Its companion `postw90` calculates the spin Hall conductivity. The same DFT data, mesh 40³, broadening 0.05 eV:

| Energy (eV) | Wannier90 | Bloch |
|---|---|---|
| 15.0 | −598 | −615 |
| 16.0 | −414 | −418 |
| 17.5 | 829 | 805 |
| 18.0 | 2258 | 2224 |
| 18.5 | 1559 | 1541 |
| 19.0 | 881 | 869 |
| 20.0 | 425 | 415 |

Close, but not equal: the difference must have a *reason*. Wannier90 uses the true spin matrices from the DFT; Bloch assumes pure spins. Looking at the true ones: 0.985 to 0.9996 in place of 1. That fits one or two per cent.

**2. Iron.** For the anomalous Hall effect no such approximation is needed. In the test data of Wannier90 the position terms are zero, so the comparison is made without them. Wannier90: 1222.151 (mesh 10³) and 861.781 S/cm (30³); Bloch: 1222.154 and 861.780. Six digits: the formula, the units and the sign are right.

**3. A second program.** The same formula in 25 lines of NumPy, with $L$ typed in by hand: spin and orbital part of platinum agree to four digits, the rounding of the input file.

**4. Exact statements.** Platinum isn't magnetic: the anomalous part must vanish. It does: $10^{-6}$. In a cubic crystal $\sigma^z_{xy}=\sigma^x_{yz}=\sigma^y_{zx}=-\sigma^z_{yx}$: 2301, 2305, 2297, 2301. And a Chern insulator must give a whole number:

```bloch
let m = material_from(wannier("haldane_hr.dat"), [[0.246, 0.0, 0.0], [-0.123, 0.21304, 0.0], [0.0, 0.0, 1.0]])
let E = linspace(-3.5, 3.5, 141)
let h = anomalous_hall(m, 2, [60, 60, 1], E, 0.01)               // axis 2: sigma_xy
plot("Haldane model: sigma_xy in e^2/h over the Fermi energy", E, [map(h.values[0], |s| quanta(s, 1.0))])
print("in the gap:", quanta(h.values[0][70], 1.0))
```

:::quiz multi
Your new program and an established one differ by 1.5 %. Which reactions are sensible?
- [x] Look for a reason, and check whether *it* explains the size of the difference
- [x] Compare a case in which this reason can't play a role
- [ ] 1.5 % is good enough, go on
- [ ] Multiply the own result by 1.015
> An unexplained small difference is often the visible tip of an error that's large elsewhere. Here iron was the case without the approximation: and there six digits agree.
:::

## 31.6 The moment beyond the atoms

So far $L$ lived *inside* each atom (the "atom-centred approximation", ACA). But an electron can also circle *between* atoms. The operator $\mathbf r\times\mathbf p$ sees both; the trouble is that $\mathbf r$ has no limits in an endless crystal. Three papers of 2026 show ways out, and Bloch has them all.

**First step: a sum over bands.** Replace the position by velocities, $\mathbf r_{nl}=i\hbar\mathbf v_{nl}/(E_l-E_n)$, and leave out the terms $l=n$ that would be infinite. The result is Eq. (F3) of Lee and others, which is also Eq. (17) of Cysne, Souza and Rappoport:

$$L^z_{nm}=\frac{i\,m_e}{2}\Big[\sum_{l\ne n}\frac{(\mathbf v_{nl}\times\mathbf v_{lm})_z}{E_l-E_n}+\sum_{l\ne m}\frac{(\mathbf v_{nl}\times\mathbf v_{lm})_z}{E_l-E_m}\Big]$$

It needs only the `_tb.dat` file:

```bloch
let m = material("Pt_tb.dat"); let k = [0.31, 0.17, 0.05]
let p = at_point(m, k, [0, 1, 2])
let L = f3(p.e, [p.v[0], p.v[1]], 0.02)                           // the last number is a broadening in eV
print("hermitian to", size_of(L - dagger(L)))
for n in 0..6 { print("state {n}: E = {p.e[n]} eV, L_z = {L.re[n * 18 + n]}") }
```

**The sign.** Papers write $e$ for the charge of the electron or for its amount, and a formula can change its sign with it. Bloch uses $\mathbf L=\mathbf r\times\mathbf p$. Test it with two bands, where the answer is known (problem "The moment of a valley").

**The weakness of (F3).** Two occupied bands that nearly touch give $1/(E_l-E_n)$: a huge moment out of nothing. In a metal with many bands the result then depends on the broadening more than on the physics. The table below shows it.

**Second step: the covariant operator.** Derivatives of states are only allowed to lead *out of* the group of occupied states or out of the group of empty ones. Then all small denominators *inside* a group disappear, and the choice of the Wannier functions no longer matters. In exchange one needs two more matrices, which contain states outside of the Wannier functions: $\langle0|H\,\mathbf r|\mathbf R\rangle$ and $\langle0|\mathbf r H\times\mathbf r|\mathbf R\rangle$. The script `bench/hall/orbital_data.py` makes them from a Wannier90 calculation. The moment splits in two ways:

| Split | Parts |
|---|---|
| Wannier functions | LC, local circulation + IC, itinerant circulation |
| wave packets | SR, self-rotation = LC − IC; CM, motion of the centre = 2 IC |

```bloch
let iron = modern("Fe_orb.dat")                                    // a very small set of data: 2 x 2 x 2 points
let g = magnetization(iron, 2, [10, 10, 10], "", 12.6279, 0.0, 0.0)    // axis, mesh, mirrors, Fermi energy, k_B T, broadening
print("LC {sum(g.lc)}, IC {sum(g.ic)}, together {total(g)} Bohr magnetons")
```

**Third step: the Hall response.** The covariant $L$ contains derivatives of the occupied states. An electric field changes these states, so it changes the *operator* too. Beside the Kubo formula there's a second, "non-Kubo" part. `modern_hall` gives both.

:::quiz single
You move one Wannier orbital by a whole lattice vector and calculate the orbital magnetisation again. What must happen?
- [ ] It changes by the moment of this orbital
- [x] Nothing: it's the same crystal, only described with another function
- [ ] Only LC and IC may change, the total stays the same
> LC and IC of the covariant operator are both gauge-invariant. In Bloch the test agrees in all printed digits. Such a test costs ten lines (`move` in `bench/hall/covariant.py`).
:::

## 31.7 Against published numbers

Every number here is calculated with Bloch. The complete list, with all parts, is on the page [Benchmarks](../benchmarks.html#hall).

| Orbital magnetisation of iron, 10⁻² Bohr magnetons | total | SR | CM |
|---|---|---|---|
| Lee and others, Table I | 6.65 | 10.23 | −3.58 |
| **Bloch** | **6.89** | **9.83** | **−2.94** |

| σ_zx(L_y), 10³ ħ/e S/cm | Total | Kubo | non-Kubo | atoms only |
|---|---|---|---|---|
| Platinum, published | −11.75 | −15.84 | 4.09 | 0.33 |
| Platinum, **Bloch** | **−12.18** | **−15.81** | **3.64** | **0.42** |
| Tungsten, published | 4.05 | 4.35 | −0.30 | 4.62 |
| Tungsten, **Bloch** | **3.06** | **1.81** | **1.25** | **4.83** |
| Vanadium, published | 2.53 | 2.46 | 0.07 | 4.29 |
| Vanadium, **Bloch** | **1.29** | **0.86** | **0.43** | **4.08** |
| Iron, published | −15.56 | −15.30 | −0.26 | 2.54 |
| Iron, **Bloch** | **−18.89** | **−20.22** | **1.33** | **1.91** |

**What agrees.** Against *programs with the same input* the agreement is exact: Wannier90's orbital magnetisation of iron in six digits. Against *analytic results* too. Against published tables the DFT itself differs: the papers use FLEUR, a program with all electrons; here it's Quantum ESPRESSO with pseudopotentials and an 8×8×8 mesh. Platinum comes out within a few per cent, iron's magnetisation too. In tungsten and vanadium large parts of opposite sign cancel, so there a small error in one part becomes a large one in the sum.

**The hardest test** is a whole curve: platinum at 41 Fermi energies against figure 1 of the preprint. [All nine panels](../benchmarks.html#scan). The itinerant part follows the published curve with a correlation of 0.99, the local part with 0.94.

**What doesn't.** Don't hide it, name it:

- *One piece of the local part*, the order $J^1$, doesn't follow the published curve of platinum, and the order $J^1$ is too low in the other metals as well. A finer mesh and more bands don't change that. The reason is open.
- *Platinum with an exchange field.* The paper applies the field only inside spheres around the atoms, here it acts everywhere. The moment comes out larger; the proportions are similar, the order in $J$ isn't.
- *Graphene.* The new term $g^{II}$ has the published size, but here it *raises* the plateau, and in the figure it lowers it. For MoS₂ both agree. Either there's a hidden difference in conventions, or one of the two signs is wrong.
- *The non-Kubo part.* The formula as printed in the preprint gives 3.64 for platinum, and the table says 4.09: so the formula is understood correctly. But it takes only a part of the change of the occupied states into account. With the complete change (checked with finite differences) the term becomes 17.66, and the sum even changes its sign. That's an open question, not a result: Bloch prints both.

A benchmark that only shows its good lines isn't one.

**Where is zero? An error that this comparison found.** The first version of these tables was wrong. For platinum it gave −8.7 in place of −12.18, and nothing looked suspicious: all tests on *one* set of data had passed. The hint came from a finer mesh in the DFT step, on which one single piece moved, from 1.09 to 0.08.

The matrix $\langle0|H\,\mathbf r|\mathbf R\rangle$ is a finite difference between neighbouring k-points. So is the position matrix, and there it's made Hermitian afterwards, which removes an error of about 0.0007 nm. In the first matrix the same error stays, *times the energy*. And energies in a DFT program are counted from an arbitrary zero, here 23.4 eV below the Fermi level. $0.0007\times23.4$ is as large as the physics.

| Order $J^1$ of the local part, platinum | mesh 8³ | mesh 10³ |
|---|---|---|
| energies as the DFT program prints them | 1.09 | 0.08 |
| energies counted from the Fermi level | −1.88 | −1.88 |

`orbital_data.py` now counts from the Fermi level. The lesson: *change what mustn't matter* (the zero of energy, the choice of an orbital, the mesh) and see whether the result stays.

## 31.8 What isn't included

- **Scattering at impurities** (skew scattering, side jump, vertex corrections): only the *intrinsic* part is calculated. In real, not very clean samples it's often the most important one for the spin Hall effect; for the orbital one this is still being discussed.
- **True spin matrices**: pure spins are assumed.
- **Adaptive meshes** in `hall`: a uniform mesh needs many points near small gaps. (`modern_hall` refines where a point contributes much.) Always compare two meshes.

Say such things beside your numbers. It costs three lines and saves others weeks.

## Challenge questions

1. **Broadening.** Without η the formula has no free parameter. Why does one put it in, and how does one choose it?

:::answer Answer
Where two bands nearly touch, one on each side of the Fermi energy, a single k-point contributes $1/\Delta^2$: a needle that a mesh hits or misses. The sum converges, but slowly and with jumps. η cuts the needles off at $1/\eta^2$. Physically it stands for a finite lifetime ħ/η: 0.05 eV means 13 fs. A good choice is a width at which the mesh is fine enough: η not smaller than the typical change of a band between neighbouring points, $|\partial E/\partial k|\,\Delta k$. Then test: halve η and double the mesh; the result should hardly change. If it depends strongly on η even with a fine mesh, that's physics: a nearly degenerate line at the Fermi energy. Say so, in place of picking the nicest value.
:::

2. **Gauge.** Each eigenvector has an arbitrary phase, and `eigh` chooses it differently on every computer. Why is the result independent of it? Where could a program go wrong?

:::answer Answer
In the product $\langle n|j|m\rangle\langle m|v|n\rangle$ each state occurs once as bra and once as ket: the phases cancel. The same holds for mixtures inside a *degenerate* level, if the sum runs over the whole level: therefore the terms with $E_n=E_m$ must be left out or cancel in pairs. With η > 0 they cancel by themselves as long as both states are occupied. Errors arise when a program takes a *derivative of the vectors* by comparing neighbouring k-points, because the phase jumps in between; when it cuts through a degenerate level (occupying one of two equal states); or when $L$ of Bloch states is calculated with $1/(E_n-E_m)$ and bands are folded back: then meV noise decides about the result.
:::

## Plan your project: the quantum spin Hall effect, twice

A model with four bands (Bernevig, Hughes and Zhang): in the "inverted" phase the spin Hall conductivity in the gap is a whole number. Calculate it by the Kubo formula *and* by a completely different way, a Chern number from phases.

**What to build.** (1) The model with its analytic derivatives. (2) The Kubo sum for any operator, over a list of Fermi energies. (3) The Chern number of one spin by small squares in k-space. (4) Both phases, and a coupling that mixes the spins. (5) A test that phases of the vectors don't matter.

**Milestones.** Charge: 0; spin: 1 and 0 in the two phases; both ways agree; with spin mixing the whole number is lost.

:::answer Full solution with line-by-line explanation
```python
import numpy as np

s0, sx, sy, sz = np.eye(2), np.array([[0, 1], [1, 0]], complex), np.array([[0, -1j], [1j, 0]]), np.diag([1.0, -1.0]).astype(complex)

def model(kx, ky, mass, mixing):
    """Bernevig, Hughes and Zhang: orbitals s and p with spin; 'mixing' couples the two spins. Returns H and its derivatives"""
    H = np.kron(sz, np.sin(kx) * sx) + np.kron(s0, np.sin(ky) * sy + (mass - np.cos(kx) - np.cos(ky)) * sz) + mixing * np.kron(sy, sy)
    dx = np.kron(sz, np.cos(kx) * sx) + np.kron(s0, np.sin(kx) * sz)
    dy = np.kron(s0, np.cos(ky) * sy + np.sin(ky) * sz)
    return H, dx, dy

def hall(O, energies, n=60, eta=1e-3, **p):
    """Kubo: sigma_xy of the current j = (O vx + vx O) / 2, in units of e / 2 pi (for O = 1: e^2 / h)"""
    out = np.zeros(len(energies)); ks = 2 * np.pi * np.arange(n) / n
    for kx in ks:
        for ky in ks:
            H, dx, dy = model(kx, ky, **p); e, u = np.linalg.eigh(H); ud = u.conj().T
            j = ud @ (O @ dx + dx @ O) @ u / 2; v = ud @ dy @ u; gap = e[:, None] - e[None, :]
            w = 2 * np.imag(j * v.T) / (gap ** 2 + eta ** 2); np.fill_diagonal(w, 0)
            out += np.where(e[None, :] <= np.array(energies)[:, None], w.sum(1)[None, :], 0).sum(1)
    return out / n ** 2 * 2 * np.pi

def chern(P, n=40, **p):
    """The same without a formula for the velocity: phases around small squares, for the lower half of the spin-up block"""
    ks = 2 * np.pi * np.arange(n) / n; u = np.zeros((n, n, 2), complex)
    for i, kx in enumerate(ks):
        for j, ky in enumerate(ks): u[i, j] = np.linalg.eigh(model(kx, ky, **p)[0][P, P])[1][:, 0]
    a, b = np.roll(u, -1, 0), np.roll(u, -1, 1); c = np.roll(a, -1, 1); link = lambda x, y: (x.conj() * y).sum(2)
    return np.angle(link(u, a) * link(a, c) * link(c, b) * link(b, u)).sum() / (2 * np.pi)

S = np.kron(sz, s0) / 2; one = np.eye(4)
for mass in (1.0, 3.0): print(f"mass {mass}: charge {hall(one, [0.0], mass=mass, mixing=0)[0]:+.4f}  spin {hall(S, [0.0], mass=mass, mixing=0)[0]:+.4f}  Chern number of spin up {chern(slice(0, 2), mass=mass, mixing=0):+.2f}")
print("with spin mixing 0.3: ", f"spin {hall(S, [0.0], mass=1.0, mixing=0.3)[0]:+.4f}: no longer a whole number")
E = np.linspace(-2.5, 2.5, 11); print("over the Fermi energy:", dict(zip(E.tolist(), np.round(hall(S, E, n=60, eta=0.02, mass=1.0, mixing=0), 3).tolist())))
H, dx, dy = model(0.3, 0.7, 1.0, 0.0); u = np.linalg.eigh(H)[1]; a = np.exp(1j * np.arange(4))
print("a phase for each state changes nothing:", np.allclose((u.conj().T @ dx @ u) * (u.conj().T @ dy @ u).T, ((u * a).conj().T @ dx @ (u * a)) * ((u * a).conj().T @ dy @ (u * a)).T))
```

**`model`** returns the derivatives together with $H$: written side by side, they're easy to compare. A typing error in a derivative is the most common error in such programs; a quick test is $(H(k+\delta)-H(k-\delta))/2\delta$.

**`hall`** calculates all states at once: `j * v.T` contains $j_{nm}v_{mn}$ at place $(n,m)$, and the sum over the rows' second index runs over $m$. The bins of section 31.4 are replaced by a comparison of arrays, which is short but slower for many energies.

**`chern`** doesn't know any velocity: it only compares neighbouring vectors. That's why the agreement means something. It uses the block of one spin, which exists only without mixing.

**With mixing 0.3** the state is still topological, but $S_z$ is no longer conserved, and the spin Hall conductivity isn't quantised any more. The topological number (Z₂) survives; the *measurable* quantity needn't be whole. A Kubo formula tells you the second, never the first.
:::
