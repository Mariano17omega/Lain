# From the disk to the figure: the plotting algorithm

A Wannier90 folder does not have a single plot, but nineteen, which start from the same data. This page follows the path
from **Generate plot** to the figure. The following pages detail what each figure computes; the panel's buttons are in
[Plots ▸ Wannier90](../plots/wannier90.md).

## From the click to the tab

```mermaid
sequenceDiagram
    autonumber
    actor U as You
    participant G as Interface
    participant T as Background
    participant C as Dataset cache
    U->>G: Generate plot
    G->>T: plan the support folders
    T-->>G: which are already known and which are missing
    opt there is an unknown folder
        G->>U: "Wannier90 folders" dialog
        U-->>G: the choices, or nothing
    end
    G->>T: load the dataset
    T->>C: reads the files and computes the derived data
    C-->>G: one dataset, for the nineteen figures
    G->>T: load each figure that can open (its .plot)
    T-->>G: parameters and data ready
    G-->>U: one tab with every figure, with warnings and the CSV table
```

The interface never reads or interprets files: reading and computing run in the background, and the dataset is read
**once** for the nineteen figures (an unreadable file becomes one message, not nineteen). It is cached, tied to the
modification time and the size of each file read, including those of the support folders: a refresh or a pull of any of
them discards it.

## Where the support folders come from {#sources}

```mermaid
flowchart TD
    A["support folder:<br/>bands, PDOS,<br/>thermo_pw, bulk SCF"] --> B{"chosen in the dialog<br/>and stored in .lain/?"}
    B -- yes --> U["uses the chosen one"]
    B -- no --> C{"is it in the fingerprint.md<br/>of the Wannier90 folder?"}
    C -- yes --> V["uses the one in fingerprint.md"]
    C -- no --> D{"left empty before?"}
    D -- yes --> W["goes on without it"]
    D -- no --> X["asks in the dialog, once"]
```

An explicit choice is newer than the file, so it wins over `fingerprint.md` (which Lain never changes). Each chosen
folder is checked by its **content**, and a wrong one says why. The bulk SCF is only asked for on a surface without a
thermo_pw of the bulk (the `pw.x` input in it is already the bulk). On a surface the dialog also opens once for the
[**Use the 2D approximation**](layer-2d.md#layer) box.

## What is read and what is derived {#dataset}

```mermaid
flowchart TD
    subgraph ARQ["files of the Wannier90 folder"]
        WIN[".win"]
        GR["_seebeck, _elcond,<br/>_sigmas and _kappa"]
        BD["_boltzdos"]
        BA["_band.dat, labelinfo and .eig"]
        WO[".wout and .wpout"]
    end
    subgraph AP["support folders (optional)"]
        DB["bands.x bands"]
        PD["projwfc.x PDOS"]
        BK["bulk SCF"]
        TP["thermo_pw output"]
    end
    GR --> TS["tensors in the plane block<br/>with sign and masks"]
    WIN --> JA["windows, cell,<br/>boltz_2d_dir"]
    WO --> CV["convergence and τ"]
    BK --> SF["surface factor"]
    JA --> SF
    BK --> SL["Slack κ_L<br/>(two averages)"]
    TP --> SL
    TP --> L2["2D moduli and layer κ_L"]
    BA --> CP["comparison with the DFT:<br/>× and ■"]
    DB --> CP
    DB --> GP["DFT gaps"]
    BA --> GP
    PD --> DS["compared DOS"]
    BD --> DS
    TS --> F["the nineteen figures"]
    SF --> F
    SL --> F
    L2 --> F
    CP --> F
    GP --> F
    DS --> F
    CV --> F
    JA --> F
```

Each middle block corresponds to a page:

| Derived data | Where it is explained |
|---|---|
| Tensors with sign and masks | [Seebeck, σ, σS and K](fig-transport.md) |
| Surface factor | [Surface correction](layer-2d.md#surface-correction) |
| Slack κ_L | [κ_L and total ZT](fig-kappa-l.md) |
| 2D moduli and layer κ_L | [2D layer](layer-2d.md#layer) |
| Gaps, × and ■ | [DFT × Wannier90 bands](fig-bands.md) |
| Compared DOS | [BoltzWann DOS](fig-dos.md) |
| Convergence, τ and the other warnings | [How to trust a result](quality.md) |

Each part **fails on its own**: if the PDOS folder could not be read, the figure comes out without the `projwfc.x` DOS and
a note says why; only the `.win` and the four BoltzWann tables are required.

## One figure {#figure}

The dataset keeps the tensors **as BoltzWann wrote them**; the surface correction, the direction n, the temperatures and
the Slack velocity average are choices of each figure, made when drawing. For a transport figure:

```mermaid
flowchart LR
    A["tensors of the dataset"] --> B{"surface correction on<br/>and a per-volume quantity?"}
    B -- yes --> C["multiplies by V_supercell / V_material"]
    B -- no --> D
    C --> D{"Other direction on?"}
    D -- yes --> E["projects: nᵀ T n"]
    D -- no --> F["xx, yy, zz components<br/>and off-diagonal ones"]
    E --> G["μ − E_F axis<br/>one curve per temperature"]
    F --> G
    G --> H["DFT gaps shaded<br/>and a line at μ = E_F"]
    H --> I["panel warnings<br/>and the CSV table"]
```

A temperature off the BoltzWann grid uses the nearest one, with a warning. The exported CSV carries only what is drawn.

The **× T** sisters follow the same path with the axes swapped: the energy μ − E_F is fixed (the nearest on the μ grid,
with a warning when it is not on it) and the X axis is BoltzWann's temperature grid. With no μ axis there are no shaded
gaps: an energy inside a DFT gap becomes a warning. **ZT total × T** uses the Slack κ_L of each temperature of the grid
and shades T < θ_a.
Each figure has its own `<type>.plot` in `plots/`, its own export and its own panel.

## Which figures open {#availability}

```mermaid
flowchart TD
    A["dataset loaded"] --> B["Bands, DOS, S, σ, σS, K, κ_e, PF and ZT_e<br/>and their × T sisters always open"]
    A --> C{"thermo_pw folder<br/>known?"}
    C -- yes --> D["κ_L (Slack), total ZT<br/>and ZT total × T open"]
    C -- no --> E["greyed in the list, with the reason"]
    B --> F["without the bands or PDOS folder:<br/>comes out without the corresponding comparison"]
```

The nineteen are generated together in one tab; with `plot.ask_figures: true` in `config.yaml`, Lain asks which to
generate, and the others are generated when you go to them. The figure seen last is stored per folder.

## Common conventions

- **Energy axis.** μ and E are shown relative to E_F (`μ − E_F`, `E − E_F`). Wannier90's E_F is the one in the output of
  the folder's NSCF, otherwise the one in the SCF's output; with neither, the energies stay absolute and the axis says so.
- **Units.** S in μV/K, σ in S/m, σS in A/(m·K), K and κ_e in W/(m·K), PF in W/(m·K²). ZT and ZT_e have no unit.
- **Numbers.** Decimal point everywhere, in both languages; only the CSV uses a decimal comma and `;` (for Excel in pt-BR).

Code: `core/calculations/wannier90/` (`data.py` builds the dataset; `own_files.py` and `other_folders.py` read the folders;
`figure_sources.py` resolves the support folders; `figure_base.py`, `transport_figures.py`, `window_figures.py`,
`render_mu.py`, `render_bands.py` and `render_kappa.py` draw), `ui/plot/figure_set.py` (the sequence above) and `ui/plot/figure_tabs.py` (the tab).
