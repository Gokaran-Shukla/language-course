# Checking the Hall conductivities

1. Get Wannier90 (https://github.com/wannier-developers/wannier90) and unpack `test-suite/checkpoints/pt_shc_postw90` (`Pt.amn`, `Pt.mmn`, `Pt.spn`, `Pt.eig`).
2. `Pt.win` from `test-suite/tests/testpostw90_pt_shc` with `num_iter = 0`, `write_tb = true`, `write_hr = true`: `wannier90.x Pt` gives atom-like orbitals and `Pt_tb.dat` (shortened copy: `assets/samples/Pt_tb.dat`).
3. `berry_kmesh = 40`, `kubo_adpt_smr = false`, `kubo_smr_fixed_en_width = 0.05`, `fermi_energy_step = 0.5`: `postw90.x Pt` gives `postw90_pt_40.dat`.
4. `./ember.sh run bench/hall/platinum.bloch`

Module 31 of the course discusses the differences (1 to 3 %, because Bloch assumes pure spins).
