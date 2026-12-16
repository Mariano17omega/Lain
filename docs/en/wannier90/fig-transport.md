# Seebeck (S), σ, σS and K

The four figures on this page draw, one by one, the tables that BoltzWann writes: `_seebeck.dat`, `_elcond.dat`,
`_sigmas.dat` and `_kappa.dat`. The tensors depend on the chemical potential μ and the temperature T, so the figures are
curves against `μ − E_F`. Here are the theory behind the tables, what Lain does with them before drawing and, in each
subsection, what each figure shows. The derived quantities (κ_e, PF, ZT) are in [κ_e, PF and ZT](fig-derived.md).

## From the band structure to the tables {#tdf}

BoltzWann solves the semiclassical Boltzmann equation with a constant relaxation time τ. Everything starts from the
transport distribution function (TDF), the sum over the interpolated bands and over the Brillouin zone, with the band
velocities $v_i$ obtained from the Wannier interpolation itself
([Yates et al., 2007](https://arxiv.org/abs/cond-mat/0702554)):

$$
\Sigma_{ij}(E) = \frac{1}{V} \sum_{n\mathbf{k}} v_i(n\mathbf{k})\, v_j(n\mathbf{k})\, \tau_{n\mathbf{k}}\,
\delta\!\left(E - \varepsilon_{n\mathbf{k}}\right) .
$$

The three tensor tables are integrals of the TDF weighted by the derivative of the Fermi function $f$
([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587), eqs. 5 to 8 of the preprint):

$$
\sigma_{ij} = e^2 \!\int\! dE \left(-\frac{\partial f}{\partial E}\right) \Sigma_{ij}(E),
\qquad
(\sigma S)_{ij} = \frac{e}{T} \!\int\! dE \left(-\frac{\partial f}{\partial E}\right) (E-\mu)\, \Sigma_{ij}(E),
$$

$$
K_{ij} = \frac{1}{T} \!\int\! dE \left(-\frac{\partial f}{\partial E}\right) (E-\mu)^2\, \Sigma_{ij}(E),
\qquad
S = \sigma^{-1}(\sigma S),
$$

where σS is the matrix product of the two tensors and the integrals only see the states within a few kT of μ (the reason
for the [10 kT rule](windows.md)). σ, σS and K are symmetric (six components); S is not (nine).

### What Lain does before drawing

```mermaid
flowchart TD
    A["the four BoltzWann tables"] --> B["sorts by (μ, T) and requires the complete regular grid,<br/>the same in the four"]
    B --> C["tensors: σ, σS and K symmetric (6 components)<br/>S whole (9 components)"]
    C --> D{"boltz_2d_dir"}
    D -- "x, y or z" --> E["keeps the 2×2 block<br/>of the periodic plane"]
    D -- "no" --> F["keeps the 3×3 tensors"]
    E --> G["marks the points without carriers:<br/>singular σ, σ_ii ≤ 0 or S = 0"]
    F --> G
    G --> H["checks S = −σ⁻¹(σS) of the file<br/>and uses σS = −(σS) of the file"]
    H --> I["S, σ, σS and K figures<br/>and the derived quantities"]
```

#### The sign {#sign}

BoltzWann computes $S = -\sigma^{-1}(\sigma S)_{\text{file}}$, because the electron's charge is negative. So the physical
σS, the one for which $S = \sigma^{-1}(\sigma S)$ holds, is $-(\sigma S)_{\text{file}}$, and it is what the σS figure
draws. At each good point Lain checks the relation and keeps the largest relative error; above $10^{-3}$ a warning says
that the sign does not match the file's S.

#### The plane block {#plane-block}

On a surface (`boltz_2d_dir` = `x`, `y` or `z`) there is no response along the normal, and BoltzWann **inverts only the
2×2 block** of σ of the plane to obtain S. Lain uses the same block (for `z`, the x and y axes; for `y`, x and z) and
discards the rest. To tell whether the discarding matters, the panel's warning gives the size of the components that
involve the normal relative to the plane's first diagonal. With `boltz_2d_dir = no`, the tensors stay 3×3.

#### The points without carriers {#masks}

A point (μ, T) is marked as **bad** when

- σ is singular: $\det\sigma / \lvert \prod_i \sigma_{ii} \rvert \le 10^{-10}$;
- some diagonal $\sigma_{ii} \le 0$;
- or S is zero in every component (σ = 0 inside a gap at low temperature).

There S, σ, σS and K keep the values of the file, which inside a gap are zero (BoltzWann writes S = 0 where σ = 0), and Lain
sets [κ_e](fig-derived.md#kappa-e) to zero. The curve goes through zero instead of being interrupted; on a log scale, which
cannot show zero, it runs along the bottom edge of the panel. So a null S in a cold gap means "no carriers", not a small
Seebeck.

The panel says how many points are bad. This is expected inside a cold gap, and a sign to investigate outside it.

## τ and the constant relaxation-time approximation {#tau}

With $\tau_{n\mathbf{k}} = \tau$ (the constant relaxation-time approximation, CRTA), the TDF is proportional to τ. Then:

| Quantity | Depends on τ? |
|---|---|
| σ, σS, K, κ_e, PF | **proportional** to τ |
| S, ZT_e | no |
| Total ZT | yes (κ_L does not depend on τ) |

Lain reads the τ used in the calculation from the `.wpout` ("Relaxation time (fs)"); if there is none, from
`boltz_relax_time` in the `.win`; otherwise, it uses 10 fs, Wannier90's default, with a warning. The title of the figures
proportional to τ gives the value (`τ = 1 fs`).

!!! warning "τ is a parameter, not a result"
    The `.win` that Lain generates uses `boltz_relax_time = 1.0` fs, and the references usually use 10 fs: BoltzWann
    ([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587)) and the comparison of
    [Ganose et al. (2021)](https://doi.org/10.1038/s41467-021-22440-5) with the CRTA use τ = 10 fs, and transport
    databases tabulate the quantities per unit of τ, typically with 10⁻¹⁴ to 10⁻¹⁵ s
    ([Ricci et al., 2017](https://doi.org/10.1038/sdata.2017.85)); BoltzTraP, in particular, shows σ/τ
    ([Madsen and Singh, 2006](https://arxiv.org/abs/cond-mat/0602203)). The absolute values of σ, κ_e, PF and the total ZT
    hold on the scale of the chosen τ: comparing with an experiment requires a physically based τ.

    For another τ, edit `boltz_relax_time` in the `.win` and run `postw90.x` again (`wannier90.x` does not need to be
    repeated). Since the quantities are linear in τ, $\sigma(\tau') = \sigma(\tau)\,\tau'/\tau$ gives the scale without
    redoing the calculation.

The CRTA ignores the dependence of τ on energy and on the scattering mechanism. A physically based τ comes from the
deformation potential ([Bardeen and Shockley, 1950](https://doi.org/10.1103/PhysRev.80.72)) or from computed scattering
rates, as in AMSET ([Ganose et al., 2021](https://doi.org/10.1038/s41467-021-22440-5)).

## Seebeck (S) {#seebeck}

**What it is.** The Seebeck coefficient, the thermoelectric voltage per temperature difference in open circuit, in μV/K.
Positive with μ near the valence band (hole conduction) and negative near the conduction band. It does not depend on τ.

**Steps.** The file's tensor $S$ (9 components), in the plane block, times $10^6$
(V/K → μV/K), against $\mu - E_F$. The off-diagonal components appear dashed, **all** of them (S is not symmetric).

**Equation.** $S = \sigma^{-1}(\sigma S)$, with the file's sign $S = -\sigma^{-1}(\sigma S)_{\text{file}}$.

**Warnings.** The sign ([above](#sign)), the [points without carriers](#masks) and the out-of-plane components that the block discarded.

## Electrical conductivity (σ) {#sigma}

**What it is.** The CRTA conductivity tensor, in S/m, **proportional to τ**. The diagonals can be seen on a log scale
(**Log scale (diagonal)**), which helps near a gap, where σ falls by orders of magnitude.

**Steps.** The file's tensor $\sigma$ in the plane block and, on a surface, multiplied by the
[surface correction](layer-2d.md#surface-correction) factor; against $\mu - E_F$.

**Equation.** $\sigma_{ij} = e^2 \int dE\,(-\partial f/\partial E)\,\Sigma_{ij}(E)$.

**Warnings.** The volume: BoltzWann divides σ by the volume of the cell it received, and on a surface that cell includes
the vacuum. The panel's warning compares the `.win` volume with BoltzWann's (the `_boltzdos.dat` header) and, with the
correction on, gives the factor used.

## σS {#sigma-s}

**What it is.** The product $\sigma S$, in A/(m·K), the coefficient that couples the temperature gradient to the electric
current, also **proportional to τ**.

**Steps.** $-(\sigma S)_{\text{file}}$ in the plane block (see [the sign](#sign)), with the surface correction,
if on.

**Equation.** $(\sigma S)_{ij} = \dfrac{e}{T}\int dE\,(-\partial f/\partial E)(E-\mu)\,\Sigma_{ij}(E)$ (with the sign of $e$
of BoltzWann's convention).

**Warnings.** The sign and the points without carriers.

## K coefficient {#k-coefficient}

**What it is.** BoltzWann's K coefficient, in W/(m·K), **proportional to τ**. It is **not the electronic thermal
conductivity**: it is the response of the heat flux to the temperature gradient with a null electric field. The
conductivity that ZT uses is the open-circuit one, $\kappa_e = K - T\,S^{\mathsf T}\sigma S$
([κ_e](fig-derived.md#kappa-e)).

**Steps.** The file's tensor $K$ in the plane block, with the surface correction, if on.

**Equation.** $K_{ij} = \dfrac{1}{T}\int dE\,(-\partial f/\partial E)(E-\mu)^2\,\Sigma_{ij}(E)$.

**Warnings.** The same as σ. Remember that only the electronic part is here: in semiconductors and insulators the lattice
usually dominates heat conduction ([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587)), and that is what
[κ_L](fig-kappa-l.md) is for.

## Where to adjust

Temperatures, panels, components, log scale, the surface correction and **Other direction**:
[Plots ▸ Wannier90](../plots/wannier90.md). The μ and T grid and the TDF come from the `.win`
([fixed keys](create.md)).

Code: `core/analysis/transport.py` (`TransportSet`, `plane_block`), `core/qe/wannier90/boltzwann.py` (reading the tables
and τ) and `core/calculations/wannier90/transport_figures.py` and `render_mu.py` (the drawing).
