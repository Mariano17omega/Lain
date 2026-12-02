# BoltzWann DOS

The figure shows the density of states of the bands **interpolated** by Wannier90, in states/eV/cell (already with the
spin factor), and, with the PDOS folder, the total DOS of `projwfc.x` on the same scale. Comparing the two is a direct test
that the interpolation does not invent states.

## Files read

- `<seed>_boltzdos.dat`: the BoltzWann DOS, the broadening width and the cell volume (in the header);
- the `projwfc.x` output of the **PDOS folder**: the total DOS `pdos_tot`, E_F and `degauss` (in Ry).

## What each curve is

**BoltzWann.** `postw90.x` sums, on the `kmesh` mesh, a Gaussian of fixed width $w$ at each interpolated eigenvalue
($w$ = `boltz_dos_smr_fixed_en_width` = 0.03 eV in the generated `.win`, step of 0.01 eV):

$$
g(E) = \frac{g_s}{N_k} \sum_{n\mathbf{k}} \delta_w\!\left(E - \varepsilon_{n\mathbf{k}}\right),
\qquad g_s = 2 \ (\texttt{num\_elec\_per\_state}).
$$

With $g_s = 2$, the integral of g(E) is $2 \times$ `num_wann`: the figure's diagnostic checks that number
([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587)).

**projwfc.** The total DOS of `projwfc.x` is that of the DFT states on the NSCF mesh of the PDOS folder, with its own
Gaussian broadening, `degauss` (in Ry). If the output does not carry `degauss`, Lain uses 0.01 Ry and says so.

## Why the BoltzWann DOS is broadened

The two Gaussians have different widths. Written in the form $e^{-x^2}/\sqrt\pi$ with $x = \Delta E / \text{width}$, the
standard deviations are

$$
\sigma_{qe} = \frac{\mathrm{degauss}\cdot \mathrm{Ry}}{\sqrt 2}, \qquad \sigma_{bw} = \frac{w}{\sqrt 2},
\qquad \sigma_{extra} = \sqrt{\sigma_{qe}^2 - \sigma_{bw}^2}
$$

(with Ry = 13.6057 eV). Since Gaussians add their variances when convolved, convolving the BoltzWann DOS with a Gaussian
of $\sigma_{extra}$ gives a curve as wide as the `projwfc.x` one. If $\sigma_{qe} \le \sigma_{bw}$, there is nothing to
add and the curve stays as it is.

```mermaid
flowchart TD
    A["degauss of projwfc.x (Ry)<br/>0.01 Ry if there is none"] --> B["σ_qe = degauss · Ry / √2"]
    C["BoltzWann width w (eV)<br/>in the _boltzdos header"] --> D["σ_bw = w / √2"]
    B --> E["σ_extra = √(σ_qe² − σ_bw²)"]
    D --> E
    E --> F["convolves the BoltzWann DOS<br/>with a Gaussian of σ_extra"]
    F --> G["broadened BoltzWann curve,<br/>comparable to the projwfc one"]
    G --> H["∫DOS in each DFT gap"]
```

The figure draws three curves: BoltzWann's (as it came out), the `projwfc.x` one (dashed) and the broadened BoltzWann one.

## The integral inside a gap {#gap-integral}

A DFT gap ([how it is defined](fig-bands.md#gaps)) must have no states. For each gap $[a, b]$, the diagnostic integrates
the DOS over $[a + 3\sigma,\; b - 3\sigma]$, leaving out 3σ of the broadening's tail at each edge (with the σ of each curve;
a gap narrower than 6σ is not integrated):

$$
N_{gap} = \int_{a+3\sigma}^{b-3\sigma} g(E)\, dE .
$$

The `projwfc.x` one should be practically zero. If the BoltzWann one is clearly larger, the interpolation has states where
the DFT has none: it is the symptom of the spurious band described in [DFT × Wannier90 bands](fig-bands.md#comparison) and
in [How to trust a result](quality.md#spurious), and the transport with μ in that gap is not valid.

!!! warning "Each curve uses the E_F of its own folder"
    The BoltzWann DOS is shifted by the Wannier90 folder's E_F and the `projwfc.x` one by the PDOS folder's (that of its
    NSCF, otherwise that of the SCF). If the two differ, the curves appear shifted relative to each other; check the
    diagnostic's E_F lines.

## Where to adjust

Energy window, showing the `projwfc.x` DOS, colours and style: [Plots ▸ Wannier90](../plots/wannier90.md).

Code: `core/calculations/wannier90/render_bands.py` (`dos_curves`, `draw_dos`), `core/analysis/dos_compare.py`
(`gaussian_sigmas`, `broaden`, `gap_integral`) and `core/qe/wannier90/boltzwann.py` (`read_boltzdos`).
