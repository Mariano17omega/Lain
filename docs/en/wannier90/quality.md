# How to trust a result

No warning stops a figure from opening: Lain draws and **says what it found**. This page shows the order in which the
panel's warnings are worth reading, the cause of the most serious problem (the spurious band in the gap) and what the
method does not solve, even with every check passing.

## The reading order

```mermaid
flowchart TD
    A["I opened the figures"] --> B{"did the disentanglement converge?"}
    B -- no --> B1["raise dis_num_iter<br/>and run wannier90.x again"]
    B -- yes --> C{"did the wannierisation converge?"}
    C -- no --> C1["raise num_iter<br/>and use conv_window"]
    C -- yes --> D{"is there a × inside a DFT gap, or a BoltzWann<br/>∫DOS in a gap well above the projwfc one?"}
    D -- yes --> D1["spurious band: redo with windows that<br/>cover the bands of interest"]
    D -- no --> E{"× or ■ in the frozen window,<br/>far from the mesh points?"}
    E -- yes --> E1["interpolation error: poorly localised functions<br/>→ SCDM, more iterations or a finer mesh"]
    E -- no --> F{"do the E_F, the volume and the<br/>sign of σS check out?"}
    F -- no --> F1["compare only runs of the same structure<br/>and the same cutoffs"]
    F -- yes --> G["reliable bands and transport,<br/>on the scale of the chosen τ"]
```

## Convergence of the Wannierisation {#convergence}

Lain reads the `.wout` with the same name as the `.win` and shows, in all the figures:

- **Disentanglement.** `wannier90.x` reached `dis_num_iter` without writing that the convergence criterion was satisfied.
  Outside the frozen window, the extracted subspace is not the optimal one, and the interpolation loses accuracy.
  Wannier90's default is `dis_num_iter` = 200; the generated `.win` uses 2000. Without disentanglement
  (`num_wann` = `num_bands`), nothing is said.
- **Wannierisation.** `wannier90.x`'s convergence message is only written with `conv_window` greater than 1 (the generated
  `.win` uses 3; the default is −1, which runs the `num_iter` iterations without testing). Without it, Lain compares the
  total spread of the last two printed iterations and warns if it changed by more than 0.01 %.
- **Spreads.** The total spread is the sum of three terms,

  $$
  \Omega = \Omega_I + \Omega_D + \Omega_{OD},
  $$

  where $\Omega_I$ is gauge invariant and is what the disentanglement minimises, and $\Omega_D + \Omega_{OD}$ is what the
  wannierisation minimises ([Marzari et al., 2012](https://arxiv.org/abs/1112.5411)). Lain shows the four values of the
  final state and the largest spread of a single function, in Å². The smaller they are, the more localised the functions;
  a spread of about 100 Å² corresponds to a radius of the order of 10 Å, comparable to a small cell, and such a function is
  not interpolated well by the mesh used (the accuracy of the interpolation grows with the localisation and with the
  number of points of the original mesh; [Yates et al., 2007](https://arxiv.org/abs/cond-mat/0702554)).
- **No final state** (the job was interrupted, or the `.wout` is only that of `wannier90.x -pp`) and **no `.wout`** (the
  convergence was not checked) are also warnings.

Wannier90's own tutorial 16 tells you to check both convergences in the `.wout` before using the result
([Wannier90, tutorial 16](https://wannier90.readthedocs.io/en/latest/tutorials/tutorial_16/)).

## The spurious band in the gap {#spurious}

It is the artefact that misleads most, because the transport figure looks perfectly normal:

```mermaid
flowchart LR
    A["the frozen window does not reach the conduction band<br/>(or μ ± 10 kT leaves it)"] --> B["the disentanglement mixes valence and conduction<br/>states of the outer window"]
    B --> C["the projected Hamiltonian has eigenvalues<br/>at energies of the DFT gap"]
    C --> D["spurious band: × in the bands' gap<br/>and BoltzWann ∫DOS above the projwfc one"]
    D --> E["BoltzWann integrates those bands as real:<br/>S, σ and κ with μ in the gap are an artefact"]
```

Outside the frozen window, the disentanglement forms linear combinations of the outer window's states that minimise
$\Omega_I$ ([Souza et al., 2001](https://arxiv.org/abs/cond-mat/0108084)); mixing a conduction state with a valence one
gives eigenvalues at any intermediate energy, including in the gap, and BoltzWann does not know they are false. The
symptom is in two figures: **×** inside the gap in [DFT × Wannier90 bands](fig-bands.md#comparison) and a BoltzWann ∫DOS
in a gap much larger than that of `projwfc.x` in [DOS](fig-dos.md#gap-integral). The remedy is to redo the calculation
with Lain's [windows](windows.md), which make the frozen window cover the μ range plus 10 kT, and only use the transport
with μ in the gap and on the conduction side after that.

## What each group of warnings says

| Group | What it checks | If it appears |
|---|---|---|
| Convergence | the items above | raise the iterations; look at the localisation |
| E_F and windows | each folder's E_F and the outer and frozen windows in E − E_F | the E_F should coincide; otherwise the comparison is between different scales |
| τ | the τ used, and whether it came from the `.wpout`, the `.win` or the default | see [τ](fig-transport.md#tau) |
| Cell | the `.win` volume against BoltzWann's (tolerance of 0.05 Å³) and the 2D block in use | the `.win` and `postw90.x` should have the same cell |
| Bulk and surface | the missing bulk, the surface factor | [surface correction](layer-2d.md#surface-correction) |
| Bands | number of bands, DFT gaps, high-symmetry points, ×, ■ | [comparison](fig-bands.md#comparison) |
| DOS | expected ∫DOS (2·`num_wann`), broadenings, ∫DOS in each gap | [DOS](fig-dos.md) |
| Transport | the grid, the points without carriers, the sign of σS, the out-of-plane components, the maximum ZT_e | [S, σ, σS and K](fig-transport.md#masks) |
| thermo_pw and κ_L | whether it finished (`JOB DONE`), the atoms, the densities, the two averages, T < θ_a, the maximum ZT | [κ_L](fig-kappa-l.md) |
| Missing | the folders that were not given and what ceases to exist | give the folder in **Wannier90 folders…** |

## What the method does not solve {#limits}

- **The CRTA and τ.** τ is a parameter, and the quantities proportional to it only hold on the chosen scale
  ([τ](fig-transport.md#tau); [Ganose et al., 2021](https://doi.org/10.1038/s41467-021-22440-5) show the limits of the
  approximation).
- **The DFT gap.** A functional that underestimates it (PBE, for example) makes bipolar transport start too early in the
  S(T) curves at high temperature. BoltzWann has a "scissor" (`boltz_bandshift` and related keys, in the `postw90.x`
  manual) that Lain does not write: if you want to use it, edit the `.win` and run `postw90.x` again.
- **The BoltzWann mesh.** The `kmesh` is 60 per axis, unrelated to the cell size. Wannier90's tutorial 16 suggests
  repeating `postw90.x` with another mesh and checking that the transport does not change
  ([Wannier90, tutorial 16](https://wannier90.readthedocs.io/en/latest/tutorials/tutorial_16/)).
- **Spin.** Only one channel: `nspin = 2` and `noncolin` are refused when the calculation is created. An odd number of
  electrons with `nspin = 1` passes without a warning, and in a half-filled narrow band that can be an artefact (a radical
  adsorbate without spin).
- **κ_L.** It is the Slack model, with the caveats of [κ_L](fig-kappa-l.md#validity) and, for a layer, of
  [2D layer](layer-2d.md#layer).

All the sources of each equation and each choice are in [References](references.md).
