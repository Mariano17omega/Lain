# Wannier90 (BoltzWann)

A Wannier90 + BoltzWann folder (detected by its `.win` and the `_seebeck.dat`, `_elcond.dat`, `_sigmas.dat` and
`_kappa.dat` tables) has no single plot: **Gerar gráfico** opens **eleven figures**, one tab each, each with its own
`<kind>.plot`, its export (with the CSV) and its panel. The data is read once for all of them.

This page is the reference for the panel and its buttons. How each figure is computed (the steps, the equations and the
papers each choice rests on) is in the [Wannier90](../wannier90/index.md) section: the first column of the table below
leads to each figure's page, and [From the disk to the figure](../wannier90/plot-algorithm.md) follows the path from
**Generate plot** to them.

| Figure | What it draws |
|---|---|
| [DFT × Wannier90 bands](../wannier90/fig-bands.md) | the Wannier90 bands as lines and the DFT ones (`bands.x`) as circles, the frozen window shaded, the DFT gaps, and the differences between the two sets marked (see [Bands and windows](#bands-and-windows)) |
| [BoltzWann DOS](../wannier90/fig-dos.md) | the BoltzWann DOS and, with the PDOS folder, the total DOS of `projwfc.x` and the BoltzWann one broadened to the same width |
| [Seebeck (S)](../wannier90/fig-transport.md#seebeck) | S (μV/K) × `μ − E_F` |
| [Electrical conductivity (σ)](../wannier90/fig-transport.md#sigma) | σ (S/m), the diagonal in log scale |
| [σS](../wannier90/fig-transport.md#sigma-s) | σS (A/(m·K)), with the sign consistent with S |
| [K coefficient](../wannier90/fig-transport.md#k-coefficient) | BoltzWann's K (W/(m·K)), which is not κ_e |
| [Electronic thermal conductivity (κ_e)](../wannier90/fig-derived.md#kappa-e) | `K − T·Sᵀσ S` (W/(m·K)) |
| [Power factor (PF)](../wannier90/fig-derived.md#pf) | `Sᵀσ S` (W/(m·K²)), diagonal |
| [Electronic ZT (ZT_e)](../wannier90/fig-derived.md#zt-e) | `T·Sᵀσ S/κ_e`, diagonal, log scale from 1e-4 |
| [κ_L (Slack)](../wannier90/fig-kappa-l.md) | the bulk's (or the 2D layer's) lattice thermal conductivity by the Slack model × T, with the range T < θ_a marked (see [Lattice thermal conductivity](#lattice-thermal-conductivity-slack)) |
| [Total ZT](../wannier90/fig-kappa-l.md#zt-total) | `T·Sᵀσ S/(κ_e + κ_L)`, diagonal |

At one temperature, the figures against `μ − E_F` show a panel of the diagonal components and one of the
off-diagonal ones (dashed); **Temperatures** takes several (`100, 300, 500`), and then each diagonal component has its
own panel, with one curve per temperature. A temperature off the BoltzWann grid uses the nearest, with a warning. The
DFT gaps are shaded and the dashed line marks μ = E_F. Without a typed title, the title gives the quantity, the
temperature and BoltzWann's τ for the quantities proportional to it. The panel's warnings are the checks of the
calculation that concern the figure (volume, sign convention, masked points, ∫DOS, spurious states, maximum ZT_e).

The power factor is the diagonal of `Sᵀσ S`, the same contraction as κ_e, not `S_ii²·σ_ii`: with the off-diagonal
terms of σ and S, `T·PF + κ_e = K` in each component. With S and σ diagonal the two agree.

**Other direction** (Transport section, off by default) draws each quantity along a vector n, given by **n_x**,
**n_y** and **n_z** in the Cartesian axes of the `.win` (those of the BoltzWann tensors): the component `nᵀT n`, with n
normalized, of S, σ, σS, K and κ_e, and `PF_n = nᵀ(Sᵀσ S)n`, which is not `S_n²σ_n`. The figure then has a single
panel, one curve per temperature, the Y axis with the subscript n and the title with `n = (1, 0, 1)`; **Panels** and
**Components** are off, and the CSV column carries the direction (`PF_n(1 0 1) 300 K`). On a surface
(`boltz_2d_dir`) only the plane's two axes show. With n = (0, 0, 0) the figure goes back to the diagonals, with a
warning. Each figure keeps its own direction in its `.plot`.

The panel shows the automatic values in the fields themselves: **Título** holds the figure's title as text to edit
(changing one word is enough), **μ − E_F mín** and **máx** on *auto* show the ends of the grid, the text sizes on *auto*
show what the figure uses, and an empty **Cor do DFT** shows the text color. Until the field is edited the value stays
automatic: the title follows the temperatures and is not stored in the `.plot`; clearing the title brings the
automatic one back.

A **DFT gap** is a range of at least 0.1 eV with no DFT state (the `bands.x` bands and the `.eig` eigenvalues), in
`E − E_F`. It is shown whole, even past ±3 eV (the almost 4 eV gap of a surface is not cut at +3), as long as it
reaches the outer window, the μ grid or ±2 eV.

## Convergence of the Wannierisation

What each warning means and what to do: [How to trust a result](../wannier90/quality.md#convergence).

Before trusting the interpolated bands and transport, check in the panel's warnings whether `wannier90.x` converged.
The eleven figures read the `.wout` with the same name as the `.win` and show (the messages in the app's language):

- **Disentanglement did not converge**: `wannier90.x` reached `dis_num_iter` without converging. Outside the frozen
  window the subspace is not the optimal one and the interpolation loses accuracy: increase `dis_num_iter`. Without
  disentanglement (`num_wann = num_bands`), nothing is said.
- **Wannierisation did not converge**: the file has no convergence message of `wannier90.x` and the total spread
  changed by more than 0.01 % between the last two printed iterations: increase `num_iter` and use `conv_window`.
  `wannier90.x` writes its message only with `conv_window` greater than 1; without it, a stable spread is not warned.
- **Spreads**: Ω_I, Ω_D, Ω_OD and the total of the final state, and the largest spread of one function, in Å². The
  smaller they are, the more localized the Wannier functions. With selective localization (`slwf_num`) this line does
  not appear.
- **No final state**: the job was interrupted, or the `.wout` is only that of `wannier90.x -pp`.
- **No wannier90.x output**: there is no `.wout` in the folder, and the convergence was not checked.

No warning stops a figure from opening.

## Bands and windows

The comparison algorithm and the equations: [DFT × Wannier90 bands](../wannier90/fig-bands.md).

- **Janela congelada** and **Janela externa** shade `[dis_froz_min, dis_froz_max]` and `[dis_win_min, dis_win_max]` of
  the `.win` minus E_F, with their edges drawn (dashed and dotted) and the values in the legend
  (`frozen window [-10.00, +7.02] eV`). As in Wannier90, without `dis_froz_min` the frozen window starts at the bottom
  of the outer one, and without `dis_win_*` the outer one spans the lowest to the highest `.eig` eigenvalue.
- **Marcar estados espúrios** puts a × on a Wannier90 state with no DFT state within 50 meV, looked for in the frozen
  window and in ±2 eV, and **Marcar DFT sem par Wannier90** puts a square on a frozen-window DFT state that Wannier90
  does not reproduce. The comparison is made at every k-point of the DFT path (not only at the high-symmetry points)
  when both paths have the same high-symmetry points; otherwise, as in the script, only at those points. Nothing is
  judged above the last band `bands.x` computed. The diagnostics say how many states were marked.
- In **Estilo**: **Mostrar bandas DFT** and **Mostrar bandas Wannier90** (the CSV carries only what is shown), **Traço
  do Wannier90** (line only, markers only or both), **Marcador do Wannier90** and **Tamanho do marcador**, and the
  color of each element.
- The legend sits beside the axes (with ~200 bands there is no room inside), and the figure starts wider for it.

## The other folders

Besides the Wannier90 folder, the figures read the **bands folder** (the DFT comparison), the **PDOS folder** (the
`projwfc.x` DOS), the bulk's **thermo_pw folder** (κ_L and the total ZT) and, on a surface, the **2D layer's
thermo_pw folder** (see [κ_L of a layer (2D)](#_l-of-a-layer-2d)) and the **bulk SCF** (when there is no thermo_pw
folder, whose `pw.x` input is the bulk). Where they come from, in order:

1. what you chose in the **Pastas do Wannier90** dialog, which Lain keeps in the root's `.lain/`;
2. the folder's `fingerprint.md`, written by [Create calculation](../create-calc/wannier90.md) (Lain never changes it);
3. the dialog, once, with what is missing.

In the dialog, each row shows the path and where it came from, with **Escolher…** and **Limpar**; a chosen folder is
checked by its content, and a wrong one says why. A row left empty is not asked again; the 2D layer's is only asked for
by itself when the `.win` has `boltz_2d_dir` = `x`, `y` or `z`. Without the thermo_pw folder,
**κ_L (Slack)** and **Total ZT** do not open (the status bar says so); without the bands or the PDOS folder, the
figures come out without the comparison. The **Pastas do Wannier90…** button of the panel's **Arquivos** section opens
the dialog again and redoes the open figures with the new folders.

## Surface correction

The derivation of the factor: [Surfaces: volume correction and 2D layer](../wannier90/layer-2d.md#surface-correction).

BoltzWann divides σ, σS, K and κ_e by the cell's volume; on a surface, the supercell with its vacuum. The **Correção de
superfície** section of the σ, σS, K, κ_e, PF and total ZT figures has **Corrigir pelo volume do bulk**, which
multiplies those quantities by `V_supercell / V_material` (`V_material` = atoms of the bulk's species × the bulk's
volume per atom). It starts checked on a surface with a bulk and unchecked on a bulk; the panel's warning gives the
factor used. S and ZT_e do not change and have no such section.

## Lattice thermal conductivity (Slack)

The model, the equations and the sources: [κ_L (Slack) and total ZT](../wannier90/fig-kappa-l.md).

The **κ_L (Slack)** and total ZT figures have the **κ_L (Slack)** section. **Média das velocidades** chooses the mean
sound velocity `v_a` of the Debye model, which gives θ_D, θ_a and κ_L:

- **Direcional (thermo_pw)**, the default: the "Average Debye sound velocity" thermo_pw prints, the average of the
  three acoustic modes over the directions, computed from the whole elastic tensor. With it, θ_D is thermo_pw's own
  "Debye temperature". If the output lacks that line, the Hill one is used, with a warning;
- **Hill (isotrópica)**: `v_a = [(1/V_P³ + 2/V_G³)/3]^(−1/3)` with the Voigt-Reuss-Hill velocities, the isotropic
  aggregate approximation (Anderson, 1963). In a layered material it can give a much larger κ_L.

The title says the average used, and the total ZT and the CSV files follow the one chosen. Slack's 1/T law holds for
T ≳ θ_a (the Umklapp regime): **Marcar T < θ_a**, on by default, shades the range below θ_a in the κ_L figure, with a
line at θ_a. There κ_L is extrapolated (overestimated), and the total ZT warns about each temperature drawn below θ_a.
The warnings of both figures show the two averages side by side (v_a, θ_D, θ_a and κ_L at 300 K) and, when the bulk's
density differs from thermo_pw's "Density of this solid" by more than 0.5 %, both densities: the elastic constants are
of another structure.

**Salvar grandezas** writes `<seed>_grandezas.md` in `plots/`, never over a file (`_2`, `_3`…), in the interface
language: the folder, the date and the files read; the inputs (M̄, volume per atom, δ, n, the densities, B, Y, G, ν,
the Hill V_P and V_G, the directional velocity); the two averages side by side, with κ_L at each temperature of the
grid and the one used marked; and the formulas, with their sources. Without κ_L (thermo_pw or the bulk missing), the
button is off and its tooltip says why.

### κ_L of a layer (2D)

The calculation flow and the origin of each modulus: [2D layer](../wannier90/layer-2d.md#layer).

On a surface or a 2D material, κ_L can come from the layer's own elastic constants, from a thermo_pw run on the
layer's supercell, with vacuum, in a folder beside the bulk's. Choose it in the **Pasta do thermo_pw (camada 2D)** row
of the **Pastas do Wannier90** dialog; a structure without vacuum is refused. With the vacuum along a Cartesian axis,
the plane is that of the other two, and the C_ij of that plane (C11, C22, C12 and C66 in xy) become 2D moduli, with h
the height of the cell along the normal:

- `C2D = h·C` (N/m), `K2D = (C11 + C22 + 2·C12)/4`, `Y2D = (C11·C22 − C12²)/C11`, `G2D = C66` and
  `ν2D = (K2D − G2D)/(K2D + G2D)`;
- the in-plane velocities `v_L = √((K2D + G2D)/ρ2D)` and `v_T = √(G2D/ρ2D)`, with ρ2D the cell's mass over its area A;
- the rest is the bulk's Slack model, with γ from ν2D, the layer's mean mass and n, and the volume per atom
  `A·t / atoms`. With the velocities fixed, κ_L ∝ t^(−2/3).

In the **κ_L (Slack)** section of a surface, **Correção 2D (camada)** turns this on; it starts checked when the `.win`
has `boltz_2d_dir`. Checked, **Média das velocidades** is off and the title says "κ_L de Slack da camada 2D". An empty
**Espessura da camada t (Å)** is the surface correction's, `t = N·(the bulk's volume per atom)/A`, with N the layer's
atoms of elements of the bulk, and the field shows the value used. Without the layer's folder, without vacuum, with the
plane off the axes, without t or with ν2D outside (−1, 2/3), κ_L and the total ZT use the bulk, with a warning that
says why. The warnings show the layer's K2D, Y2D, G2D, ν2D, t, θ_a and κ_L(300 K) and the K3D, Y3D and G3D moduli
(= X2D/t, in GPa), and **Salvar grandezas** gains the "Camada (2D)" section with all of them, the layer's κ_L beside the
bulk's, and whether the figure uses the layer or the bulk. Slack's γ, derived for 3D, has not been verified for a
layer.

## All at once or just one

With a Wannier90 folder selected in the tree, the **Ajuste do gráfico** panel shows, right under **Gerar Plot**, the
**Tipo de gráfico** section: **Todos os gráficos** (the default) or one of the eleven figures. **Gerar Plot** (and
Ctrl+G) opens only the chosen one, or redoes its tab with its settings. The choice is kept per folder in the root's
`.lain/`. A figure whose folder was left empty in the dialog (κ_L and total ZT without thermo_pw) is disabled, with
the reason in its tooltip.

With **Todos os gráficos** the eleven open together; with `plot.ask_figures: true` in `config.yaml`, **Gerar gráfico**
asks which to open (**Quais gráficos?**, those that cannot open disabled) and remembers the last choice.

Code: `core/calculations/wannier90/` (`module.py`, `figure_base.py`, `transport_figures.py`, `window_figures.py`,
`params.py`, `render_mu.py`, `render_kappa.py`, `render_bands.py`, `kappa_slack.py`, `quantities.py`, `table.py`,
`figure_sources.py`, `convergence.py`), `core/qe/wannier90/wout.py`, `core/analysis/slack.py`,
`core/analysis/band_match.py`, `ui/plot/figure_set.py`, `ui/plot/figure_choice.py`, `ui/plot/panel_actions.py`,
`ui/dialogs/wannier_sources.py` and `ui/dialogs/choose_figures.py`.
