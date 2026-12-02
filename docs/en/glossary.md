# Glossary

| Term | Meaning |
|---|---|
| **QE** | Quantum ESPRESSO (7.1 or newer) |
| **pw.x** | QE's plane-wave program: SCF, NSCF, bands, relax, vc-relax |
| **bands.x** | post-processes `pw.x` bands (`.gnu`/`.dat`) |
| **projwfc.x** | projects states on atomic orbitals → `pdos_atm#*` files |
| **pp.x** | post-processing (charge density, XSF) |
| **SCF / NSCF** | self-consistent cycle / non-self-consistent calculation on a mesh |
| **relax / vc-relax** | optimization of positions / of positions and cell |
| **BFGS** | optimization algorithm used by relax |
| **PDOS** | projected density of states |
| **E_F, VBM, CBM, HOMO/LUMO** | Fermi energy, valence band maximum, conduction band minimum, frontier orbitals |
| **`prefix`, `outdir`, `pseudo_dir`** | `&CONTROL` keys of `pw.x` |
| **`.qsub`** | job script (SGE) |
| **SGE / `qsub` / `qstatus` / `qdel`** | queue manager, submit, query, remove |
| **`#$ -N`** | job name |
| **`<prefix>.EXIT`** | file that makes `pw.x` stop cleanly |
| **NP / NK (pools)** | job cores / `-nk` of `pw.x` |
| **Badge** | label of the detected type: BANDS, PDOS, RELAX, SCF, TPW, W90, CALC |
| **Project** | first-level folder of `local_root` |
| **Simulation unit** | folder with the inputs and outputs of one calculation |
| **`.lain/`, `.plot`, `tmp_remote/`, `trash/`** | see [Folder organization](folders.md) |
| **Cluster mode** | browsing the remote files — [Remote mode](remote-mode.md) |
| **Slab / supercell** | cell with vacuum / repeated cell |
| **Monodentate / bidentate** | adsorbate bound to one / two atoms |
| **MLWF** | maximally localized Wannier function — [overview](wannier90/index.md) |
| **Disentanglement** | choice, within the outer window, of the subspace of `num_wann` bands that preserves the frozen window — [windows](wannier90/windows.md) |
| **Outer / frozen window** | `dis_win_*`: states the disentanglement may mix / `dis_froz_*`: states kept unchanged |
| **SCDM** | initial projections taken from the density matrix (`auto_projections`) — [projections](wannier90/projections.md) |
| **Projectability** | fraction of a state that lies in the space of the atomic orbitals (`projwfc.x` prints it) |
| **BoltzWann** | `postw90.x` module that computes σ, S and κ from the Boltzmann equation — [transport](wannier90/fig-transport.md) |
| **TDF** | transport distribution function, Σ(E), from which σ, σS and K come |
| **CRTA / τ** | constant relaxation-time approximation / the relaxation time (`boltz_relax_time`) — [τ](wannier90/fig-transport.md#tau) |
| **PF / ZT / ZT_e** | power factor `Sᵀσ S` / figure of merit `T·PF/(κ_e + κ_L)` / the same without the lattice — [κ_e, PF and ZT](wannier90/fig-derived.md) |
| **κ_e / κ_L** | electronic thermal conductivity (open circuit) / lattice one — [κ_L](wannier90/fig-kappa-l.md) |
| **Slack, θ_D, θ_a** | lattice κ_L model; Debye temperature; acoustic Debye temperature, `θ_D·n^(−1/3)` |

## Interface: Portuguese ↔ English

| Português | English |
|---|---|
| Criar cálculo | Create calculation |
| Sincronizar / Baixar / Enviar ao cluster | Sync / Download / Send to cluster |
| Modo cluster (Ver arquivos do cluster) | Cluster mode |
| Submeter… / Cancelar simulação… / Apagar… | Submit… / Cancel simulation… / Delete… |
| Gerar gráfico / Exportar gráfico | Generate plot / Export plot |
| Bandas com DOS | Bands with DOS |
| Visualização 3D | 3D view |
| Resumo / Comparar com… | Summary / Compare with… |
| Recarregar config.yaml | Reload config.yaml |
| Padrão / Avançado | Standard / Advanced |
