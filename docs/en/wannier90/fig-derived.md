# κ_e, PF and ZT_e (and Other direction)

The three figures on this page do not come from a BoltzWann table: Lain computes them by combining those of
[S, σ, σS and K](fig-transport.md), in the same plane block, with the same
[points without carriers](fig-transport.md#masks) and, in σ, σS, K, κ_e and PF, with the same
[surface correction](layer-2d.md#surface-correction), if on. All of them start from the same tensor product:

$$
P = S^{\mathsf T}\,\sigma\,S, \qquad P_{il} = \sum_{jk} S_{ji}\,\sigma_{jk}\,S_{kl} .
$$

```mermaid
flowchart TD
    A["plane tensors: σ, S and K<br/>(with the surface correction, if on)"] --> B["P = Sᵀ σ S"]
    B --> C["κ_e = K − T·P"]
    B --> D["PF_ii = P_ii"]
    C --> E["numerical noise:<br/>κ_e,ii ≤ 10⁻⁶·K_ii becomes zero"]
    D --> F["ZT_e = T·PF_ii / κ_e,ii"]
    E --> F
    A --> G{"Other direction on?"}
    G -- yes --> H["projects on n: x_n = nᵀ X n<br/>κ_e,n = K_n − T·P_n"]
    G -- no --> I["diagonal and<br/>off-diagonal components"]
```

## Electronic thermal conductivity (κ_e) {#kappa-e}

**What it is.** The thermal conductivity of the electrons in **open circuit** (null current), which is the one that enters
ZT. For an isotropic medium, $\kappa = K - T\sigma S^2$ ([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587)); with
tensors,

$$
\kappa_e = K - T\, S^{\mathsf T}\sigma S .
$$

The transpose matters because S is not symmetric (the Onsager relation links the two cross coefficients by a
transposition).

**Steps.** The file's $K$ minus $T\,P$ at each (μ, T) point, against $\mu - E_F$. At the points without carriers κ_e is
zero. Inside a gap, K and $T\,P$ are two almost equal numbers and the difference loses digits: when $\kappa_{e,ii} \le 10^{-6}\,K_{ii}$ (more than
six digits lost, or a negative value), the diagonal is also set to zero, instead of being drawn as noise.

**Units.** W/(m·K), **proportional to τ**, per cell volume (it needs the surface correction on a surface).

**Warnings.** The points without carriers and those set to zero as noise.

## Power factor (PF) {#pf}

**What it is.** The thermoelectric power factor, in W/(m·K²), **proportional to τ**.

**Equation.** The diagonal of $P$,

$$
\mathrm{PF}_{ii} = (S^{\mathsf T}\sigma S)_{ii} = \sum_{jk} S_{ji}\,\sigma_{jk}\,S_{ki} ,
$$

and **not** $S_{ii}^2\,\sigma_{ii}$: the two coincide only when S and σ are diagonal. With the off-diagonal terms, using
$S_{ii}^2\sigma_{ii}$ would break the identity that links the three quantities,

$$
T \cdot \mathrm{PF}_{ii} + \kappa_{e,ii} = K_{ii},
$$

which holds in each component because PF and κ_e use the same contraction.

**Steps.** The tensor $P$ already computed, only the diagonal, with the surface correction, if on.

## Electronic ZT (ZT_e) {#zt-e}

**What it is.** The figure of merit **without** the lattice part, hence an **upper bound** of ZT:

$$
ZT_{e,ii} = \frac{T\cdot \mathrm{PF}_{ii}}{\kappa_{e,ii}} .
$$

With $x = T\cdot\mathrm{PF}/K$, $ZT_e = x/(1-x)$ holds: ZT_e diverges when $x \to 1$, that is, when $\kappa_e \to 0$.

**Why it depends neither on τ nor on the vacuum.** PF and κ_e are proportional to τ and to the same volume factor; in the
ratio, they cancel. That is why the figure has no surface-correction section.

**Steps.** $T\cdot\mathrm{PF}_{ii}/\kappa_{e,ii}$ at each point, on the diagonal, on a **log scale from 1e-4**. Where
$\kappa_{e,ii} = 0$ the ratio has no finite value, and ZT_e is set to zero. The diagnostic counts these points outside the gap.

**Warnings.** The maximum of ZT_e per component (at 300 K, or the temperature nearest on the grid), at which μ it occurs,
and the points without carriers. A high ZT_e with μ inside a gap is a sign of noise or of a spurious band
([How to trust a result](quality.md#spurious)), not of a good thermoelectric.

The ZT with the lattice conduction is in [κ_L and total ZT](fig-kappa-l.md#zt-total).

## Other direction {#direction}

By default the figures show the Cartesian components. In **Other direction** (Transport section, off by default) Lain
projects each tensor $X$ onto the unit vector $\hat n = n/\lvert n\rvert$, given in **n_x**, **n_y** and **n_z** in the
Cartesian axes of the `.win` (the same as the BoltzWann tensors):

$$
X_n = \hat n^{\mathsf T}\, X\, \hat n, \qquad
\mathrm{PF}_n = \hat n^{\mathsf T}(S^{\mathsf T}\sigma S)\,\hat n, \qquad
\kappa_{e,n} = K_n - T\,\mathrm{PF}_n,
$$

for S, σ, σS, K and κ_e. PF_n is **not** $S_n^2\,\sigma_n$ (for the same reason as the diagonal), and
$T\,\mathrm{PF}_n + \kappa_{e,n} = K_n$ still holds. $\kappa_{e,n}$ is also set to zero when it does not exceed $10^{-6}K_n$;
ZT_e,n and ZT_n follow the same form.

The figure then has a single panel, with one curve per temperature, the Y axis with the subscript n and the title with
`n = (1, 0, 1)`; **Panels** and **Components** are off. On a surface (`boltz_2d_dir`) only the plane's two axes exist;
with n = (0, 0, 0) the figure goes back to the diagonals, with a warning.

## Where to adjust

[Plots ▸ Wannier90](../plots/wannier90.md): the Transport section (temperatures, panels, components, direction) and
Surface correction.

Code: `core/analysis/transport.py` (`TransportSet`: `power`, `kappa_e`, `zte`), `core/analysis/transport_direction.py`
(`along`) and `core/calculations/wannier90/transport_figures.py`.
