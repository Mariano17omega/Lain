# Convergence test

Total energy of the same SCF for several values of `ecutwfc` or several k-point meshes, and the point from which it stops
changing. It opens from the folder of the test, the one [Create calculation](../create-calc/convergence.md) makes or
another of the same form:

- `outputs/` with at least two finished SCFs of the same system (atoms, cell, electrons and smearing) where only the
  cutoffs change, or only the mesh;
- `inputs/` with the input of the same name as each output. The test of meshes needs it, because `pw.x` does not print
  the mesh.

The values come from what the files contain, never from their names. If the cutoffs and the mesh change together, the
folder is not recognised.

## The figure

- **Total energy**: one point per converged SCF. `ecutwfc` is a numeric axis; the meshes are evenly spaced texts, in
  the order of n1·n2·n3. The shifts only show when some mesh has one other than zero.
- **|ΔE|**: the difference between each point and the one before it, on a log scale.

An SCF that did not finish or did not converge is left out, with a warning. You can plot while the job is still running:
generate the plot again when there are more points.
An output identical to one in `previous_series_N/outputs/` is left out too: it is the local copy of a series
the [script moved](../create-calc/convergence.md).

## The convergence line

The converged point is the first one from which **every** later difference is within the tolerance: a small step followed
by a large one does not count. The upper dashed line is at the energy of that point, and the legend names it. The lower
one is at the tolerance. If the last difference is still over it, the legend says that the test did not converge.

The criterion compares each point with the one before it only. Small steps may add up: also check how much the energy
still changes from the converged point to the last one.

## Settings

| Field | Starts at |
|---|---|
| **Tolerância \|ΔE\| (Ry)** (tolerance) | 0.001, of the total energy of the cell |
| **Linha de convergência** (convergence line) | on; it controls both lines |
| **Painel \|ΔE\|** (\|ΔE\| panel) | on |

There are also the limits of `ecutwfc` and the colors. The export writes a CSV with the value changed, the energy and the
signed ΔE.

Code: `core/calculations/convergence/`.
