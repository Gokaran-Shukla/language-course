# Checking the Hall conductivities

1. Get Wannier90 (https://github.com/wannier-developers/wannier90) and unpack `test-suite/checkpoints/pt_shc_postw90` (`Pt.amn`, `Pt.mmn`, `Pt.spn`, `Pt.eig`).
2. `Pt.win` from `test-suite/tests/testpostw90_pt_shc` with `num_iter = 0`, `write_tb = true`, `write_hr = true`: `wannier90.x Pt` gives atom-like orbitals and `Pt_tb.dat` (shortened copy: `assets/samples/Pt_tb.dat`).
3. `berry_kmesh = 40`, `kubo_adpt_smr = false`, `kubo_smr_fixed_en_width = 0.05`, `fermi_energy_step = 0.5`: `postw90.x Pt` gives `postw90_pt_40.dat`.
4. `./ember.sh run bench/hall/platinum.bloch`

Module 31 of the course discusses the differences (1 to 3 %, because Bloch assumes pure spins).


# Checking the orbital moments beyond the atoms

- `bilayers.bloch`: formula (F3) against Cysne, Souza and Rappoport (2026). No data needed, 5 seconds.
- `dft.py`: the DFT for iron, platinum, vanadium and tungsten with Quantum ESPRESSO and Wannier90; `orbital_data.py`: turns the result into `NAME_orb.dat` for Bloch (needs NumPy).
- `moments.bloch`: orbital magnetisation and modern orbital Hall conductivity of one material: `./ember.sh run bench/hall/moments.bloch`, after setting the file and the Fermi energy.
- `covariant.py`: the same formulas in NumPy, the test of gauge invariance (orbitals moved by lattice vectors) and the check of the derivatives by finite differences.
- `scan.bloch`: platinum over 41 Fermi energies; `pt_scan.json`: the result beside the published curves, read off the figure.
- `published.json`: all results beside the published ones, shown on the page Benchmarks.

VASP writes no `uHu`. Without it `orbital_data.py` sums over the calculated bands and says so. In the small set of iron data this gives 0.012 in place of 0.039 for the part without J: not usable as it stands. (F3) and the atom-centred moment need only `_tb.dat`.

**The zero of energy.** `orbital_data.py` counts energies from the Fermi level (`fermi_energy` in `NAME.win`, or `--fermi E`), because the finite differences in B are not exactly consistent with those in A. With the absolute energies of a DFT program the orbital Hall conductivity of platinum was wrong by a third. `--wannier90` switches this off, to reproduce `postw90`; the small iron sample is made this way.
