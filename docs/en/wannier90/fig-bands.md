# DFT × Wannier90 bands

The figure puts the bands interpolated by Wannier90 (line) over the DFT ones (circles), with the energy windows, the gaps
and the marks where the two sets disagree. It serves to decide whether the Wannier functions reproduce the bands that
matter **before** trusting the transport, which uses exactly that interpolation.

## Files read

- `<seed>_band.dat` and `<seed>_band.labelinfo.dat` (Wannier90's bands and the path's high-symmetry points),
  `<seed>.eig` (the DFT eigenvalues on the NSCF mesh) and the `.win` (the windows and the k-point mesh);
- the `bands.x` bands of the **bands folder**, when there is one (without it, the figure comes out without the circles
  and without the comparison).

## The interpolation the line shows

With the Wannier functions $\lvert \mathbf{R}n \rangle$ the Hamiltonian is stored in real space, and the band at **any**
k point comes from a Fourier sum followed by a diagonalisation
([Souza et al., 2001](https://arxiv.org/abs/cond-mat/0108084); [Yates et al., 2007](https://arxiv.org/abs/cond-mat/0702554)):

$$
H^{(W)}_{mn}(\mathbf{k}) = \sum_{\mathbf{R}} e^{i\mathbf{k}\cdot\mathbf{R}}\,
\langle \mathbf{0}m \rvert \hat H \lvert \mathbf{R}n \rangle ,
\qquad
U^\dagger(\mathbf{k})\, H^{(W)}(\mathbf{k})\, U(\mathbf{k}) = \mathrm{diag}\,(\varepsilon_{n\mathbf{k}}) .
$$

The disentanglement only guarantees that the eigenvalues of the **frozen window** coincide with the DFT ones **at the k
points of the NSCF mesh**. Between them, the quality of the interpolation depends on how localised the functions are and
how fine the mesh is ([Yates et al., 2007](https://arxiv.org/abs/cond-mat/0702554)). Outside the frozen window, the bands
are combinations of the outer window's states and need not resemble the DFT ones.

## The algorithm

```mermaid
flowchart TD
    A["Wannier90 bands: x in 1/Å (with 2π)<br/>bands.x bands: x in 2π/alat"] --> B["Wannier90 x × alat/2π:<br/>the same unit"]
    B --> C["E − E_F: each set by the<br/>E_F of its own folder"]
    C --> D["shades the .win windows:<br/>frozen and outer"]
    C --> E["DFT gaps: gaps ≥ 0.1 eV<br/>between the bands' ranges<br/>(bands.x and .eig)"]
    C --> F{"do the high-symmetry points of the<br/>two paths coincide?<br/>(2·10⁻³ in 2π/alat)"}
    F -- yes --> G["compares at each k<br/>of the DFT path"]
    F -- no --> H["compares only at the<br/>high-symmetry points"]
    G --> I["× Wannier90 state with no DFT state within 50 meV<br/>■ DFT state of the frozen window with no Wannier90 partner"]
    H --> I
```

### Windows {#windows}

The frozen window `[dis_froz_min, dis_froz_max]` and the outer one `[dis_win_min, dis_win_max]` of the `.win`, minus E_F,
are shaded, with the edges drawn. As in Wannier90, without `dis_froz_min` the frozen window starts at the bottom of the
outer one; without `dis_win_min` and `dis_win_max`, the outer one runs from the lowest to the highest eigenvalue of the
`.eig`; without `dis_froz_max` there is no frozen window.

### DFT gaps {#gaps}

A gap is a gap of at least 0.1 eV, in `E − E_F`, between the `(minimum, maximum)` energy ranges of all the bands: the
ranges of the `bands.x` bands and those of the `.eig` eigenvalues are sorted, those that touch are merged, and each
remaining gap of 0.1 eV or more is a gap. It is shown whole, even past ±3 eV, when it reaches the outer window, the μ grid
or ±2 eV. It is the grey shading of all the figures against μ.

### Comparison with the DFT {#comparison}

1. **At the high-symmetry points** (the labels of `_band.labelinfo.dat`): if the k point is on the NSCF mesh, the
   comparison set is the `.eig` eigenvalues there (the exact DFT); otherwise, the nearest point of the `bands.x` path.
2. **Along the path**, when the two paths have the same high-symmetry points: at each k of the DFT path, the nearest k of
   the Wannier90 path (the denser one) is used. Above the last band `bands.x` computed at that k, nothing is judged.
3. **The criterion** is a distance of 50 meV:
    - **×** is a Wannier90 state, searched in the frozen window and within ±2 eV, with no DFT state within 50 meV;
    - **■** is a DFT state of the frozen window, with no Wannier90 state within 50 meV (the 50 meV strip beside each edge
      of the window does not count: there the state may be on either side).

The figure's diagnostic says how many states were marked and at which points.

!!! info "How to read the marks"
    - A **×** inside a DFT gap, especially outside the frozen window, is the signature of a **spurious** band created by
      the disentanglement: mixed valence and conduction states give eigenvalues at any intermediate energy
      ([Souza et al., 2001](https://arxiv.org/abs/cond-mat/0108084)). Transport with μ in that gap is an artefact; see
      [How to trust a result](quality.md#spurious).
    - A **×** or **■** inside the frozen window, **far** from the mesh points, is interpolation error (poorly localised
      functions, coarse mesh), not a lost state.
    - A **■** at a point of the mesh itself deserves attention: there the states of the frozen window should be
      reproduced. Check the `.win` windows and the diagnostic's E_F lines.

!!! warning "Each set uses the E_F of its own folder"
    Wannier90's bands are shifted by the Wannier90 folder's E_F, the `bands.x` ones by the bands folder's and the
    `projwfc.x` DOS by the PDOS folder's. In an insulator with smearing, the E_F that `pw.x` prints is arbitrary within the
    gap and may differ between runs; the difference shifts a whole set and produces marks across the whole window. The
    diagnostic lists the three E_F: check that they are the same before interpreting the marks.

## Where to adjust

Windows, marks, style and colours are in the panel: [Plots ▸ Wannier90 ▸ Bands and windows](../plots/wannier90.md#bands-and-windows).

Code: `core/calculations/wannier90/render_bands.py`, `window_figures.py` and `data.py`; `core/analysis/transport.py`
(`dft_gaps`, `spurious_states`) and `core/analysis/band_match.py`.
