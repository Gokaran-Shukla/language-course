---
title: "Bloch: A Language for Physics"
part: Part X · A Stronger Language
focus: ★★ Advanced
time: 8 h
summary: The payoff. On top of Ember grows a language for one field - physical units that the compiler checks and that cost nothing, complex numbers, matrices with A[i, j], eigenvalues of Hermitian matrices, and pictures. Fewer than 200 lines of Python and 200 lines of library. With graphene, edge states and Chern numbers as examples, and an honest comparison with C, Julia and NumPy on four tight-binding problems. Project - a small unit language with its own eigenvalue solver.
---

## 30.1 What should the language know?

In 1999 NASA lost the Mars Climate Orbiter because one program delivered impulses in pound-force seconds, and another one took them for newton seconds. In both programs they were simply numbers. A language for physics should prevent exactly this:

```bloch
let a = 2.46 angstrom
let t = 2.7 eV
let v = sqrt(3.0) * a * t / (2.0 * hbar)
print("Fermi velocity of graphene:", v)
print("room temperature:", (kB * 300 K) as meV, "meV")
```

```bloch error
let E = 2.0 eV
let a = 3.0 angstrom
print(E + a)
```

**Why a language and not a library?** Python has good libraries for units (Pint, astropy.units). There each number carries its unit along at run time; that costs time, and an error shows up only when the line runs, perhaps after three hours. If the *compiler* checks, the finished program contains bare numbers, and the error appears before the start. F# has units in its type system, and Julia's Unitful.jl does it with the types of its compiler.

