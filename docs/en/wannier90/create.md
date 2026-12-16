# Creating the calculation, step by step

The **Wannier90 (BoltzWann)** type of [Create calculation](../create-calc/index.md) writes a folder with everything the
cluster needs. This page shows what Lain decides, in order, and what each program of the script does with the result. The
form fields are in [Create calculation ▸ Wannier90](../create-calc/wannier90.md).

## What Lain decides

```mermaid
flowchart TD
    A["base SCF<br/>(folder with input and output)"] --> B{"nspin = 2<br/>or noncolin?"}
    B -- yes --> X["refused at step 1"]
    B -- no --> C["reads prefix, K_POINTS mesh,<br/>structure, E_F and HOMO/LUMO"]
    C --> D["NSCF: calculation = nscf, nosym, noinv,<br/>diago_full_acc, typed nbnd,<br/>K_POINTS crystal with the whole mesh"]
    C --> G["geometry: boltz_2d_dir and kmesh<br/>(bulk or surface)"]
    C --> E["gap edges<br/>→ six energies"]
    P["optional folders:<br/>bands and PDOS"] -.-> E
    P -.-> H
    P -.-> K
    E --> H["num_wann"]
    H --> K["kpoint_path"]
    K --> R["initial projections:<br/>random, SCDM<br/>or PDOS orbitals"]
    D --> W
    G --> W
    R --> W["writes: seed.win, seed.pw2wan.in,<br/>wannier90.qsub"]
    W --> M["with a folder: geracao.md<br/>with a fingerprint: fingerprint.md"]
```

The dashed lines are the optional folders, read in the background: without them, each value comes from the SCF or is
typed. A typed value is used as it is, and what depends on it starts from it. The details of the edges, the windows and
`num_wann` are in [Energy windows and `num_wann`](windows.md); those of the projections, in
[Initial projections](projections.md).

### The NSCF on the whole mesh

Wannier90 needs the Bloch states at **all** the points of a Monkhorst-Pack mesh, with no symmetry reduction: they feed
the overlap and projection matrices below. So the NSCF:

- uses `nosym` and `noinv` and lists the points in `K_POINTS crystal`, in the order of Wannier90's `kmesh.pl` (the
  `kpoints` of the `.win` is the same list without the weights: `pw2wannier90.x` stops if the two differ);
- is **centred on Γ**: the SCF's mesh shift is not used (a warning says so);
- computes `nbnd` bands with `diago_full_acc`, so that the empty ones converge like the occupied ones; the `.win`'s
  `num_bands` is that same `nbnd`, because `pw2wannier90.x` passes all the bands;
- swaps tetrahedra for smearing, which `pw.x` does not accept with a list of k points.

### Bulk or surface

```mermaid
flowchart TD
    A["SCF structure"] --> B["vacuum along each lattice axis:<br/>largest empty gap between atoms"]
    B --> C{"any axis with<br/>vacuum ≥ 5 Å?"}
    C -- no --> D["boltz_2d_dir = no<br/>kmesh = 60 60 60"]
    C -- yes --> E["normal to the periodic plane<br/>n = a_j × a_k"]
    E --> F{"n within 10°<br/>of x, y or z?"}
    F -- yes --> G["boltz_2d_dir = x, y or z<br/>kmesh with 1 along the vacuum axis<br/>(for example, 60 60 1)"]
    F -- no --> H["warning: BoltzWann would invert<br/>the wrong block of σ"]
```

