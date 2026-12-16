# κ_L (Slack) and total ZT

BoltzWann only computes the heat conduction of the **electrons**. In semiconductors and insulators, the lattice usually
dominates, and without it ZT is an upper bound. Lain estimates the lattice thermal conductivity, κ_L, with the **Slack
model**, from the elastic constants computed by thermo_pw and from the bulk structure, and adds it to κ_e in the
**total ZT**. Both figures require the thermo_pw folder ([where it comes from](plot-algorithm.md#availability)).

## The inputs {#inputs}

| Input | Where it comes from | Where it enters |
|---|---|---|
| $\bar M$, mean atomic mass (u) | `ATOMIC_SPECIES` of the bulk input | the prefactor |
| $V/\text{atom}$ (Å³) and $\delta = (V/\text{atom})^{1/3}$ (Å) | the bulk cell | $\theta_D$ and the prefactor |
| $n$, atoms of the **primitive** cell | spglib (tolerance 10⁻³ Å) on the bulk | $\theta_a$ and the prefactor |
| $V_P$ and $V_G$ of Voigt-Reuss-Hill (m/s) | the thermo_pw output | the Hill average |
| the mean Debye velocity (directional) | thermo_pw ("Average Debye sound velocity") | the directional average |
| $\nu$, the Hill Poisson ratio | thermo_pw | $\gamma$ |

The bulk comes from the SCF chosen for it or, without one, from the `pw.x` input that thermo_pw read (a
[layer's](layer-2d.md#layer) thermo_pw, with vacuum, does not count as the bulk).

## The model {#model}

In the form of [Toher et al. (2014)](https://arxiv.org/abs/1407.7789), eqs. 17 to 19 of the preprint (which follow
Slack, 1979, and [Morelli and Slack, 2006](https://doi.org/10.1007/0-387-25100-6_2)):

$$
\kappa_L(\theta_a) = \frac{0.849 \cdot 3\sqrt[3]{4}}{20\pi^3\left(1 - 0.514\,\gamma^{-1} + 0.228\,\gamma^{-2}\right)}
\left(\frac{k_B \theta_a}{\hbar}\right)^{2} \frac{k_B\, \bar M\, V^{1/3}}{\hbar\, \gamma^{2}},
\qquad
\kappa_L(T) = \kappa_L(\theta_a)\,\frac{\theta_a}{T},
$$

with $V$ the volume of the primitive cell, $V^{1/3} = n^{1/3}\delta$. Gathering the factors, Lain computes

$$
\kappa_L(T) = A(\gamma)\; \frac{\bar M\, \delta\, n^{1/3}\, \theta_a^{3}}{\gamma^{2}\, T},
\qquad
A(\gamma) \simeq \frac{2.43\times 10^{-6}}{1 - 0.514/\gamma + 0.228/\gamma^{2}}
$$

in W/(m·K), with $\bar M$ in u and $\delta$ in Å (the numerical factor of $A$ already absorbs $(k_B/\hbar)^3$ and the
conversions). The γ dependence of the denominator is that of [Julian (1965)](https://doi.org/10.1103/PhysRev.137.A128).
The other ingredients:

$$
\theta_D = \frac{2\pi\hbar}{k_B}\left(\frac{3}{4\pi\,(V/\text{atom})}\right)^{1/3} v_a,
\qquad
\theta_a = \theta_D\, n^{-1/3},
\qquad
\gamma = \frac{3}{2}\,\frac{1+\nu}{2-3\nu}.
$$

- $\theta_D$ is the Debye temperature of the Debye model with the bulk's atomic density and the mean sound velocity $v_a$.
- $\theta_a$ is the **acoustic** Debye temperature, which counts only the acoustic modes (the optical ones conduct little
  heat); it comes from $\theta_D$ by $n^{-1/3}$ (eq. 18 of Toher's paper).
- $\gamma$ is the Grüneisen parameter estimated from the Poisson ratio
  (Belomestnykh and Tesleva, 2004; [Belomestnykh, 2004](https://doi.org/10.1134/1.1666949)), finite and positive only for
  $-1 < \nu < 2/3$; outside that, Lain refuses the calculation and says why.

```mermaid
flowchart TD
    A["bulk SCF"] --> B["M̄, V/atom, δ and n<br/>(primitive cell by spglib)"]
    C["thermo_pw output"] --> D["V_P, V_G, ν and the<br/>directional velocity"]
    D --> E["v_a (one of the two averages)"]
    B --> F["θ_D = (2πħ/k_B)·(3/(4π V/atom))^(1/3)·v_a"]
    E --> F
    F --> G["θ_a = θ_D · n^(−1/3)"]
    D --> H["γ = (3/2)(1 + ν)/(2 − 3ν)"]
    G --> K["κ_L(T) = A(γ)·M̄·δ·n^(1/3)·θ_a³ / (γ²·T)"]
    H --> K
    B --> K
```

!!! example "A number to check the formulas"
    A hypothetical material with $\bar M = 28.09$ u, $V/\text{atom} = 20.0$ Å³, $n = 2$, $V_P = 8430$ m/s,
    $V_G = 5840$ m/s and $\nu = 0.22$ gives, by the Hill average, $v_a = 6351$ m/s, $\theta_D = 697$ K,
    $\theta_a = 553$ K, $\gamma = 1.366$ and $\delta = 2.714$ Å, hence $\kappa_L(300\ \text{K}) = 94.5$ W/(m·K). These are
    the numbers that **Save quantities** writes ([below](#save-quantities)).

## The two averages of the sound velocity {#averages}

The mean velocity $v_a$ of the Debye model comes from one of two averages, chosen in **Velocity average**:

$$
v_a^{\text{Hill}} = \left[\frac{1}{3}\left(\frac{1}{V_P^{3}} + \frac{2}{V_G^{3}}\right)\right]^{-1/3},
\qquad
v_a^{\text{dir.}} = \left\langle \frac{1}{v^{3}} \right\rangle^{-1/3} .
$$

- **Hill (isotropic)** uses the velocities of an isotropic polycrystalline aggregate, from the Voigt-Reuss-Hill moduli
  ([Anderson, 1963](https://doi.org/10.1016/0022-3697(63)90067-2)). It is reasonable in a weakly anisotropic crystal, and
  in a layered material it can give a much larger κ_L.
- **Directional (thermo_pw)** (the default) is the "Average Debye sound velocity" that thermo_pw prints: the average of $1/v^3$ of the
  three acoustic modes over all directions, computed from the whole elastic tensor by the Christoffel equation. With it,
  θ_D is thermo_pw's own "Debye temperature".

```mermaid
flowchart TD
    P{"Velocity average<br/>of the panel"} -- "Directional (default)" --> Q{"did thermo_pw print the<br/>directional velocity?"}
    Q -- yes --> D["directional v_a"]
    Q -- no --> H["Hill v_a, with a warning"]
    P -- "Hill" --> H
    D --> M["θ_D, θ_a and κ_L(T)"]
    H --> M
```

The warnings of the two figures show the two averages side by side ($v_a$, $\theta_D$, $\theta_a$ and κ_L at 300 K). When
the bulk's density ($\bar M$ over the volume per atom) differs by more than 0.5 % from thermo_pw's "Density of this
solid", the warnings show both densities: the elastic constants are of another structure, and κ_L mixes two crystals.

## Where the 1/T law holds {#validity}

The form $\kappa_L \propto 1/T$ is the Umklapp regime, and it holds for $T \gtrsim \theta_a$
(Slack, 1979; [Morelli and Slack, 2006](https://doi.org/10.1007/0-387-25100-6_2)).
Below $\theta_a$ the curve is an extrapolation and **overestimates** κ_L (and therefore underestimates ZT). That is why the
κ_L figure shades the range $T < \theta_a$, with a line at $\theta_a$ (**Mark T < θ_a**, on by default), and the total ZT
warns about each temperature drawn below $\theta_a$. The curve runs from the lowest temperature of the grid (or 50 K) to
the highest, in 200 points.

## Total ZT {#zt-total}

$$
ZT_{ii} = \frac{T\cdot \mathrm{PF}_{ii}}{\kappa_{e,ii} + \kappa_L}.
$$

PF and κ_e are those of [κ_e, PF and ZT](fig-derived.md), on the diagonal and, on a surface, with the
[surface correction](layer-2d.md#surface-correction). κ_L is the bulk's or, with the **2D approximation** on, the
[layer's](layer-2d.md#layer); it is **not** multiplied by the surface factor and is the same in all components
(isotropic). Since PF and κ_e are proportional to τ and κ_L is not, the total ZT depends on the chosen
[τ](fig-transport.md#tau).

!!! warning "Conventions of the total ZT"
    - On a surface **without** the correction, σ and κ_e are diluted by the vacuum and the ZT mixes supercell quantities
      with the bulk's κ_L; the warning says so.
    - The bulk's isotropic κ_L is added to κ_e in the plane of a material that may be very anisotropic.

## Save quantities {#save-quantities}

The **Save quantities** button of the κ_L and total ZT figures writes `<seed>_grandezas.md` in `plots/` (without
overwriting: `_2`, `_3`…), in the interface language: the folder, the date and the files read; the inputs of the table
[above](#inputs); the two averages side by side, with κ_L at each temperature of the grid and the one used marked; and the
formulas with their sources. It serves to check the calculation later without opening the original files. Without κ_L
(thermo_pw or the bulk missing), the button is off and the tooltip says why.

## Where to adjust

[Plots ▸ Wannier90 ▸ Lattice thermal conductivity](../plots/wannier90.md#lattice-thermal-conductivity-slack).

Code: `core/analysis/slack.py` (`slack_info`, `hill_velocity`), `core/analysis/bulk.py`,
`core/calculations/wannier90/kappa_slack.py`, `render_kappa.py` and `quantities.py`.
