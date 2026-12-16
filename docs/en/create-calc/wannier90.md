# Wannier90 (BoltzWann)

Transport (electrical conductivity, Seebeck coefficient and more, with BoltzWann) from Wannier functions, starting
from an SCF. The folder runs the whole chain: SCF, NSCF, `wannier90.x -pp`, `pw2wannier90.x`, `wannier90.x` and
`postw90.x`.

This page is the reference for the fields. The step by step, with diagrams, equations and the papers each choice rests
on, is in the [Wannier90](../wannier90/index.md) section (start with [Creating the calculation](../wannier90/create.md)).

- **Files**: `wannier90.qsub`, `scf_<prefix>.in`, `nscf_<prefix>.in`, `<seed>.pw2wan.in` and `<seed>.win`, where the
  seed is the SCF's `prefix`. The `.win` has no *File name* field: every Wannier90 file is named after it.
- **NSCF**: the SCF with `calculation = 'nscf'`, `nosym`, `noinv`, `diago_full_acc`, the **Bands** (`nbnd`) typed and
  `K_POINTS crystal` with **every point** of the mesh, as Wannier90's `kmesh.pl` lists them. The **NSCF and Wannier90
  mesh** (`mp_grid`, default the SCF's `K_POINTS automatic`) is Γ-centred: an SCF shift is not used (a warning says
  so). An SCF with tetrahedra gets smearing in the NSCF (`pw.x` refuses tetrahedra with a list of k-points).
- **Folders that fill the `.win`** (`.win` tab, optional, read in the background; a folder that does not fit stays
  empty, with the reason in red):
    - **Bands calculation folder**: the gap edges near E_F (the energy ranges of the bands, joined into blocks when
      they are less than 0.1 eV apart; the lower edge is the top of E_F's block, the upper one the bottom of the next
      block) and the `kpoint_path`, with the same points as the `bands.in` (`K_POINTS crystal_b`, or an explicit
      list whose vertices are the high-symmetry points `bands.x` printed). The labels are those typed for the
      folder's band plot, else the card's, else `G` and `K<n>` (with a warning); `Gamma` becomes `G`;
    - **PDOS calculation folder**: `num_wann`, the sum of the multiplicities (s = 1, p = 3, d = 5, f = 7) of the
      orbitals holding 1 % or more of the states of the **outer window** in force; without the bands folder, the
      edges too (the region without states of the total DOS that holds E_F, or the first one above). With the
      eigenvalues of the folder's NSCF, it warns when the outer window holds fewer bands than `num_wann` at a k-point,
      the frozen one more, or the highest band dips below `dis_win_max`. With SCDM projections, its `projwfc.x`
      output also gives μ and σ (below);
    - **thermo_pw folder (bulk)** and, for a slab, **Bulk SCF**: only recorded in `fingerprint.md`, where the
      [plots](../plots/wannier90.md) read them (κ_L, the total ZT and the surface correction).

    E_F is the base SCF output's; a folder's is used only without it, and one that differs by more than 0.05 eV gets
    a warning. With a folder, the new folder gets a `geracao.md` with the E_F and the edges used and where they came
    from, the six energies with their rules, `num_wann`, the initial projections (with SCDM, μ and σ with their
    source, the projectability fit and why the rule did not hold) and the table of orbitals. With
    **Gerar fingerprint.md** on, the four folders go into it with a fixed key in the label (`bands`, `pdos`,
    `thermo_pw`, `bulk_scf`), which the plots read in any language.
