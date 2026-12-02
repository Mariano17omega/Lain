# Energy windows and `num_wann`

Six energies (in eV, on the absolute scale of the `pw.x` eigenvalues) decide what Wannier90 and BoltzWann see, and
`num_wann` says how many Wannier functions describe that stretch of the bands. Lain computes all of them by chained
rules, each window starting from the one inside it; any typed value is used as it is.

## The four windows

```mermaid
flowchart TB
    subgraph EXT["outer window: dis_win_min to dis_win_max"]
        subgraph FRZ["frozen window: dis_froz_min to dis_froz_max"]
            subgraph MU["BoltzWann μ range: boltz_mu_min to boltz_mu_max"]
                GAP["gap edges: valence top (bottom) and conduction bottom (top)"]
            end
        end
    end
```

- **μ range** (`boltz_mu_min`, `boltz_mu_max`): the chemical-potential interval that `postw90.x` sweeps.
- **Frozen window** (`dis_froz_min`, `dis_froz_max`): the states inside it enter the final subspace **unchanged**
  ([Souza et al., 2001](https://arxiv.org/abs/cond-mat/0108084)). They must cover the states that transport sees.
- **Outer window** (`dis_win_min`, `dis_win_max`): the states that the disentanglement may mix to reach the subspace of
  dimension `num_wann`.

### The chain of rules

| Energy | Rule | Example with valence top = 0.000 and conduction bottom = 1.000 eV |
|---|---|---|
| `boltz_mu_min` | lower edge − 1.5 eV | −1.500 |
| `boltz_mu_max` | upper edge + 1.0 eV | 2.000 |
| `dis_froz_min` | `boltz_mu_min` − 10 kT, rounded down | −2.276 |
| `dis_froz_max` | `boltz_mu_max` + 10 kT, rounded up | 2.776 |
| `dis_win_min` | `dis_froz_min` − 5 eV | −7.276 |
| `dis_win_max` | `dis_froz_max` + 4 eV | 6.776 |

The kT is that of BoltzWann's maximum temperature (900 K, the template's `boltz_temp_max`), and $10\,k_B T = 0.776$ eV.

!!! info "Why 10 kT?"
    The transport integrals weight the states by the derivative of the Fermi function,

    $$
    -\frac{\partial f}{\partial E} = \frac{1}{4 k_B T}\,\mathrm{sech}^2\!\left(\frac{E-\mu}{2 k_B T}\right)
    \;\approx\; \frac{1}{k_B T}\, e^{-\lvert E-\mu \rvert / k_B T}
    \quad (\lvert E-\mu \rvert \gg k_B T),
    $$

    which falls to about $e^{-10} \approx 5\times 10^{-5}$ at 10 kT from μ
    ([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587), eqs. 5 to 7 of the preprint). Only inside the frozen window
    are the states those of the DFT: outside it, the disentanglement recombines them. That is why the frozen window runs
    from `boltz_mu_min` − 10 kT to `boltz_mu_max` + 10 kT, and Lain warns when a tail of μ leaves it.

The required order is `dis_win_min < dis_froz_min ≤ dis_froz_max < dis_win_max` and `boltz_mu_min ≤ boltz_mu_max`:
`wannier90.x` and `postw90.x` stop when it is violated, and the form disables **Create** until you fix it.

## Where the gap edges come from

```mermaid
flowchart TD
    A["edges: lower and upper"] --> B{"bands folder?"}
    B -- yes --> C["groups the bands' energy ranges into blocks<br/>(ranges less than 0.1 eV apart)<br/>lower = top of the E_F block<br/>upper = bottom of the next block"]
    B -- no --> D{"PDOS folder?"}
    D -- yes --> E["region of the total DOS with no states<br/>that contains E_F, or the first above it<br/>lower and upper = its ends"]
    D -- no --> F{"output of the base SCF"}
    F -- "HOMO and LUMO" --> G["lower = HOMO<br/>upper = LUMO"]
    F -- "only E_F" --> H["lower = upper = E_F<br/>warning: μ may not reach the conduction band"]
    F -- "nothing" --> I["type the six energies"]
```

E_F is the one in the base SCF's output, the run that `pw2wannier90.x` uses; that of a folder is only used without it,
and a difference of more than 0.05 eV between the two gives a warning (it may be another structure). Each energy in the
`.win` carries, beside it in a comment, the rule that produced it (`VBM(bands) - 1.500 eV`).

!!! warning "Metals and insulators with smearing"
    - In a **metal**, E_F lies inside a wide band and the top of the block that contains it may be far from it: then
      `boltz_mu_min` = top − 1.5 leaves E_F outside μ. Check that `[boltz_mu_min, boltz_mu_max]` contains E_F and type
      the values if it does not.
    - With **only the SCF** on an insulator with smearing, `pw.x` prints just E_F, which can fall anywhere in the gap, and
      `boltz_mu_max` = E_F + 1.0 may not reach the conduction band. The warning asks for the bands or PDOS folder.

## The number of Wannier functions

`num_wann` is the sum of the multiplicities of the orbitals that matter in the stretch of the bands that the outer window
covers:

```mermaid
flowchart TD
    A["pdos_atm files of projwfc.x<br/>(one per atom and per orbital)"] --> B["integrates each file's PDOS<br/>over the outer window (trapezoidal rule)"]
    B --> C["fraction of the file =<br/>its integral / the sum of all"]
    C --> D{"fraction ≥ 1 %?"}
    D -- yes --> E["adds the multiplicity:<br/>s = 1, p = 3, d = 5, f = 7"]
    D -- no --> F["the orbital does not count"]
    E --> G["num_wann"]
    G --> H{"at every k: states of the frozen window ≤ num_wann<br/>≤ states of the outer window?"}
    H -- no --> I["warning, with the NSCF eigenvalues of the PDOS"]
```

The disentanglement only exists if the outer window has, at **every** k point, at least `num_wann` states, and the frozen
one at most `num_wann` (Wannier90 stops with an error in both cases; see the step in
[Souza et al., 2001](https://arxiv.org/abs/cond-mat/0108084)). Lain checks those counts with the NSCF eigenvalues of the
PDOS folder when it printed them, and also warns when the highest band falls below `dis_win_max` (`nbnd` cut the outer
window).

!!! note "The 1 % threshold is per file"
    Each `pdos_atm` file is of **one atom**. In a large supercell, an element's weight is split among many atoms and each
    one may fall below 1 %, even when together they add up to a lot. Check the orbital table in `geracao.md` and type
    `num_wann` when the count does not match the material's chemistry: a dimension with no counterpart in localised
    orbitals makes localisation harder ([Marzari et al., 2012](https://arxiv.org/abs/1112.5411)).

Code: `core/calc_create/wannier/windows.py`, `edges.py` and `num_wann.py`.
