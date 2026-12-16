# Convert an input

In the **Ferramentas** (Tools) menu, two windows convert a ready `pw.x` input (scf, relax, nscf, bands…) without changing
the physical structure: **Converter unidades do input…** (convert the input's units) and **Converter ibrav = 0…**
(convert ibrav = 0). A third one makes an input from a [CIF](#cif-to-a-pwx-input).

1. Select the input in "Arquivos" (Files) before opening the window, or use **Escolher…** (Choose) inside it.
2. The window shows what it read (`ibrav`, units, number of atoms) and the converted input, with the changed lines
   highlighted.
3. **Salvar** (Save) creates a new file in the input's folder: `scf.in` becomes `scf-units.in` or `scf-ibrav.in` (then
   `scf-units_2.in`, …). The original never changes.

Comments, species, `if_pos` and the other cards stay as they were.

## Units

| | Units |
|---|---|
| Cell (`CELL_PARAMETERS`) | `angstrom`, `bohr`, `alat` |
| Positions (`ATOMIC_POSITIONS`) | `angstrom`, `bohr`, `alat`, `crystal` |

- With `ibrav ≠ 0` the cell comes from `ibrav` and `celldm`, so only the positions change.
- An omitted unit is the one `pw.x` would assume, and it is written in the new file.
- Cell to `alat`: takes the input's `celldm(1)` or `A`; without them, writes `celldm(1)` with the length of the first vector.
- Cell from `alat` to `angstrom` or `bohr`: `celldm(1)` and `A` are removed, because `pw.x` stops with *lattice parameter
  specified twice*. `alat` becomes the length of the first vector; if it changed, positions in `alat` and k-points in
  2π/alat are rescaled to the same points, and the window says so.

!!! warning "Other inputs in 2π/alat"
    If `alat` changed, what is in 2π/alat in **other** inputs (the `xq` of `ph.x`, for example) still has the old value:
    review them.

## ibrav = 0

Finds the lattice with spglib and rewrites the input with its `ibrav`, on the **primitive cell**. It is the same
conversion as the [Elastic constants](../create-calc/thermo-pw.md) type.

- **Tolerância de simetria (symprec, Å)** (symmetry tolerance): how far an atom may be from its symmetric position
  (default `0.001`, up to `0.1`).
- The report gives the space group, lattice, `celldm`, atoms before and after, volume per atom, largest deviation and
  `K_POINTS`.
- `nbnd`, `tot_charge` and `tot_magnetization` are divided along with the cell; the notes say what changed.
- The conversion may change the axes and the origin of the cell. An input with `tefield`, `gate` or `lelfield` is
  refused when its field would end up elsewhere; `cell_dofree` and, with `lspinorb`, `angle1`/`angle2` get a note.

## The check

Before writing, the converted text is read back and compared with the original; if the structure is not the same,
nothing is written.

- **Units**: no atom or cell vector may move more than 10⁻⁶ Å. With `ibrav = 0`, ASE reads the text too, as a second
  opinion.
- **ibrav = 0**: spglib moves the atoms to their exact symmetric positions, so the limit is the larger of 2 × `symprec`
  and 10⁻⁴ Å. The actual deviation is in the report.

Refused, with the reason: `space_group`, `crystal_sg`, repeated cards (`neb.x` inputs), `celldm` without an index and
expressions in place of numbers (`1/3`).

## CIF to a pw.x input

**Converter CIF para input do pw.x…** (Convert CIF to a pw.x input) makes an input with only the structure of a CIF
(from a database, for example). The window starts with the selected `.cif`, shows the formula, the space group, the cell
and the number of atoms, and **Salvar** writes beside the CIF: `Ilite.cif` becomes `Ilite.in` (then `Ilite_2.in`, …).

- Every atom of the CIF's cell goes out, with the symmetry applied, with `ibrav = 0`, `CELL_PARAMETERS angstrom` and
  `ATOMIC_POSITIONS crystal`. The **Célula primitiva** (primitive cell) box reduces to the primitive cell without moving
  atoms.
- What depends on the calculation is written as `???`: `pseudo_dir` (unless `config.yaml` has `jobs.pseudo_dir`),
  `ecutwfc`, `ecutrho`, the pseudopotential files and `K_POINTS`. With `???`, `pw.x` stops while reading instead of
  silently using a default; the [viewer](viewer.md) marks each one as **Valor a preencher** (value to fill in).
- Once filled, the `ibrav` of the lattice comes from **Converter ibrav = 0…** (which needs `K_POINTS` filled).

!!! warning "Disordered CIF"
    A `pw.x` input has one atom per site. The window says, above the preview, what was lost: sites with more than one
    species (the majority one goes in), partly empty sites (they go in full) and elements the CIF declares without a
    position (often hydrogen). Check each warning before running.

A CIF without a cell or atoms, unreadable, or with two positions of one atom closer than 0.5 Å is not converted. A CIF
with several structures uses the first one. Without the list of symmetry operations, the group is expanded in its first
setting (origin, axes), and the window asks you to check.

## In the detection

The converted file changes neither the plots nor the Summary of the folder until somebody runs it: `bands-units.in` is
ignored by the [detection](detection.md) while `bands.in` is in the folder and there is no `bands-units.out`.

Code: `core/calc_create/convert/` (reading, units, CIF, check, writing), `core/calc_create/ibrav/`, `ui/dialogs/convert/`,
`ui/tools/convert_controller.py`.
