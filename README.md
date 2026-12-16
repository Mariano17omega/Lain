<div align="center">

# Lain: QE Studio

**Browse, sync and plot [Quantum ESPRESSO](https://www.quantum-espresso.org/) runs, and generate new calculations, from one desktop app.**

[![CI](https://github.com/Mariano17omega/Lain/actions/workflows/ci.yml/badge.svg)](https://github.com/Mariano17omega/Lain/actions/workflows/ci.yml)
[![Docs](https://github.com/Mariano17omega/Lain/actions/workflows/docs.yml/badge.svg)](https://mariano17omega.github.io/Lain/)
![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![Quantum ESPRESSO](https://img.shields.io/badge/Quantum%20ESPRESSO-7.1%2B-8A2BE2)
![PyQt6](https://img.shields.io/badge/GUI-PyQt6-41CD52?logo=qt&logoColor=white)
[![uv](https://img.shields.io/badge/managed%20with-uv-DE5FE9)](https://docs.astral.sh/uv/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
![Languages](https://img.shields.io/badge/UI-pt--BR%20%7C%20en-informational)

[Documentation (pt-BR)](https://mariano17omega.github.io/Lain/) · [Documentation (English)](https://mariano17omega.github.io/Lain/en/)

<img src="screenshots/main_dark_en.png" alt="Lain: QE Studio, dark theme" width="860">

</div>

## What is Lain?

Lain is for people who run Quantum ESPRESSO on a cluster and are tired of juggling `scp`, ad-hoc plotting scripts and
hand-edited inputs. It keeps one local tree of your simulations, mirrors it with the cluster, recognises what each
folder holds, draws publication-ready figures and writes the next input and `.qsub` for you.

```mermaid
flowchart LR
    A[Create calculation<br/>inputs + .qsub] --> B[Send to cluster<br/>preview, new files only]
    B --> C[Submit & follow the queue<br/>cluster mode]
    C --> D[Sync results<br/>preview, then download]
    D --> E[Plot, summarise, view in 3D]
    E --> A
```

## Features

- **Detection by content**: bands, PDOS, relax / vc-relax and SCF runs, and thermo_pw and Wannier90 folders, are
  recognised from what the files contain, never from their names. A missing SCF is looked up in sibling `*scf*`
  folders; anything else can be mapped by hand.
- **Publication plots**: band structure, PDOS, bands + DOS, relax progress, SCF convergence and convergence tests
  (total energy × `ecutwfc` or k-point mesh); spin-polarized runs, gap readout in the legend, reusable plot
  styles, a tuning panel, PNG / SVG / PDF export and a CSV of the data.
  A Wannier90 + BoltzWann folder opens one tab with nineteen figures (DFT × Wannier90 bands, DOS, Seebeck, σ, σS, K, κ_e,
  power factor, ZT_e, Slack κ_L and total ZT, and each transport quantity also against T at a fixed μ − E_F), reading the bands, PDOS and thermo_pw folders from its
  `fingerprint.md` or asking for them once, with a surface correction by the bulk's volume for slabs; ‹ › walk the
  figures by group, "Exportar todas" saves them together, and `plot.ask_figures: true` asks which to generate.
- **Every plot at a glance**: a "Gráficos" tab with the plots you exported as thumbnails, folder by folder, marking the
  stale ones (their files changed); click to open, select several to put in a grid or export again, and a thumbnail
  strip with every figure under a Wannier90 one (`Ctrl+Shift+G`).
- **Create calculation**: SCF, Convergence test (`ecutwfc` or k-point mesh, the whole series in one job), Relaxation
  (relax or vc-relax), Elastic constants (thermo_pw, with an `ibrav = 0` SCF converted to the `ibrav` of its lattice), Bands, PDOS, Wannier90 (BoltzWann: SCF, NSCF on the full mesh,
  `pw2wannier90.x`, the `.win` with its energy windows from the gap edges, `num_wann` from a PDOS folder and the
  band path of a bands folder, random or SCDM initial projections with SCDM's μ and σ from the PDOS run when
  Vitale's rule holds, `wannier90.x` until it converges and `postw90.x`; the folders go into `fingerprint.md` for
  the plots),
  Charge, Charge difference, Slab, Supercell, Molecule on surface and Adsorption energy, each with the matching
  `.qsub`. Standard and Advanced modes, live 3D preview.
- **Convert an input**: the units of the cell and of the positions, or `ibrav = 0` to the `ibrav` of its lattice, with
  a preview and a check that the structure is the same; the result is a new file beside the original. A CIF becomes a
  `pw.x` input with its structure, warnings about what a disordered one loses and `???` in what is left to fill.
- **Export a project**: its plots in a LaTeX document and a PDF, with chapters and sections that follow the folders, your
  own `notes.md` files, and optional ready-made texts for each figure: how to read it, and how it was made with its
  equations and references. The PDF needs `pdflatex` (TinyTeX is enough).
- **Cluster over ssh**: previewed pull and push with `rsync`; a cluster mode that lists, plots, submits, cancels,
  moves to a trash and opens a terminal or an editor straight on the cluster; your queue on the top bar (a job
  Lain submitted opens its folder from there, and a running one stops with one button), and a history of the jobs
  Lain submitted (waiting, running, done or failed, with their dates) in `Metadados/`, listed in
  the sidebar's "History" panel: a click opens the run's folder. Key or password login over one shared connection.
- **Viewers**: QE inputs with writing checks, side-by-side comparison and a chip strip of key parameters; one-click
  output summary (state, times, energies, gap, forces; for thermo_pw, elastic constants, moduli, sound velocities
  and Debye temperature, saved to Markdown from the context menu); a 3D structure viewer with distance and angle
  measures.
- **Comfortable to live in**: dark / light / system themes, font scale, command palette (`Ctrl+K`), favorites,
  history, Portuguese and English interface.

## Quick install

One script runs the steps below in order: it installs uv if needed, clones the repository, writes `config.yaml`
from your answers, offers the ssh key setup and installs the `lain` command. On Linux, run it in a terminal. On
Windows, run it in Git Bash, which comes with [Git for Windows](https://git-scm.com/download/win):

```bash
curl -fsSL https://raw.githubusercontent.com/Mariano17omega/Lain/main/install.sh | bash
```

It asks for `paths.local_root` (default `LUCCI` in your Documents folder, such as `~/Documentos/LUCCI`),
`paths.remote_root` (default `~/LUCCI`),
`paths.xcrysden_path` (filled in when `$XCRYSDEN_TOPDIR` or `xcrysden` on `PATH` finds it), `paths.data`, the cluster
login (`host`, `port` 22, `user`, `auth` key, `key_path`) and `jobs.myemail`; local paths are full paths (starting
with `/` or `~`). Steps that touch the cluster ask first.
Run `bash install.sh --config-only` in the repository to answer the questions again (the old `config.yaml` is kept
as `config.yaml.bak`).

To update, run the same command again. When the repository has a newer version, it asks first, renames the installed
folder to `lain-backup-<version>`, puts the new version in the same place and keeps your configuration, with a copy in
`lain-backup-<version>/config-backup/`.

To uninstall, run `uninstall.sh` the same way (`curl -fsSL https://raw.githubusercontent.com/Mariano17omega/Lain/main/uninstall.sh | bash`,
or `bash uninstall.sh` in the repository). It lists every path it would delete and asks first. Your simulations are
never touched.

## Install, step by step

**Requirements:** Linux (primary target), Python ≥ 3.11, [uv](https://docs.astral.sh/uv/), and `rsync` (≥ 3.1) plus
`ssh` if you will talk to a cluster.

**1. Install uv** (skip if you have it):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.bashrc
```

**2. Get the code:**

```bash
git clone git@github.com:Mariano17omega/Lain.git
cd Lain
```

**3. Create your configuration.** `config.yaml` is git-ignored because it may hold credentials:

```bash
cp config.example.yaml config.yaml
```

Open it and set at least where your simulations live:

```yaml
paths:
  local_root: ~/qe_simulations                      # your local tree
  remote_root: /home/your_user/qe_simulations       # the same tree on the cluster (optional)
cluster:
  host: cluster.example.org
  user: your_user
  auth: key
  key_path: ~/.ssh/id_ed25519
```

**4. (Cluster users) Set up an ssh key**, once:

```bash
ssh-keygen -t ed25519                                   # skip if ~/.ssh/id_ed25519 exists
ssh-copy-id -i ~/.ssh/id_ed25519.pub your_user@cluster.example.org
ssh your_user@cluster.example.org                       # must log in without a password; also trusts the host key
```

Lain refuses unknown host keys, so that last command is required. Passphrase keys must be loaded in `ssh-agent`;
password login is also supported. See the [SSH guide](https://mariano17omega.github.io/Lain/en/ssh/).

**5. Install the `lain` command** (editable, so code changes apply without reinstalling):

```bash
uv tool install --editable .
```

**6. Run it:**

```bash
lain                              # or: lain --config /path/to/config.yaml   (--verbose for a debug log)
```

From any folder `lain` reads the `config.yaml` at the root of this repository, unless the current folder has its own.

**7. (Optional) Add Lain to your application menu** with its icon:

```bash
uv run python scripts/install_desktop.py              # into ~/.local/share  (--prefix DIR for elsewhere)
```

Prefer not to install? `uv sync && uv run lain` runs it straight from the repository. A non-editable
`uv tool install .` also works; then keep the config in `~/.config/qe-studio/config.yaml` or pass `--config`.
More in the [installation guide](https://mariano17omega.github.io/Lain/en/installation/).

## First steps

1. Pick a simulation folder in the tree; the badges (`BANDS`, `PDOS`, `RELAX`, `SCF`, `TPW`, `W90`…) show what was detected.
2. Click **Plotar** (or `Ctrl+G`), tune the figure and **Exportar** (`Ctrl+E`) into the folder's `plots/`.
3. Use **Criar cálculo** to write the next input and `.qsub`, **Enviar ao cluster** to upload them, then the cluster
   mode to submit and **Sincronizar** to bring results back.

A layout Lain likes (every first-level folder is a *project*):

```text
~/qe_simulations/
└── Pt111/
    ├── 0_SCF/   1_Relax/   2_Bands/
    └── 3_PDOS/orbitals/
```

| Shortcut | Action | Shortcut | Action |
|---|---|---|---|
| `Ctrl+K` | Command palette | `Ctrl+G` / `Ctrl+E` | Generate / export plot |
| `F1` | All shortcuts | `Ctrl+T` | Toggle theme |
| `Alt+←` / `Alt+→` | Folder history | `F5` | Refresh |

## Documentation

| | |
|---|---|
| [Quick start](https://mariano17omega.github.io/Lain/en/quickstart/) | first run and shortcuts |
| [Configuration](https://mariano17omega.github.io/Lain/en/config/) | every `config.yaml` key |
| [Folder organization](https://mariano17omega.github.io/Lain/en/folders/) | how to lay out local and cluster folders |
| [Workflow](https://mariano17omega.github.io/Lain/en/workflow/) | recommended order of calculations |
| [Features](https://mariano17omega.github.io/Lain/en/features/) | explorer, viewers, 3D, sync, log |
| [Plots](https://mariano17omega.github.io/Lain/en/plots/) | one page per plot type |
| [Create calculation](https://mariano17omega.github.io/Lain/en/create-calc/) | one page per calculation type |
| [SSH connection](https://mariano17omega.github.io/Lain/en/ssh/) | key and password login |
| [Remote mode](https://mariano17omega.github.io/Lain/en/remote-mode/) | exactly what Lain runs on the cluster |
| [Architecture](https://mariano17omega.github.io/Lain/en/architecture/) | diagrams and UML |
| [Code map](https://mariano17omega.github.io/Lain/en/code-map/) | where to review or change each part |
| [Troubleshooting](https://mariano17omega.github.io/Lain/en/troubleshooting/) | common problems |

The sources are in [`docs/`](docs/). To read them locally: `uv sync --group docs && uv run mkdocs serve`.

## Safety

- Unknown ssh host keys are always refused; passwords reach ssh only through `SSH_ASKPASS`, never a command line or
  the log.
- Pull and push always show a preview first; push only adds files and never overwrites or deletes on the cluster.
  Sending a single file (or a few files of one folder) that differs from the cluster's first moves the cluster's
  version into its `trash/`, after the preview and the same job checks as "Apagar…".
- Lain never deletes on the cluster: "Apagar…" moves items into a `trash/` folder. Cluster commands run only after you
  confirm them, and only for jobs it can identify as yours.
- Your files are never overwritten without asking; data files are written atomically.

## Built with

PyQt6 · matplotlib · NumPy / SciPy · ASE · spglib · Jinja2 · pydantic · PyYAML · markdown-it-py, managed with uv. Fonts (Inter,
JetBrains Mono: OFL) and Material Symbols icons (Apache-2.0) are vendored under `src/qe_studio/ui/resources/`.

## Development

```bash
uv sync
uv run pytest -m "not realdata and not perf"    # what CI runs
uv run ruff check . && uv run ruff format --check . && uv run pyright
uv run python scripts/i18n.py check             # the English catalog is complete
uv run python scripts/screenshot.py --plot      # off-screen PNGs of both themes into screenshots/
```

The tests never reach a real cluster: sync tests drive `rsync` and `ssh` against a local paramiko server. Rules for
contributors (architecture, threading, i18n, logging) are in [`CLAUDE.md`](CLAUDE.md) and the
[development guide](https://mariano17omega.github.io/Lain/en/development/). Translations:
[`src/qe_studio/locale/README.md`](src/qe_studio/locale/README.md).

## Limitations

- Spin: collinear runs (`nspin = 2`) only; non-collinear and spin-orbit runs keep a single channel. k-resolved PDOS
  files are reported as unsupported.
- Linux is the primary target. On Windows, `rsync` and `ssh` must come from cwRsync or MSYS2
  (`sync.rsync_binary`, `sync.ssh_binary`; with MSYS2 also `sync.cygdrive_prefix: ""`).

## License

Lain is free software, released under the GNU General Public License, version 3 or (at your option) any later
version (`GPL-3.0-or-later`): see [`LICENSE`](LICENSE). PyQt6 is distributed under the GPL v3, so Lain is too. The
vendored fonts and icons keep their own licenses (OFL, Apache-2.0), and the Quantum ESPRESSO runs in
`tests/fixtures/qe_examples/` keep QE's (GPL v2 or later, in its `LICENSE`).
