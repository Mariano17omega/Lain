# Surfaces: volume correction and 2D layer

A surface (slab) or a 2D material is computed in a supercell with **vacuum**. That affects two things in the figures: the
per-volume quantities of BoltzWann (σ, σS, K and, derived, κ_e and PF) and κ_L, which the Slack model derives for a 3D
crystal. This page explains the two corrections.

## Surface correction {#surface-correction}

BoltzWann divides σ, σS and K by the volume of the cell it received (the `Cell volume` of `_boltzdos.dat`). On a surface
that cell includes the vacuum, and the material looks diluted. The correction counts only the volume the material
occupies, estimated with the bulk:

$$
N = \#\{\text{supercell atoms of elements that exist in the bulk}\}, \qquad
V_{\text{material}} = N\,\frac{V_{\text{bulk}}}{N_{\text{bulk}}}, \qquad
f = \frac{V_{\text{supercell}}}{V_{\text{material}}},
$$

and σ, σS, K, κ_e and PF are **multiplied by $f$**. S and ZT_e are ratios and do not change.

```mermaid
flowchart TD
    A["supercell atoms (.win)"] --> B["N = atoms of elements the bulk has<br/>(an adsorbate of another element stays out)"]
    C["bulk: volume per atom"] --> D["V_material = N · V/atom"]
    B --> D
    E["cell of the .win:<br/>V_supercell = abs(det(a₁, a₂, a₃))"] --> F["f = V_supercell / V_material"]
    D --> F
    F --> G["σ, σS, K, κ_e and PF × f<br/>(S and ZT_e do not change)"]
```

The result is the material's own value, in **3D** SI units. In a slab made of whole layers of the bulk, $f$ is the height
of the supercell over the thickness of the material, and this form needs neither the thickness nor the direction of the
layer.

- **When it is on.** The **Surface correction** section comes checked on a surface with the bulk (the `.win` with
  `boltz_2d_dir` at `x`, `y` or `z`, or with a vacuum of at least 5 Å along some axis) and unchecked on a bulk. The
  panel's warning gives the factor and how many bulk atoms were counted.
- **Conventions.** The volume of an adsorbate **stays out** of $V_{\text{material}}$ (even though its states, in the gap,
  conduct), and an adsorbate atom of an element that the bulk also has (an H on a hydroxylated surface) counts as
  material, because the bulk does not tell the two apart.
- **Without the bulk** (neither a thermo_pw folder nor a bulk SCF), there is no correction, and the warning says so.

## κ_L of a 2D layer {#layer}

Slack's law was derived for a 3D crystal, and the elastic constants of a slab computed by thermo_pw in the supercell are
diluted by the vacuum. The **2D correction (layer)** swaps the bulk for a layer: a thermo_pw run **on the layer's
supercell**, with vacuum, in a folder beside the bulk's, chosen in the **thermo_pw folder (2D layer)** row of the folders
dialog.

```mermaid
flowchart TD
    A["thermo_pw of the layer's supercell:<br/>C_ij (kbar) of the whole cell"] --> B["vacuum axis → plane of the layer<br/>(xy, yz or xz)"]
    B --> C["C11, C22, C12 and C66 of the plane"]
    C --> D["C2D = h · C (N/m)<br/>h = cell height along the normal"]
    D --> E["K2D, Y2D, G2D and ν2D"]
    E --> F["v_L = √((K2D + G2D) / ρ2D)<br/>v_T = √(G2D / ρ2D)"]
    F --> G["Hill v_a with v_L and v_T"]
    E --> H["γ from ν2D"]
    I["thickness t<br/>(typed or automatic)"] --> J["V/atom = A · t / atoms"]
    G --> K["layer κ_L: the Slack model<br/>with M̄, n and V/atom of the layer"]
    H --> K
    J --> K
```

### The 2D moduli

