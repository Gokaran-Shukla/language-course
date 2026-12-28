#!/usr/bin/env python3
"""The DFT behind the comparison with published orbital moments: Quantum ESPRESSO (conda-forge: qe) and Wannier90, both on the PATH.

    python3 dft.py fe pt pt_field v w          # each needs 10 to 20 minutes on two cores and 3 GB of disk

Pseudopotentials into ps/: Fe, V, W from github.com/PseudoDojo/ONCVPSP-PBE-FR-PDv0.4, Pt from github.com/pipidog/ONCVPSP (sg15/Pt_ONCV_PBE_fr.upf), named Fe.upf ...
Then: python3 orbital_data.py w (in the folder of the material) gives w_orb.dat for Bloch."""
import os, re, subprocess, sys
BOHR = 0.529177210903
ALL = {  # lattice (3 = bcc, 2 = fcc), constant in bohr, element, mass, cutoff in Ry, starting moment, exchange field in Ry (+/-), top of the frozen window above the Fermi energy in eV
    "fe": (3, 5.42, "Fe", 55.845, 90, 0.4, 0.0, 6.0), "pt": (2, 3.924 / BOHR, "Pt", 195.08, 60, 0.0, 0.0, 8.88), "pt_field": (2, 7.49, "Pt", 195.08, 60, 0.1, 0.02, 8.88),
    "v": (3, 2.999 / BOHR, "V", 50.94, 90, 0.0, 0.0, 7.0), "w": (3, 3.190 / BOHR, "W", 183.84, 70, 0.0, 0.0, 8.0)}
N = 8; KS = [(i / N, j / N, k / N) for i in range(N) for j in range(N) for k in range(N)]

def pw(name, kind, points, extra=""):
    lat, a, el, mass, cut, start, field, _ = ALL[name]; mag = (f"starting_magnetization(1)={start}, angle1(1)=0, " if start else "") + (f"B_field(3)={-field}, " if field else "")
    open(f"{name}/{kind}.in", "w").write(f"""&control
calculation='{kind}', prefix='{name}', outdir='out', pseudo_dir='../ps', verbosity='high' /
&system
ibrav={lat}, celldm(1)={a}, nat=1, ntyp=1, ecutwfc={cut}, noncolin=.true., lspinorb=.true., occupations='smearing', smearing='m-v', degauss=0.01, {mag}{extra} /
&electrons
conv_thr=1d-10, mixing_beta=0.4, diago_full_acc=.true. /
ATOMIC_SPECIES
{el} {mass} {el}.upf
ATOMIC_POSITIONS crystal
{el} 0 0 0
{points}
"""); run(name, f"mpirun -np 2 pw.x -nk 2 -i {kind}.in", kind + ".out")

def run(name, command, out):
    with open(f"{name}/{out}", "w") as o: subprocess.run(command.split(), cwd=name, stdout=o, stderr=subprocess.STDOUT, env=dict(os.environ, OMP_NUM_THREADS="1"), check=True)

for name in sys.argv[1:]:
    os.makedirs(name, exist_ok=True); lat, a, el, *_, top = ALL[name]; pw(name, "scf", "K_POINTS automatic\n16 16 16 0 0 0"); fermi = float(re.findall(r"Fermi energy is\s+([\d.]+)", open(name + "/scf.out").read())[-1])
    pw(name, "nscf", f"K_POINTS crystal\n{len(KS)}\n" + "\n".join("%.12f %.12f %.12f %.12f" % (*k, 1 / len(KS)) for k in KS), "nbnd=44, nosym=.true., noinv=.true.,")
    cell = [(1, 1, 1), (-1, 1, 1), (-1, -1, 1)] if lat == 3 else [(-1, 0, 1), (0, 1, 1), (-1, 1, 0)]
    open(name + "/w.win", "w").write(f"num_bands = 36\nnum_wann = 18\nexclude_bands = 1-8\nspinors = true\nbegin projections\n{el}: s;p;d\nend projections\ndis_froz_max = {fermi + top}\ndis_num_iter = 400\ndis_conv_tol = 1d-7\ndis_mix_ratio = 1.0\nnum_iter = 0\nwrite_hr = true\nwrite_tb = true\nuse_ws_distance = false\nfermi_energy = {fermi}\nbegin unit_cell_cart\nbohr\n"
        + "\n".join("%.10f %.10f %.10f" % tuple(a / 2 * x for x in v) for v in cell) + f"\nend unit_cell_cart\nbegin atoms_frac\n{el} 0 0 0\nend atoms_frac\nmp_grid = {N} {N} {N}\nbegin kpoints\n" + "\n".join("%.12f %.12f %.12f" % k for k in KS) + "\nend kpoints\n")
    run(name, "wannier90.x -pp w", "pp.out"); open(name + "/p2w.in", "w").write(f"&inputpp\nprefix='{name}', outdir='out', seedname='w', write_uHu=.true., uHu_formatted=.false., write_uIu=.true., uIu_formatted=.false. /\n")
    run(name, "mpirun -np 2 pw2wannier90.x -i p2w.in", "p2w.out"); run(name, "wannier90.x w", "w.out"); print(name, "Fermi energy", fermi, "eV", flush=True)