`boltz_2d_dir` is the **Cartesian** direction normal to the periodic plane (a₁ × a₂ for a slab), not the third lattice
vector: in a slab with a tilted c axis, the normal is still `z`. With it, BoltzWann inverts only the plane's 2×2 block to
obtain the Seebeck ([the plane block](fig-transport.md#plane-block)). Along the reciprocal vector of the vacuum axis the
bands do not disperse, so one point is enough. Vacuum along more than one axis also gives a warning.

## What the cluster runs

```mermaid
sequenceDiagram
    autonumber
    participant Q as wannier90.qsub
    participant PW as pw.x
    participant W as wannier90.x
    participant P2W as pw2wannier90.x
    participant PP as postw90.x
    Q->>PW: SCF
    PW-->>Q: output with JOB DONE
    Q->>PW: NSCF on the whole mesh
    PW-->>Q: output with JOB DONE
    Q->>W: -pp seed.win
    W-->>Q: seed.nnkp (".nnkp written" in the .wout)
    Q->>P2W: seed.pw2wan.in
    P2W-->>Q: seed.mmn, seed.amn, seed.eig
    Q->>W: seed.win
    W-->>Q: Wannier functions ("All done: wannier90 exiting")
    Q->>PP: seed.win
    PP-->>Q: BoltzWann tables ("All done: postw90 exiting")
```

Each step is checked before the next: `pw.x` and `pw2wannier90.x` by `JOB DONE`, `wannier90.x` and `postw90.x` (which do not
write `JOB DONE`) by the last line they write in `<seed>.wout` and `<seed>.wpout`. A step that fails sends the script's
e-mail and stops the chain; Wannier90's errors go to `<seed>.werr`.

| Step | Program | Reads | Writes |
|---|---|---|---|
| 1 | `pw.x` | `scf_<prefix>.in` | the charge density in `outdir/prefix.save` |
| 2 | `pw.x` | `nscf_<prefix>.in` | the Bloch states at each k point of the mesh |
| 3 | `wannier90.x -pp` | `<seed>.win` | `<seed>.nnkp`: which k points are neighbours |
| 4 | `pw2wannier90.x` | `<seed>.pw2wan.in`, `.nnkp`, the NSCF | `.mmn`, `.amn`, `.eig` |
| 5 | `wannier90.x` | `.win`, `.mmn`, `.amn`, `.eig` | `.wout`, `_band.dat`, `_band.labelinfo.dat`, `.chk` |
| 6 | `postw90.x` | `.win`, `.chk`, `.eig` | `.wpout`, `_seebeck.dat`, `_elcond.dat`, `_sigmas.dat`, `_kappa.dat`, `_boltzdos.dat` |

### What steps 3 to 5 compute

Step 3 defines, for each k point, the neighbours $\mathbf{k}+\mathbf{b}$ of a finite-difference discretisation of the
Brillouin zone ([Marzari and Vanderbilt, 1997](https://arxiv.org/abs/cond-mat/9707145)). Step 4 computes, from the NSCF
states, two matrices:

$$
M_{mn}^{(\mathbf{k},\mathbf{b})} = \langle u_{m\mathbf{k}} \mid u_{n,\mathbf{k}+\mathbf{b}} \rangle ,
\qquad
A_{mn}(\mathbf{k}) = \langle \psi_{m\mathbf{k}} \mid g_n \rangle ,
$$

the overlap between states at neighbouring k points and the projection onto the initial functions $g_n$ (random or from
SCDM). In step 5, `wannier90.x` first **disentangles** the bands, choosing within the outer window the subspace of
dimension `num_wann` that preserves the frozen window ([Souza et al., 2001](https://arxiv.org/abs/cond-mat/0108084)), and
then minimises the spread of the Wannier functions:

$$
\Omega = \sum_n \left( \langle r^2 \rangle_n - \lvert \langle \mathbf{r} \rangle_n \rvert^2 \right)
= \Omega_I + \Omega_D + \Omega_{OD} ,
$$

where $\Omega_I$ is gauge invariant (it is what the disentanglement minimises) and $\Omega_D + \Omega_{OD}$ is the rest,
minimised in the wannierisation ([Marzari et al., 2012](https://arxiv.org/abs/1112.5411)). These are the four numbers
Lain shows in the figures ([How to trust a result](quality.md#convergence)). Step 6 uses the result to interpolate the
bands and integrate the transport ([Seebeck, σ, σS and K](fig-transport.md)).

## The fixed keys of the `.win`

The `.win` follows the protocol's template, and only the form's keys change. The others are fixed:

| Key | Value | What it is for |
|---|---|---|
| `dis_num_iter`, `num_iter`, `conv_window` | 2000, 5000, 3 | `wannier90.x` stops when the spread converges and writes `Wannierisation convergence criteria satisfied` (Wannier90's default is `dis_num_iter` = 200 and `conv_window` = −1, with no convergence test) |
| `dis_mix_ratio`, `kmesh_tol`, `num_print_cycles` | 0.5, 1e-5, 50 | disentanglement mixing, neighbour tolerance, step of the printed lines |
| `bands_plot` | `true` | writes `<seed>_band.dat` and the labels, for the bands figure |
| `boltz_temp_min`, `boltz_temp_max`, `boltz_temp_step` | 50, 900, 5 (K) | the temperature grid |
| `boltz_mu_step` | 0.01 eV | the μ grid step (the range comes from the [windows](windows.md)) |
| `boltz_calc_also_dos`, `boltz_dos_energy_step`, `smr_type`, `boltz_dos_smr_fixed_en_width` | `true`, 0.01 eV, `gauss`, 0.03 eV | the BoltzWann DOS, with a fixed Gaussian broadening ([DOS](fig-dos.md)) |
| `boltz_relax_time` | **1.0 fs** | BoltzWann's τ |

!!! warning "The generated `.win` has τ = 1 fs"
    Wannier90 uses 10 fs by default, which is the value the BoltzWann references use as representative. Since σ, σS, K,
    κ_e and PF are proportional to τ, this choice changes the scale of several figures and of the total ZT. For another
    value, edit `boltz_relax_time` in the `.win` and run `postw90.x` again (steps 1 to 5 do not depend on it). See
    [τ and the constant relaxation-time approximation](fig-transport.md#tau).

## The support files

- **`geracao.md`**: written when there is a support folder, it says where each value came from (the E_F and the edges
  used, the six energies with the rule of each, `num_wann`, the projections and the table of orbitals).
- **`fingerprint.md`** (optional): stores the support folders (`bands`, `pdos`, `thermo_pw`, `bulk_scf`) under a fixed
  key, which the [figures](plot-algorithm.md#sources) read to find what they need without asking.

Code: `core/calc_create/types/wannier90.py` and the modules of `core/calc_create/wannier/` (`kmesh.py`, `geometry.py`,
`windows.py`, `edges.py`, `num_wann.py`, `scdm.py`, `win.py`); templates `qe/wannier90/seed.win.j2`,
`qe/wannier90/pw2wan.in.j2` and `qsub/wannier90.qsub.j2`.