thermo_pw gives $C_{ij}$ (in kbar) of the whole cell, vacuum included. With $h$ the height of the cell along the layer's
normal (vacuum and layer together, $V/A$), the moduli become 2D moduli, in N/m, with $1\ \text{kbar}\cdot\text{Å} = 0.01$
N/m (for example, $C = 1500$ kbar and $h = 20$ Å give $C^{2D} = 300$ N/m):

$$
C^{2D} = h\,C, \qquad
K^{2D} = \frac{C_{11} + C_{22} + 2\,C_{12}}{4}, \qquad
Y^{2D} = \frac{C_{11}\,C_{22} - C_{12}^{2}}{C_{11}}, \qquad
G^{2D} = C_{66}, \qquad
\nu^{2D} = \frac{K^{2D} - G^{2D}}{K^{2D} + G^{2D}},
$$

where $C_{11}$, $C_{22}$, $C_{12}$ and $C_{66}$ are those of the layer's **plane**:

| Layer normal | Plane | $C_{11}$, $C_{22}$, $C_{12}$, $C_{66}$ from thermo_pw |
|---|---|---|
| `z` | xy | C11, C22, C12, C66 |
| `y` | xz | C11, C33, C13, C55 |
| `x` | yz | C22, C33, C23, C44 |

With the layer's thickness $t$, Lain also shows the "quasi-3D" moduli $X^{3D} = X^{2D}/t$, in GPa.

### The velocities and the Slack model

The in-plane velocities come from $K^{2D}$ and $G^{2D}$, with $\rho^{2D}$ the mass of the layer's cell over its area $A$:

$$
v_L = \sqrt{\frac{K^{2D} + G^{2D}}{\rho^{2D}}}, \qquad v_T = \sqrt{\frac{G^{2D}}{\rho^{2D}}}.
$$

In an isotropic sheet they equal $\sqrt{Y^{2D}/(\rho^{2D}(1-\nu^2))}$ and $\sqrt{Y^{2D}/(2\rho^{2D}(1+\nu))}$, and $t$ does
not enter them. The rest is the bulk's Slack model ([κ_L](fig-kappa-l.md#model)), with:

- $v_a = [(1/v_L^3 + 2/v_T^3)/3]^{-1/3}$, the out-of-plane mode (ZA) taken with $v_T$ as the second transverse one;
- $\gamma$ from $\nu^{2D}$ by the same Belomestnykh relation, which holds only for $-1 < \nu^{2D} < 2/3$;
- $\bar M$ and $n$ of the layer, and the volume per atom $V/\text{atom} = A\,t/\text{atoms}$.

With the velocities fixed, $\kappa_L \propto t^{-2/3}$.

### The thickness t

An empty **Layer thickness t (Å)** is the surface correction's, $t = N\,(V/\text{atom of the bulk})/A$, with $N$ the layer's
atoms of elements of the bulk; the field shows the value used, and a typed value is used as it is.

!!! warning "Limits of this estimate"
    - Slack's γ, derived for 3D, has **not been verified** for a layer: the relation with ν is the crystal's.
    - Without the layer's folder, without vacuum, with the plane off the Cartesian axes, without t, with $G^{2D} \le 0$ or
      $K^{2D} + G^{2D} \le 0$, or with $\nu^{2D}$ outside $(-1, 2/3)$, κ_L and the total ZT use the bulk (3D), with a
      warning that says why.
    - With the 2D correction on, **Velocity average** is off (the layer uses the Hill average of its velocities), and the
      title says "Slack's κ_L of the 2D layer".

The warnings show $K^{2D}$, $Y^{2D}$, $G^{2D}$, $\nu^{2D}$, $t$, $\theta_a$ and κ_L(300 K) of the layer and the equivalent
3D moduli, and **Save quantities** gains the "Layer (2D)" section, with the layer's κ_L beside the bulk's and the
indication of which one the figure uses.

Code: `core/analysis/surface.py` (`surface_factor`), `core/analysis/layer2d.py` (`LayerModuli`, `LayerFacts`),
`core/calculations/wannier90/kappa_layer.py` and `quantities_layer.py`.
