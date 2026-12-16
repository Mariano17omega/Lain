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

Slack's law was derived for a 3D crystal. On a surface, **Use the 2D approximation** (*Usar aproximação 2D*) swaps the bulk's
velocities and volume for those of a layer. The box is in the folders dialog, under the **thermo_pw folder**, and in the **κ_L
(Slack)** section of the panel; both are the same choice, stored per folder. It starts unchecked: without it κ_L is the
bulk's, with a note recommending the approximation when it can be computed (the folders dialog always recommends it).

Lain looks at the cell of the `pw.x` input in the thermo_pw folder to tell whose elastic constants they are. **Vacuum** is an
empty gap of at least 5 Å along a cell axis.

| The thermo_pw folder | Box | 2D moduli | κ_L without the approximation |
|---|---|---|---|
| of the **bulk** (no vacuum), the usual case | your choice | $C^{2D} = t\,C$, with $t$ the layer's thickness | the bulk's (3D) |
| of the **layer itself** (with vacuum) | checked and disabled | $C^{2D} = h\,C$, with $h$ the cell height | none: the $C_{ij}$ are diluted by the vacuum |

```mermaid
flowchart TD
    A["thermo_pw: C_ij (kbar)"] --> B{"does the pw.x input<br/>have vacuum?"}
    B -- "no: bulk" --> C["C2D = t · C of the bulk<br/>in the plane of the surface"]
    B -- "yes: layer" --> D["C2D = h · C<br/>h = cell height along the normal"]
    C --> E["K2D, Y2D, G2D and ν2D"]
    D --> E
    E --> F["v_L = √((K2D + G2D) / ρ2D)<br/>v_T = √(G2D / ρ2D)"]
    F --> G["Hill v_a with v_L and v_T"]
    E --> H["γ from ν2D"]
    I["thickness t<br/>(typed or automatic)"] --> J["V/atom = A · t / atoms"]
    G --> K["layer κ_L: the Slack model<br/>with M̄, n and V/atom of the layer"]
    H --> K
    J --> K
```

With the bulk's thermo_pw, the cell, the atoms, $n$ and the area $A$ are the slab's (the `.win`), with the bulk's masses and,
for an element the bulk does not have, the standard atomic mass. The plane of the $C_{ij}$ is the slab's, which requires the
slab to be **in the bulk's axes**: each in-plane vector of the slab must be an integer combination of the bulk's vectors (3 %
tolerance). A rotated slab, or one cut from another cell, goes without the approximation, and the note says why.

### The 2D moduli

thermo_pw gives $C_{ij}$ in kbar. Multiplied by a length, they become 2D moduli, in N/m, with
$1\ \text{kbar}\cdot\text{Å} = 0.01$ N/m (for example, $C = 1500$ kbar and 20 Å give $C^{2D} = 300$ N/m). The length is the
layer's thickness $t$ when the $C_{ij}$ are the bulk's, and the height $h$ of the cell along the normal (vacuum and layer
together, $V/A$) when they are those of the layer itself:

$$
C^{2D} = t\,C \ \ (\text{bulk}) \quad\text{or}\quad C^{2D} = h\,C \ \ (\text{layer}), \qquad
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

In an isotropic sheet they equal $\sqrt{Y^{2D}/(\rho^{2D}(1-\nu^2))}$ and $\sqrt{Y^{2D}/(2\rho^{2D}(1+\nu))}$, and, for given
$C^{2D}$, $t$ does not enter them. The rest is the bulk's Slack model ([κ_L](fig-kappa-l.md#model)), with:

- $v_a = [(1/v_L^3 + 2/v_T^3)/3]^{-1/3}$, the out-of-plane mode (ZA) taken with $v_T$ as the second transverse one;
- $\gamma$ from $\nu^{2D}$ by the same Belomestnykh relation, which holds only for $-1 < \nu^{2D} < 2/3$;
- $\bar M$ and $n$ of the layer, and the volume per atom $V/\text{atom} = A\,t/\text{atoms}$.

With the layer's thermo_pw the velocities do not depend on $t$, and $\kappa_L \propto t^{-2/3}$. With the bulk's, $C^{2D}$ grows
with $t$ and the mass per area does not, so the velocities go as $\sqrt{t}$ and $\kappa_L \propto t^{5/6}$; at the automatic
thickness of a slab with no adsorbate, they are the bulk's in-plane ones.

### The thickness t

An empty **Layer thickness t (Å)** is the surface correction's, $t = N\,(V/\text{atom of the bulk})/A$, with $N$ the layer's
atoms of elements of the bulk; the field shows the value used, and a typed value is used as it is.

!!! warning "Limits of this estimate"
    - Slack's γ, derived for 3D, has **not been verified** for a layer: the relation with ν is the crystal's.
    - Without thermo_pw, with the slab off the bulk's axes, with the plane off the Cartesian axes, without t, with
      $G^{2D} \le 0$ or $K^{2D} + G^{2D} \le 0$, or with $\nu^{2D}$ outside $(-1, 2/3)$, there is no 2D κ_L: κ_L and the total
      ZT use the bulk (3D), with a warning that says why. With the layer's thermo_pw there is no bulk to fall back to, and κ_L
      stays empty.
    - A plane that holds the stacking direction of a layered material, such as (010), can give $\nu^{2D}$ above 2/3.
    - A thermo_pw with vacuum in a folder that is not a surface gives no κ_L.
    - With the 2D approximation on, **Velocity average** is off (the layer uses the Hill average of its velocities), and the
      title says "Slack's κ_L of the 2D layer".

The warnings show $K^{2D}$, $Y^{2D}$, $G^{2D}$, $\nu^{2D}$, $t$, $\theta_a$ and κ_L(300 K) of the layer and the equivalent
3D moduli, and **Save quantities** gains the "Layer (2D)" section, with where the constants come from (bulk or layer) and, when there is a
bulk κ_L, the two side by side and which one the figure uses.

Code: `core/analysis/surface.py` (`surface_factor`), `core/analysis/layer2d.py` (`LayerModuli`, `LayerFacts`),
`core/calculations/wannier90/kappa_layer.py` and `quantities_layer.py`.
