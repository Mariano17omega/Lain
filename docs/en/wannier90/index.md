# Wannier90 (BoltzWann): overview

This section explains **how** Lain creates a Wannier90 + BoltzWann calculation and **how** each figure is computed from
the files it produces: the steps, the equations and the papers each choice rests on. For the form fields and the panel
buttons, see the reference pages [Create calculation ▸ Wannier90](../create-calc/wannier90.md) and
[Plots ▸ Wannier90](../plots/wannier90.md).

## The three phases

```mermaid
flowchart TD
    subgraph L1["Lain: Create calculation"]
        SCF["base SCF<br/>(output and input)"] --> PLANO["plan: NSCF, .win,<br/>pw2wan.in, .qsub"]
        PASTAS["optional folders:<br/>bands, PDOS, thermo_pw"] -.-> PLANO
    end
    PLANO --> PASTA[("Wannier90 folder")]
    PASTA --> QSUB
    subgraph CL["Cluster: wannier90.qsub"]
        QSUB["qsub"] --> A["pw.x: SCF"] --> B["pw.x: NSCF<br/>on the whole mesh"] --> C["wannier90.x -pp<br/>writes the .nnkp"] --> D["pw2wannier90.x<br/>.mmn, .amn, .eig"] --> E["wannier90.x<br/>Wannier functions"] --> F["postw90.x<br/>BoltzWann"]
    end
    F --> SAIDA["files: .wout, _band.dat, .eig,<br/>_seebeck, _elcond, _sigmas, _kappa, _boltzdos"]
    SAIDA --> PULL["Lain: pull to the local folder"]
    subgraph L2["Lain: Generate plot"]
        PULL --> DADOS["reading in the background<br/>and checks"] --> FIG["11 figures"]
    end
```

1. **[Create the calculation](create.md)**: from an SCF, Lain writes the NSCF, the `<seed>.win`, the `<seed>.pw2wan.in`
   and the `wannier90.qsub`. Nothing runs on your computer. The [energy windows](windows.md) and the
   [initial projections](projections.md) are the choices that weigh most on the result.
2. **Run on the cluster**: the script chains the six programs and checks each step by the last line it writes.
3. **[Plot](plot-algorithm.md)**: after the pull, **Generate plot** reads the files, checks the convergence and opens
   nineteen figures. Without the thermo_pw folder, κ_L and the total ZT (against μ and against T) do not open; without the bands or the PDOS folder,
   the figures come out without the comparison with the DFT.

## The physics in one chain

```mermaid
flowchart LR
    A["DFT Bloch states<br/>ε_nk, ψ_nk"] --> B["Disentanglement<br/>outer and frozen window"]
    B --> C["Wannier functions<br/>minimum of the spread Ω"]
    C --> D["Hamiltonian H(R)<br/>in real space"]
    D --> E["Fourier interpolation<br/>ε_nk and v_nk on a dense mesh"]
    E --> F["TDF Σ_ij(E)<br/>with constant τ"]
    F --> G["σ, σS, K and S"]
    G --> H["κ_e, PF and ZT_e"]
    H --> J["total ZT"]
    I["Slack κ_L<br/>(bulk + thermo_pw)"] --> J
```

The Wannier functions ([Marzari and Vanderbilt, 1997](https://arxiv.org/abs/cond-mat/9707145); review in
[Marzari et al., 2012](https://arxiv.org/abs/1112.5411)) give a compact Hamiltonian in real space. With it, the bands
and the velocities are computed at any k point by a Fourier sum
([Yates et al., 2007](https://arxiv.org/abs/cond-mat/0702554)), which makes the dense mesh that transport needs
affordable. BoltzWann ([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587)) integrates those bands in the Boltzmann
equation with a constant relaxation time and returns σ, σS and K. Lain computes the rest (κ_e, PF, ZT) from those
tables, and κ_L comes from another model, Slack's, with the elastic constants of thermo_pw.

## Which figure comes from where

| Figure | Files it reads | How it is computed |
|---|---|---|
| DFT × Wannier90 bands | `<seed>_band.dat`, `<seed>_band.labelinfo.dat`, `<seed>.eig`, `.win`; the `bands.x` bands | [Bands](fig-bands.md) |
| BoltzWann DOS | `<seed>_boltzdos.dat`; the `projwfc.x` DOS (PDOS folder) | [DOS](fig-dos.md) |
| Seebeck (S) | `_seebeck.dat` | [S](fig-transport.md#seebeck) |
| Electrical conductivity (σ) | `_elcond.dat` | [σ](fig-transport.md#sigma) |
| σS | `_sigmas.dat` | [σS](fig-transport.md#sigma-s) |
| K coefficient | `_kappa.dat` | [K](fig-transport.md#k-coefficient) |
| Electronic thermal conductivity (κ_e) | `_kappa.dat`, `_elcond.dat`, `_seebeck.dat` | [κ_e](fig-derived.md#kappa-e) |
| Power factor (PF) | `_elcond.dat`, `_seebeck.dat` | [PF](fig-derived.md#pf) |
| Electronic ZT (ZT_e) | the previous three | [ZT_e](fig-derived.md#zt-e) |
| κ_L (Slack) | the thermo_pw folder; the bulk SCF | [κ_L](fig-kappa-l.md) |
| Total ZT | those of ZT_e, plus κ_L | [Total ZT](fig-kappa-l.md#zt-total) |

All of them also read the `.win` (cell, windows, `boltz_2d_dir`), the `.wout` (convergence) and the `.wpout` (τ).

## What the method does not solve

!!! warning "Limits that hold for any figure"
    - **τ is a parameter, not a result.** σ, σS, K, κ_e and PF are proportional to τ, and the total ZT depends on it too.
      S and ZT_e do not ([τ](fig-transport.md#tau)).
    - **The gap comes from the DFT.** With a functional that underestimates it, bipolar transport starts too early in
      the S(T) curves at high temperature.
    - **κ_L is the Slack model**, an estimate from the elastic constants, and it holds for T ≳ θ_a
      ([κ_L](fig-kappa-l.md#validity)).
    - **Only one spin component**: an SCF with `nspin = 2` or `noncolin` is refused when the calculation is created.

Before trusting any curve, go through [How to trust a result](quality.md). The sources of each claim are in
[References](references.md).
