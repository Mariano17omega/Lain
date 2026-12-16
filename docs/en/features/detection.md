# Automatic detection

Each file is classified by what it **contains** (`core/sniff.py`), never by name: `bands.in` may be a `pw.x` or a
`bands.x` input. Each calculation module then declares the **roles** (`FileRole`) it needs and `core/detection.py`
runs every module of `REGISTRY` over the folder.

| Badge | Module | Needs |
|---|---|---|
| `BANDS` | bands | pw.x `bands`, bands.x output, Fermi energy (SCF) |
| `PDOS` | PDOS | `pdos_atm#*` files (in the folder or `orbitals/`), SCF/NSCF |
| `RELAX` | relax / vc-relax | pw.x output with `calculation` relax/vc-relax |
| `CONV` | convergence test | SCFs in `outputs/` where only the cutoffs or only the mesh change (the mesh comes from `inputs/`) |
| `SCF` | SCF convergence | pw.x output |
| `TPW` | thermo_pw (no plot) | `thermo_control` (`&INPUT_THERMO`) or a thermo_pw output |
| `W90` | Wannier90 and BoltzWann (no plot) | a `.win` or BoltzWann data files |
| `CALC` | generic | any QE output/input (enables Summary and 3D) |

- Missing SCF: looked up in sibling `*scf*` folders. Any missing role can be mapped by hand (mapping dialog,
  remembered per folder in `.lain/`).
- A thermo_pw folder is never a `RELAX`: the `relax` input in it is the one thermo_pw reads.
- File states: besides QE outputs, `.wout` (`wannier90.x`) and `.wpout` (`postw90.x`) show `OK` / `INCOMPLETO`, by the
  `All done` line they end on (`.nnkp written.` for `wannier90.x -pp`). A `pw2wannier90.x` input is told apart from a
  `pp.x` one by its `seedname`, `wan_mode` or `write_*` keys.
- Spin-polarized: bands from two `bands.x` runs (`spin_component` 1 and 2) and two-channel PDOS are recognized.
- Cached by `(path, mtime, size)`; `sniff` reads only the head and tail of large files.

See the diagram in [Architecture ▸ Detection](../architecture/detection.md).
