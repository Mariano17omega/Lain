# Convergence test

Computes the total energy for several values of **one** parameter, with the rest of the SCF unchanged: the cutoff
energy (`ecutwfc`, with `ecutrho` along) or the k-point mesh. The folder has **one** input and **one** script; the
script makes the inputs of the series on the cluster and runs one SCF at a time, in the same job.

- **Files**: `scf_<prefix>.in` (the base input, already with the first value of the series), `convergence.qsub`.
- **Folder**: `Conv_ecutwfc` or `Conv_kpoints`, as the **Vary** field says.

## Cutoff energy

| Field | Starts at |
|---|---|
| Initial and final ecutwfc, and step (Ry) | 40, 130 and 10 |
| Pseudopotential | Manual |
| Factor (ecutrho / ecutwfc) | the one of the source SCF |

The final value is included when a step lands on it: from 40 to 130 in steps of 10 there are 10 SCFs; from 40 to 125
the last one is 120. The form shows the list of what will run.

In each SCF, `ecutrho = factor × ecutwfc`. The pseudopotential is a shortcut for the factor:

| Pseudopotential | Factor |
|---|---|
| Norm-conserving (NC) | 4 |
| PAW | 4 |
| Ultrasoft (US/USPP) | 8 |
| Manual | what you type |

With PAW, 4 is usually enough, but it depends on the augmentation charge: compare with a larger factor in *Manual*. A
factor below 4 only gets a warning; a factor of 1 or less is refused, because `pw.x` stops with an error.

An SCF with `nr1`, `nr2`, `nr3` (or `nr1s`…) gets a warning: the FFT grid stays fixed and does not follow `ecutrho`.

## k-point mesh

One mesh per line, with the numbers separated by spaces, in the order they should run:

```
2 1 1 0 0 0
3 2 1 0 0 0
4 2 1
```

Three numbers are enough: the shifts are then 0. At least two meshes are needed, and a wrong or repeated line is named
by its number. The cutoffs stay as in the source SCF. An SCF with another kind of `K_POINTS` changes to `automatic`,
with a warning.

## What changes in the base input

- `restart_mode = 'restart'`, `startingpot = 'file'` and `startingwfc = 'file'` are removed, with a warning: each SCF
  would start from the previous one, made with another cutoff or mesh.
- `outdir` and `pseudo_dir`, as in the other types. The rest stays the same.

## The script

1. Checks the whole series before the first `pw.x`.
2. For each value, copies the base input into `inputs/` changing only the value, and reads the copy again to check it.
3. Waits 0 to 9 seconds, at random, so that one SCF does not get in the way of the next.
4. Runs `pw.x`, [checks the step](index.md#check-step) and adds the energy to the table.

The job ends at the first SCF that fails, and the table keeps the finished points. What appears in the folder:

| Vary | Inputs | Outputs | Table (value and energy in Ry) |
|---|---|---|---|
| Cutoff energy | `inputs/ecutwfc40.in` | `outputs/ecutwfc40.out` | `total_energy_vs_ecutwfc.txt` |
| Mesh | `inputs/kpt2_1_1_0_0_0.in` | `outputs/kpt2_1_1_0_0_0.out` | `total_energy_vs_kpoints.txt` |

- **Other values**: change them at the top of the script (`ECUT_START`, `ECUT_STOP`, `ECUT_STEP` and `ECUTRHO_FACTOR`,
  or the `KMESHES` list) and submit it again. The table starts over; the inputs and outputs of the other values stay.
- **Another `ecutrho` factor or base input**: the earlier series does not mix into the plot. The script moves `inputs/`,
  `outputs/` and the table into `previous_series_1/` (then `_2`, and so on), which can be plotted too. The file
  `series_settings.txt` keeps the settings of the current series. A pull deletes nothing, so your local copy keeps the old
  outputs in `outputs/`; the plot knows them by the copy in `previous_series_N/` and leaves them out, with a note.
- **Pools (`nk`)**: one value serves the whole series, chosen by the smallest mesh.
- **Cancelling**: Lain stops the SCF that is running, and the next ones do not run.

With two points ready, the folder already opens in the [plot of the test](../plots/convergence.md).

Code: `core/calc_create/types/convergence.py`, `convergence_fields.py` and `core/calc_create/series.py`; template
`resources/templates/qsub/convergence.qsub.j2`.