- **`.win`**: the template of the user's protocol, where only these keys change:
    - `boltz_2d_dir` (**Non-periodic direction**): from the SCF's structure. A lattice axis with a vacuum of at least
      5 Å makes it the Cartesian direction of the normal to the periodic plane (`z` for a slab in xy), and a bulk is
      `no`. Vacuum along more than one axis, or a normal more than 10° away from x, y and z, gets a warning;
    - `kmesh` (BoltzWann's mesh, Advanced mode): `60 60 60`, with `1` along the vacuum axis (`60 60 1`);
    - `num_bands` = the NSCF's `nbnd` (no field: `pw2wannier90.x` passes every band, and `wannier90.x` stops on another
      value) and `num_wann` (**Wannier functions**, from 1 to `num_bands`; empty = the PDOS folder's);
    - the six energies (below), `unit_cell_cart` and `atoms_cart` in `Ang` whatever units the SCF used, the band path
      (`kpoint_path`, the same editor as the [Bands](bands.md) type; empty = the bands folder's, which an edit fixes
      and **Restore the computed one** brings back; a point without a label becomes `K<n>`),
      `mp_grid` and `kpoints` (the NSCF's list without weights).

    The iterations are fixed, with no field: `dis_num_iter = 2000`, `num_iter = 5000` and `conv_window = 3`, so
    `wannier90.x` stops once the spread has converged and says so (`Wannierisation convergence criteria satisfied`,
    which the [plots](../plots/wannier90.md) check).

    BoltzWann's τ (`boltz_relax_time`) is also fixed, at **1.0 fs** (Wannier90's default is 10 fs), and σ, σS, K, κ_e and
    PF are proportional to it. For another value, edit the `.win` and run `postw90.x` again
    ([τ](../wannier90/fig-transport.md#tau)).
- **Energy windows** (eV): an empty field is computed from the edges of the bands folder, else the PDOS folder, else
  the SCF's output beside it (its Fermi level, or HOMO and LUMO when `pw.x` printed them), and the `.win` comments
  the rule (`VBM(bands) - 1.500 eV`):
    - `boltz_mu_min` = lower edge − 1.5, `boltz_mu_max` = upper edge + 1.0;
    - `dis_froz_min` = `boltz_mu_min` − 10 kT and `dis_froz_max` = `boltz_mu_max` + 10 kT at 900 K (the
      `boltz_temp_max` of the template), so the Fermi tails of μ fit in the frozen window;
    - `dis_win_min` = `dis_froz_min` − 5 and `dis_win_max` = `dis_froz_max` + 4.

    A typed value is used as it is, and the next window starts from it. Without the output or a folder, type the six.
    `dis_win_min < dis_froz_min ≤ dis_froz_max < dis_win_max` and `boltz_mu_min ≤ boltz_mu_max` are required; a
    tail of μ outside the frozen window is a warning. With only E_F known, check that μ reaches the conduction band. Where the edges come from, the 10 kT rule and the
    `num_wann` count are in [Energy windows and `num_wann`](../wannier90/windows.md).
- **Initial projections** (`.win` tab, also in the Padrão mode), three radio buttons, each with its own fields:
  **Random (random)**, the default, keeps the
  template's `begin projections` / `random` / `end projections`. **SCDM (auto_projections)** writes
  `auto_projections = true` in their place and adds `scdm_proj = .true.`, `scdm_entanglement = 'erfc'`, `scdm_mu`
  and `scdm_sigma` to the `pw2wan.in`: `pw2wannier90.x` then builds the initial projections from the density matrix
  instead of random orientations. The windows and the disentanglement stay, and `num_wann` is still the PDOS count.
    - **SCDM μ** (`scdm_mu`) and **SCDM σ** (`scdm_sigma`) show only with SCDM, in eV on the scale of the eigenvalues
      and the windows (not relative to E_F). Empty = the rule of Vitale et al. (2020) on the PDOS folder's `projwfc.x`
      output: ½ erfc((ε − μ_fit)/σ_fit) fitted by least squares to the projectability (`|psi|^2`) of every state, then
      μ = μ_fit − 3 σ_fit and σ = σ_fit;
    - the rule holds only when the fit converges with σ_fit > 0, μ_fit lies within the energies of the states, and
      the mean projectability of the states in the last 1 eV is under 0.1: the PDOS NSCF must reach the states the
      atomic orbitals no longer describe, or the rule would extrapolate. Otherwise a note under μ gives the first
      reason, and both values are asked for (type them, or redo the PDOS with more bands). Without a PDOS folder, type
      both. A σ of zero or less keeps **Criar** disabled (`pw2wannier90.x` stops on it).

    **PDOS orbitals** writes, after `random`, one line per species with the orbitals the PDOS folder shows in the
    outer window (`O: p`, `Hg: s,d`). A species takes an orbital when any of its atoms has it with 1 % or more of the
    window's states; a read-only table under the radio button shows species, orbital, "% of the window" and functions
    (2l+1 times the atoms of the species), and the automatic `num_wann` is their sum. Typed larger, the rest stays
    random (the window says how many functions); smaller, **Criar** is disabled. It needs the PDOS folder and is
    turned off with a PDOS with spin-orbit.

    The decision diagram and the equations are in
    [Initial projections: random, SCDM and PDOS orbitals](../wannier90/projections.md).
- An SCF with `nspin = 2` or `noncolin` is refused in step 1.
- **Script**: `pw.x` and `pw2wannier90.x` are [checked](index.md#check-step) as usual; `wannier90.x` and `postw90.x`
  print no `JOB DONE`, so each of their steps is checked by its own last line (`.nnkp written` and `All done:
  wannier90 exiting` in `<seed>.wout`, `All done: postw90 exiting` in `<seed>.wpout`). Their errors go to
  `<seed>.werr`.

Code: `core/calc_create/types/wannier90.py` (fields in `types/wannier90_fields.py`, what the folders give in
`types/wannier90_folders.py`, the projections in `types/wannier90_scdm.py` and `types/wannier90_orbitals.py`, the rules and the folder readers in
`core/calc_create/wannier/`, the projectabilities in `core/qe/projectability.py`); templates `qsub/wannier90.qsub.j2`, `qe/wannier90/seed.win.j2` and
`qe/wannier90/pw2wan.in.j2`.
