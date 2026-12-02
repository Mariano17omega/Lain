# Elastic constants (thermo_pw)

The elastic constants of a bulk with `thermo_pw.x`, from its SCF.

- **Files**: `thermo_pw.qsub`, `thermo_<prefix>.in` (the `pw.x` input thermo_pw reads), `thermo_control`
  (`what = 'scf_elastic_constants'`; thermo_pw reads it by that name, so it has no *File name* field) and
  `geracao.md`.
- **`ibrav` conversion**: an SCF with `ibrav = 0` is rewritten with the `ibrav` of its lattice, on the primitive cell
  (fewer atoms, and thermo_pw runs faster). `nbnd`, `tot_charge` and `tot_magnetization` are divided by the number of
  lattice points, and the k-mesh is redone with the SCF's density; check the notes and `geracao.md`. In Advanced mode:
    - **Convert to ibrav ≠ 0** (checked): unchecked, the input stays as the SCF;
    - **Symmetry tolerance** (`symprec`, default `1e-3` Å, above 0 and at most `0.1`);
    - **k-point mesh**: empty, it shows the one the conversion picked; typed, it is the one written to the input.
- A conversion that is not possible (a `CONSTRAINTS` card, `HUBBARD` with `V` terms, a tolerance out of range…)
  **does not block**: the input keeps `ibrav = 0`, and the note says why. An SCF with `ibrav ≠ 0` is used as it is.
- **Raise nstep (relax)** (Standard mode, unchecked): thermo_pw relaxes the ions in every strain, with 20 steps.
  Checked, the **Maximum steps** field (`nstep`, default 100, or the SCF's when above 20) shows and the input becomes
  `calculation = 'relax'`, with `&IONS` and `ion_dynamics = 'bfgs'` (the only one thermo_pw takes). With 2 to 19, each
  relaxation gets fewer steps than the default, and a warning says so.
- **Force threshold** (`forc_conv_thr`, Advanced mode): starts as the SCF has it. The thermo_pw manual recommends a
  value below `pw.x`'s default (`1.0D-3`), for example `1.0D-4`; a warning reminds you.
- The other keys of the SCF do not change (thermo_pw turns `tstress` on when it needs it).
- **Script**: makes `./tmp` and runs `thermo_pw.x -nk`; the output is `thermo_<prefix>.out`. If any relaxation uses up
  `nstep`, the [job is marked as failed](index.md#check-step).

Code: `core/calc_create/types/thermo_pw.py` (the conversion in `core/calc_create/ibrav/`); templates
`qsub/thermo_pw.qsub.j2` and `qe/thermo/thermo_control.j2`.