**The plan**: change as little of Ember as possible. All of Bloch is one more parser (it inherits from Ember's), one more checker (inherits too), and a library.

## 30.2 A unit is a type

Every quantity of our field consists of five basic kinds: length, energy, time, charge, temperature. A speed is length¹ · time⁻¹. So **a unit is a list of five exponents**:

| Quantity | length | energy | time | charge | temperature |
|---|---|---|---|---|---|
| energy | 0 | 1 | 0 | 0 | 0 |
| speed | 1 | 0 | −1 | 0 | 0 |
| ħ | 0 | 1 | 1 | 0 | 0 |
| magnetic field | −2 | 1 | 1 | −1 | 0 |

The rules for the checker follow by themselves: `+`, `-` and comparisons want equal lists; `*` adds them; `/` subtracts them; `sqrt` halves them. If all are zero, it's a normal `float`.

**What are the numbers inside?** Bloch translates everything into nm, eV, fs, e and K while compiling: `2.46 angstrom` becomes `0.246`. In these units ħ = 0.658 and typical numbers lie near 1. That's not only pretty: ħ² in SI units is 10⁻⁶⁸, and products of such numbers can fall below the smallest number that a computer knows.

:::exercise Read a unit
Write `unit(text)` for units such as `eV`, `m/s^2`, `eV*fs`, `1/nm`: it returns the factor to the inner units and the tuple of the five exponents (length, energy, time, charge, temperature). `UNITS` contains the simple ones. An unknown unit raises `KeyError`. `*` and `/` hold for the next part only: `a/b*c` is (a/b)·c.

```python starter
UNITS = {"nm": (1.0, (1, 0, 0, 0, 0)), "m": (1e9, (1, 0, 0, 0, 0)), "eV": (1.0, (0, 1, 0, 0, 0)), "meV": (1e-3, (0, 1, 0, 0, 0)),
         "fs": (1.0, (0, 0, 1, 0, 0)), "s": (1e15, (0, 0, 1, 0, 0)), "e": (1.0, (0, 0, 0, 1, 0)), "K": (1.0, (0, 0, 0, 0, 1))}

def unit(text):
    return UNITS[text]
```

```python solution
import re
UNITS = {"nm": (1.0, (1, 0, 0, 0, 0)), "m": (1e9, (1, 0, 0, 0, 0)), "eV": (1.0, (0, 1, 0, 0, 0)), "meV": (1e-3, (0, 1, 0, 0, 0)),
         "fs": (1.0, (0, 0, 1, 0, 0)), "s": (1e15, (0, 0, 1, 0, 0)), "e": (1.0, (0, 0, 0, 1, 0)), "K": (1.0, (0, 0, 0, 0, 1))}

def unit(text):
    factor, dims, sign = 1.0, (0, 0, 0, 0, 0), 1
    for part in re.findall(r"[*/]|[^*/]+", text):
        if part == "*": sign = 1
        elif part == "/": sign = -1
        elif part != "1":
            name, _, power = part.partition("^")
            p = sign * int(power or 1)
            f, d = UNITS[name]
            factor *= f ** p
            dims = tuple(a + p * b for a, b in zip(dims, d))
    return factor, dims
```

```python tests
near = lambda a, b: abs(a - b) <= 1e-12 * abs(b)
f, d = unit("m/s"); check(near(f, 1e-6) and d == (1, 0, -1, 0, 0), "1 m/s = 10^-6 nm/fs")
f, d = unit("m/s^2"); check(near(f, 1e-21) and d == (1, 0, -2, 0, 0), "an acceleration")
check(unit("eV*fs") == (1.0, (0, 1, 1, 0, 0)), "an action")
check(unit("1/nm^2") == (1.0, (-2, 0, 0, 0, 0)), "nothing on top")
f, d = unit("meV/K"); check(near(f, 1e-3) and d == (0, 1, 0, 0, -1), "an entropy")
check(unit("eV/fs*nm")[1] == (1, 1, -1, 0, 0), "from left to right")
try: unit("parsec"); check(False, "unknown")
except KeyError: check(True, "unknown units are reported")
```

**Line by line.** The regular expression cuts the text into names and signs. `sign` says whether the next part is above or below. The power multiplies the exponents, and the factor is raised to it: a *square* metre is 10¹⁸ square nanometres, not 10⁹. That's the most frequent error when converting by hand.
:::

**In the checker** the type of a quantity is a text such as `#0,1,0,0,0`. The rest of Ember treats it like any other type: lists of energies, functions with `Energy` as parameter, records with lengths work at once, and inference finds units out by itself. Only one method (`binop`) had to learn the arithmetic of the exponents. The backends see a floating-point number.

:::quiz multi
What does the unit check find, and what not?
- [x] A forgotten ħ, in most cases: the unit comes out wrong
- [ ] A forgotten factor of 2
- [x] An angle in place of a wave number, `sin(k)` instead of `sin(k * a)`
- [ ] A sign error
> It's the same check that you do by hand at the end of a calculation. It finds many errors, but numbers without a unit pass it.
:::

## 30.3 Complex numbers and matrices

Thanks to own operators (Module 29) these are library, not compiler:

```bloch
let z = 1.0 + 2.0i
print(z * z, conj(z), mag(z))
print(cis(pi / 2.0))

let H = matrix([[0.0i, -1.0i], [1.0i, 0.0i]])      // the Pauli matrix sigma_y
print(H * H)
print(commutator(sigma_x(), sigma_y()))
```

The parser needed three additions: `2.0i` becomes `Complex(0.0, 2.0)`; `A[i, j]` becomes `entry(A, i, j)`; `A[i, j] = z` becomes `set_entry(…)`. Such translations into something known are called **syntactic sugar** (or *desugaring*, from the compiler's side).

**In memory** a matrix is *two* flat lists, one for the real and one for the imaginary parts, row after row. A list of lists of records would need a separate object for each number. With flat lists the inner loop of the product runs along the memory, and gcc can even calculate several numbers at once.

## 30.4 Eigenvalues

A tight-binding calculation ends nearly always with: *find the energies of a Hermitian matrix*. Bloch's `eigh` is written in Bloch, in about 60 lines, and works in two steps:

1. **Reflections** (Householder). A reflection that maps the first column onto a multiple of the second unit vector makes all numbers below it zero. After $n-2$ reflections only the diagonal and its neighbours are left: a *tridiagonal* matrix with the same eigenvalues. Work: about $\tfrac43 n^3$ arithmetic operations, once (about four times as many with complex numbers).
2. **Rotations** (implicit QL steps with shifts). They make the side diagonal smaller, cubically fast near the end; two or three rounds per eigenvalue suffice. All rotations are also applied to the vectors.

```bloch
fn ribbon(k: float, n: int) -> Matrix {              // zigzag graphene ribbon, n atoms across
    let h = zeros(n, n)
    for i in 0..n - 1 {
        let t = if i % 2 == 0 { -1.0 - cis(-k) } else { Complex(-1.0, 0.0) }
        h[i, i + 1] = t
        h[i + 1, i] = conj(t)
    }
    h
}
let ks = linspace(0.0, 2.0 * pi, 61)
let bands = map(ks, |k| eigh(ribbon(k, 24)).values)
plot("Zigzag ribbon: the flat bands are edge states", ks, map(range(0, 24), |b| map(bands, |e| e[b])))
```

:::exercise Two by two, exactly
Every model with two bands (graphene, SSH, Haldane) needs only this: the eigenvalues of $\begin{pmatrix} a & z \\ z^* & b \end{pmatrix}$ with real $a$, $b$. Write `two(a, b, z)`: `(lower, upper, v)`, with `v` the normalised eigenvector of the *lower* energy as a pair of complex numbers. Use it for `ssh(v, w, n)`: the smallest gap (upper − lower) of the SSH chain, $z=v+w\,e^{-ik}$, $a=b=0$, over the `n` points $k=2\pi j/n$.

```python starter
import cmath, math

def two(a, b, z):
    return a, b, (1, 0)

def ssh(v, w, n):
    return 0.0
```

```python solution
import cmath, math

def two(a, b, z):
    m, d = (a + b) / 2, (a - b) / 2
    r = math.hypot(d, abs(z))
    v = (z, -r - d) if d >= 0 else (d - r, z.conjugate() if isinstance(z, complex) else z)
    n = math.hypot(abs(v[0]), abs(v[1]))
    if n == 0: return a, b, (1, 0)
    return m - r, m + r, (v[0] / n, v[1] / n)

def ssh(v, w, n):
    gaps = []
    for j in range(n):
        lo, up, _ = two(0.0, 0.0, v + w * cmath.exp(-2j * math.pi * j / n))
        gaps.append(up - lo)
    return min(gaps)
```

```python tests
def good(a, b, z):
    lo, up, (x, y) = two(a, b, z)
    return lo <= up and abs(a * x + z * y - lo * x) < 1e-9 and abs(complex(z).conjugate() * x + b * y - lo * y) < 1e-9 and abs(abs(x)**2 + abs(y)**2 - 1) < 1e-9
check(good(1.0, 3.0, 0.5 + 0.2j) and good(3.0, 1.0, 0.5 - 0.2j), "both orders of a and b")
check(good(0.0, 0.0, 1j) and good(2.0, 2.0, -1.0 + 0j), "equal diagonal")
check(good(5.0, 1.0, 1e-9 + 0j) and good(1.0, 5.0, 1e-9 + 0j), "nearly diagonal: no loss of digits")
check(good(2.0, 1.0, 0j) and good(1.0, 1.0, 0j), "already diagonal")
check(abs(ssh(1.0, 0.6, 100) - 0.8) < 1e-9, "gap 2|v - w|")
check(ssh(1.0, 1.0, 100) < 1e-9, "v = w: a metal")
```

**Line by line.** The eigenvalues are $m\pm r$ with $r=\sqrt{d^2+|z|^2}$. For the vector either row of $(H-E)v=0$ would do. But one of them subtracts two nearly equal numbers if $z$ is small ($d-r$ for $d>0$), and all digits are lost. So the row is chosen in which the terms *add up*: `-r - d` for $d\ge 0$, `d - r` for $d<0$. Such choices make the difference between a formula and a library.
:::

## 30.5 Pictures from a language without graphics

`plot` is a function of three lines. It *prints* one line of text: `@plot title`, then the numbers. Whoever shows the output, this page or `ember run`, recognises the line and draws it as SVG. So the compiler and all engines know nothing of pictures, and a program can be tested by comparing text. A very old idea: the output is a language, too.

## 30.6 How fast is it?

Seven typical tasks, each written in the same way in Bloch, C, Julia and Python (sources in [bench/physics](https://github.com/Gokaran-Shukla/language-course/tree/main/bench/physics), all numbers on the [Bloch page](../bloch.html)):

- **Haldane model**, Chern number with a million k-points: Bloch 0.29 s, C 0.17 s, Julia 0.16 s (0.69 s with its start), NumPy 0.31 s, Python alone 2.5 s.
- **Density of states** with Chebyshev polynomials, 40 000 sites: Bloch 0.06 s, C 0.04 s, Julia 0.11 s, NumPy 0.09 s.
- **Bands of a ribbon**, 100 matrices of 64 × 64: Bloch with its own solver 0.13 s, NumPy 0.03 s, Julia 0.09 s.
- **Surface Green's function**, matrix products and inversions, 24 × 24: Bloch 0.17 s, NumPy 0.03 s, Julia 0.07 s.
- **One matrix of 600 × 600**, all eigenvalues and vectors: Bloch 1.29 s, NumPy 0.23 s, Julia 0.17 s.
- **Very large and sparse** (next section): the ten lowest of 102 400 states: Bloch 17 s, SciPy 23 s; ten states inside the bands of 40 000 sites: Bloch 4.9 s, SciPy 1.8 s.

**Read it honestly.** In loops Bloch keeps up, because the compiler of this course is good at loops. In *linear algebra* it loses by a factor of two to eight: LAPACK and OpenBLAS contain decades of work on caches and vector instructions, and the distance grows with the size of the matrix. Bloch's own advantages lie elsewhere: it starts at once (Julia first has to load and to translate), checks units, and is small enough that you understand every line.

**So borrow it.** Good languages don't do everything themselves: Julia, NumPy, MATLAB and R all call LAPACK, a library that has grown since 1992. Bloch does so too, with about 70 lines of C in the runtime:

1. While the program runs, look for a library (`dlopen`) and in it for the functions `zheevd`, `zgesv`, `zgemm` (`dlsym`). So nothing extra is needed for compiling (Module 20).
2. Turn our two lists, row by row, into what Fortran expects: column by column, real and imaginary part side by side.
3. Call it, turn the result back, and return 1. If there's no library, return 0, and `eigh` goes on with its own method: in the browser that's always so.

Copying costs $n^2$ steps, calculating $n^3$: from about 10 rows on it's worthwhile; Bloch waits until 20, because loading the library takes some milliseconds as well. With it: ribbon 0.04 s, Green's function 0.10 s, the large matrix 0.26 s: near NumPy each time, since the same code does the work.

**A trap from practice.** One library returned a wrong determinant. The reason: our `det` asked to solve *zero* equations and wanted only the factors of the matrix; this version of OpenBLAS saw "nothing to solve" and did nothing at all. Now we give it one equation with zeros. Test with *several* libraries, not only with the one on your own desk.

:::quiz single
A test compares eigenvectors calculated with LAPACK and with the own solver, number by number. They differ, although both are right. Why?
- [x] An eigenvector is fixed only up to a phase (and more, if energies coincide): so compare energies, probabilities, or $H v - E v$
- [ ] LAPACK rounds differently, so all digits are different
- [ ] One of the two must have an error
- [ ] Eigenvectors depend on the size of the cache
> Tests should ask for what's *defined*, not for what happens to come out.
:::

## 30.7 A hundred thousand sites

A matrix for 100 000 sites would have 10¹⁰ numbers: 160 GB. But each site has only a few neighbours. A **sparse** matrix stores just these: for each row the columns and values that aren't zero. All that remains cheap is *H times a vector*. How does one get eigenvalues from this alone?

```bloch
let n = 2000
let b = hoppings(n)
for i in 0..n - 1 { hop(b, i, i + 1, Complex(-1.0, 0.0)) }       // hop also enters the way back
let H = sparse(b)
let s = lowest(H, 3)
print(s.values, "error", s.error < 1e-7)
let d = density(H, 200)
plot("Density of states of a chain", d.x, [d.y])
```

**Lanczos.** Start with a random vector $v$ and collect $v, Hv, H^2v, \dots$, made orthogonal to each other. In this small space of perhaps 40 vectors, diagonalise. The outermost eigenvalues come out right first. If they aren't exact enough yet, keep the best 25 combinations and go on from there (a *thick restart*).

**Filter.** With 100 000 levels the lowest ones lie so close together that Lanczos needs thousands of steps. So don't use $H$ but a polynomial $p(H)$ that's small for all unwanted energies and huge for the wanted ones. Chebyshev's polynomials do exactly this, and need only products $Hv$ again.

**Inside the bands** the best operator is $(H-E)^{-1}$: levels near $E$ become enormous. For this Bloch renumbers the sites so that neighbours get near numbers (Cuthill–McKee), and lets LAPACK factorise the band matrix once.

:::quiz multi
A Lanczos run on a lattice with symmetry finds the level −3.9488 once, although it exists twice. What is true?
- [x] From *one* starting vector only one combination of the two states can ever arise
- [x] Searching again, orthogonal to the states already found, brings the second one to light
- [ ] The matrix was stored wrongly
- [ ] More digits would help
> That's why `lowest` and `closest` search again beside the found states, until nothing better turns up. A solver that forgets this gives wrong degeneracies without any warning.
:::

## 30.8 Your own material: Wannier90

DFT programs and Wannier90 deliver a tight-binding model of a real material in the file `seedname_hr.dat`: a matrix $H(\mathbf R)$ for each lattice vector. Bloch reads it:

```bloch
let w = wannier("haldane_hr.dat")                                // a sample; on the Bloch page you can add files of your own
let b = bands(w, [[0.0, 0.0, 0.0], [1.0 / 3.0, 2.0 / 3.0, 0.0], [0.5, 0.0, 0.0]], 40)
plot("Gamma - K - M", linspace(0.0, 2.0, len(b[0])), b)

let H = crystal(w, [16, 30, 1], [false, true, false])            // 16 cells wide with two edges, 30 cells around
print("states in the gap:", closest(H, 0.05, 2).values)
```

What must be right here: $H(\mathbf k)=\sum_{\mathbf R} e^{i\mathbf k\cdot\mathbf R}H(\mathbf R)/w_{\mathbf R}$ with the weights $w_{\mathbf R}$ from the head of the file (forgotten by many a first program); **k** in units of the reciprocal lattice vectors; and the order of the indices. The reader goes through the file byte by byte: 15 MB take a twentieth of a second as machine code.

**A test that costs little:** the sample is Haldane's model with $t_2=0.1$. At K the gap must be $6\sqrt3\,t_2$ = 1.0392, and with edges there must be states inside of it. Both come out.

## Challenge questions

1. **Generic units.** What type has the function `fn square(x) { x * x }` if it's to work for lengths *and* energies?

:::answer Answer
One needs *variables for units*: `square[u](x: float<u>) -> float<u^2>`. Inference then has to solve equations between exponents, for example $2u=(2,0,0,0,0)$. These are linear equations with whole numbers: solvable by a variant of Gauss's method (Andrew Kennedy, 1996; so works F#). Bloch does without it: without a given type `x` becomes a plain number, and `square` must be written for each kind of quantity. For a language of 200 lines that's an acceptable limit, but the first thing that a user will miss.
:::

2. **Angles.** Radians have no unit. Would it be sensible to give them one?

:::answer Answer
It would catch errors such as mixing degrees and radians, or hertz and radians per second (a factor of 2π that has spoiled many a paper: $E=hf=\hbar\omega$). But then formulas no longer fit: arc = radius · angle would have the unit m·rad, and $\sin x\approx x$ would add quantities of different kinds. SI decided in 1980 to treat the radian as "1". A practical middle way is a separate *type* for angles that must be converted expressly. In Bloch, `THz` is defined as 1/ps, without 2π; so write `2.0 * pi * hbar * f` for the energy of a frequency.
:::

## Plan your project: a small language with units

A calculator for physicists in a hundred lines: parser, units checked *before* calculating, functions, matrices with an own eigenvalue solver.

**What to build.** (1) Lexer and parser for `let`, `print`, `+ - * / ^`, calls, lists, units after numbers, and `as`. (2) A check that calculates only with exponents. (3) The calculation with bare numbers. (4) Output in named units. (5) `eig([[…]])` by Jacobi rotations.

**Milestones.** The errors come before any output; `sqrt(eV^2)` works and `sqrt(eV)` doesn't; a chain of atoms has the energies $-2t\cos\frac{\pi j}{n+1}$.

:::answer Full solution with line-by-line explanation
```python
import math, re

_ = 0; U = {"nm": (1, (1, 0, 0, 0)), "angstrom": (.1, (1, 0, 0, 0)), "m": (1e9, (1, 0, 0, 0)), "eV": (1, (0, 1, 0, 0)), "meV": (1e-3, (0, 1, 0, 0)), "fs": (1, (0, 0, 1, 0)), "s": (1e15, (0, 0, 1, 0)), "K": (1, (0, 0, 0, 1)), "kg": (1e12 / 1.602176634e-19, (-2, 1, 2, 0))}
NONE = (0, 0, 0, 0); SHOW = {(1, 0, 0, 0): "nm", (0, 1, 0, 0): "eV", (0, 0, 1, 0): "fs", (0, 0, 0, 1): "K", (1, 0, -1, 0): "m/s", (-2, 1, 2, 0): "kg", NONE: ""}
CONST = {"pi": (math.pi, NONE), "hbar": (0.6582119569509066, (0, 1, 1, 0)), "kB": (8.617333262145179e-5, (0, 1, 0, -1)), "m_e": (5.685630111305194, (-2, 1, 2, 0))}
class Problem(Exception): pass

def unit(text):
    f, d, s = 1.0, NONE, 1
    for p in re.findall(r"[*/]|[^*/]+", text):
        if p in "*/": s = 1 if p == "*" else -1
        elif p != "1":
            n, _, k = p.partition("^"); k = s * int(k or 1)
            if n not in U: raise Problem(f"unknown unit '{n}'")
            f *= U[n][0] ** k; d = tuple(a + k * b for a, b in zip(d, U[n][1]))
    return f, d
def text(d): return SHOW.get(d) or "*".join(f"{n}^{p}" if p != 1 else n for n, p in zip(("nm", "eV", "fs", "K"), d) if p)

# ---- parser: trees are tuples
class Parser:
    LEVEL = {"+": 1, "-": 1, "*": 2, "/": 2, "^": 4}
    def __init__(self, line): self.t = re.findall(r"\s*(\d+\.?\d*(?:e-?\d+)?|\"[^\"]*\"|\w+|.)", line) + ["end"]; self.i = 0
    def next(self): self.i += 1; return self.t[self.i - 1]
    def want(self, x):
        if self.next() != x: raise Problem(f"expected '{x}', found '{self.t[self.i - 1]}'")
    def unit(self):
        u = self.next()
        while self.t[self.i] in ("*", "/", "^") and (self.t[self.i + 1] in U or self.t[self.i] == "^"): u += self.next() + self.next()
        return u
    def many(self, end):
        out = []
        while self.t[self.i] != end:
            out.append(self.expr())
            if self.t[self.i] != end: self.want(",")
        self.next(); return out
    def atom(self):
        x = self.next()
        if x[0].isdigit(): return ("num", float(x), unit(self.unit()) if self.t[self.i] in U else (1.0, NONE))
        if x[0] == '"': return ("text", x[1:-1])
        if x == "-": return ("-", ("num", 0.0, None), self.expr(3))
        if x == "(": e = self.expr(); self.want(")"); return e
        if x == "[": return ("list", self.many("]"))
        if not x[0].isalpha(): raise Problem(f"'{x}' isn't expected here")
        if self.t[self.i] == "(": self.next(); return ("call", x, self.many(")"))
        return ("name", x)
    def expr(self, least=0):
        a = self.atom()
        while self.LEVEL.get(self.t[self.i], -1) > least: op = self.next(); a = (op, a, self.expr(self.LEVEL[op]))
        while least == 0 and self.t[self.i] == "as": self.next(); u = self.unit(); a = ("as", a, *unit(u), u)
        return a

# ---- the check: calculates with units only. A list is ("list", unit of its elements)
def check(e, env):
    k = e[0]
    if k == "num": return e[2] and e[2][1]
    if k == "text": return "text"
    if k == "name":
        if e[1] not in env: raise Problem(f"unknown name '{e[1]}'")
        return env[e[1]]
    if k == "list":
        ds = [d for d in (check(x, env) for x in e[1])]; first = next((d for d in ds if d), NONE)
        if any(d != first for d in ds): raise Problem("the elements of a list need the same unit")
        return ("list", first)
    if k == "as":
        d = check(e[1], env)
        if d != e[3]: raise Problem(f"a quantity in [{text(d)}] can't be written in {e[4]}")
        return NONE
    if k == "call":
        ds = [check(a, env) for a in e[2]]
        if e[1] == "sqrt" and len(ds) == 1:
            if any(p % 2 for p in ds[0]): raise Problem(f"sqrt of [{text(ds[0])}] has no unit")
            return tuple(p // 2 for p in ds[0])
        if e[1] in ("exp", "sin", "cos") and ds == [NONE]: return NONE
        if e[1] in ("exp", "sin", "cos"): raise Problem(f"{e[1]} needs one plain number, found [{text(ds[0]) if ds else ''}]")
        if e[1] == "eig" and len(ds) == 1 and ds[0][0] == "list" and ds[0][1][0] == "list": return ds[0][1]
        raise Problem(f"{e[1]} can't be called like this")
    a, b = check(e[1], env), check(e[2], env)
    if a is None: a = b                                                     # the zero in front of a sign fits every unit
    if "text" in (a, b) or "list" in (a[0], b[0]): raise Problem(f"'{k}' needs numbers")
    if k in "+-":
        if a != b: raise Problem(f"'{k}' with different units: [{text(a) or 'plain number'}] and [{text(b) or 'plain number'}]")
        return a
    if k == "^":
        if e[2][0] != "num" or b != NONE or e[2][1] % 1: raise Problem("the exponent must be a whole number, written as such")
        return tuple(p * int(e[2][1]) for p in a)
    return tuple(p + q if k == "*" else p - q for p, q in zip(a, b))

# ---- the calculation: bare numbers
def eig(a):
    """Eigenvalues of a real symmetric matrix, after Jacobi: rotate the largest number beside the diagonal away, again and again."""
    a = [list(r) for r in a]; n = len(a)
    if any(abs(a[i][j] - a[j][i]) > 1e-12 for i in range(n) for j in range(n)): raise Problem("eig needs a symmetric matrix")
    while n > 1:
        big, p, q = max((abs(a[i][j]), i, j) for i in range(n) for j in range(i + 1, n))
        if big < 1e-13: break
        w = (a[q][q] - a[p][p]) / (2 * a[p][q]); t = (1 if w >= 0 else -1) / (abs(w) + math.sqrt(w * w + 1)); c = 1 / math.sqrt(t * t + 1); s = t * c
        for r in a: r[p], r[q] = c * r[p] - s * r[q], s * r[p] + c * r[q]
        a[p], a[q] = [c * x - s * y for x, y in zip(a[p], a[q])], [s * x + c * y for x, y in zip(a[p], a[q])]
    return sorted(a[i][i] for i in range(n))
def value(e, env):
    k = e[0]
    if k == "num": return e[1] * (e[2][0] if e[2] else 1)
    if k == "text": return e[1]
    if k == "name": return env[e[1]]
    if k == "list": return [value(x, env) for x in e[1]]
    if k == "as": return value(e[1], env) / e[2]
    if k == "call": return {"sqrt": math.sqrt, "exp": math.exp, "sin": math.sin, "cos": math.cos, "eig": eig}[e[1]](value(e[2][0], env))
    a, b = value(e[1], env), value(e[2], env); return a + b if k == "+" else a - b if k == "-" else a * b if k == "*" else a / b if k == "/" else a ** b
def show(v, d):
    if isinstance(v, str): return v
    if isinstance(v, list): return "[" + ", ".join(f"{x:.5g}" for x in v) + "] " + text(d[1])
    return f"{v / unit(text(d))[0] if d != NONE else v:.6g} {text(d)}".strip()

def run(src):
    dims, env, todo = {n: d for n, (_, d) in CONST.items()}, {n: v for n, (v, _) in CONST.items()}, []
    for no, line in enumerate(src.strip().split("\n"), 1):                   # first check everything ...
        line = line.split("//")[0].strip()
        if not line: continue
        try:
            m = re.match(r"let (\w+) = (.*)", line); p = Parser(m[2] if m else line.removeprefix("print ")); es = p.many("end")
            ds = [check(e, dims) for e in es]; todo.append((no, m and m[1], es, ds))
            if m: dims[m[1]] = ds[0]
        except Problem as e: print(f"line {no}: {e}"); return
    for no, name, es, ds in todo:                                            # ... then calculate
        try: vs = [value(e, env) for e in es]
        except (Problem, ZeroDivisionError, ValueError, OverflowError) as e: print(f"line {no}: {e}"); return
        if name: env[name] = vs[0]
        else: print(*[show(v, d) for v, d in zip(vs, ds)])

run('''
let a = 2.46 angstrom
let t = 2.7 eV
print "Fermi velocity", sqrt(3) * a * t / (2 * hbar)
print "de Broglie wavelength at 100 eV", 2 * pi * hbar / sqrt(2 * m_e * 100 eV) as angstrom, "angstrom"
print "at 300 K", kB * 300 K as meV, "meV;  exp(-gap / kT) =", exp(-1.12 eV / (kB * 300 K))
print "four atoms in a chain", eig([[0 eV, -t, 0 eV, 0 eV], [-t, 0 eV, -t, 0 eV], [0 eV, -t, 0 eV, -t], [0 eV, 0 eV, -t, 0 eV]])
''')
print("by the formula       ", [round(-2 * 2.7 * math.cos(math.pi * j / 5), 4) for j in range(1, 5)])
for bad in ("print 1 eV + 1 nm", "print exp(1 eV)", "print sqrt(2 eV)", "let x = 3 eV\nprint 1\nprint x as nm", "print 3 parsec", "print sqrt(4 eV^2) + 1 meV"): run(bad)
```

**Two walks over the same tree**: `check` calculates with exponents, `value` with numbers. The first one knows nothing about values, the second nothing about units. If all lines have passed the check, no unit error can appear any more.

**`3 eV`**: a unit can follow only a number, so the parser asks for it right there. `100 eV)` ends at the bracket, `eV^2` belongs together; but in `1 eV * t` the `*` isn't followed by a unit, so it's a multiplication.

**The minus sign** becomes `0 - x`, with a zero whose unit is `None`: "fits everything". Without this trick `-t` would be "plain number minus energy".

**`eig`** turns, in each step, the plane of the two largest partners just so that the number between them becomes zero. Earlier zeros are partly destroyed again, but the sum of squares beside the diagonal gets smaller each time; that's the proof that it ends. For small matrices Jacobi's method of 1846 is short, exact and hard to beat; from about ten rows on, Householder and QL (section 30.4) are faster.

**Line 2 of the error examples** never prints the 1: the check of line 3 fails before the calculation begins.
:::
