# Initial projections: random × SCDM

Minimising the spread Ω is not convex: `wannier90.x` starts from a guess, the projections
$A_{mn}(\mathbf{k}) = \langle \psi_{m\mathbf{k}} \mid g_n \rangle$ onto initial functions $g_n$, and reaches the nearest
local minimum ([Marzari et al., 2012](https://arxiv.org/abs/1112.5411)). Lain offers two guesses, in the `.win` tab:

```mermaid
flowchart LR
    A{"Initial projections"} -- "Random (default)" --> B[".win: begin projections / random /<br/>end projections<br/>pw2wan.in without scdm keys"]
    A -- "SCDM" --> C[".win: auto_projections = true<br/>pw2wan.in: scdm_proj = .true.,<br/>scdm_entanglement = erfc,<br/>scdm_mu and scdm_sigma"]
    C --> D["pw2wannier90.x builds the .amn<br/>from the density matrix"]
```

- **Random**: the template's `random` block. It asks for nothing, but with many functions the minimisation falls into
  local minima easily; always check the [convergence](quality.md#convergence).
- **SCDM** (selected columns of the density matrix): the initial projections come from the NSCF states themselves,
  without choosing orbitals by hand. The method was extended to entangled bands by
  [Damle and Lin (2018)](https://arxiv.org/abs/1703.06958) and is in Wannier90 3
  ([Pizzi et al., 2020](https://doi.org/10.1088/1361-648X/ab51ff)), which requires `auto_projections` in the `.win`. The
  disentanglement, the windows and `num_wann` (counted on the PDOS) stay as before.

## The weight of each state

With `scdm_entanglement = 'erfc'`, `pw2wannier90.x` weights each state by its energy ε (in eV, on the scale of the
eigenvalues and the windows, **not** relative to E_F):

$$
f(\varepsilon) = \tfrac{1}{2}\,\mathrm{erfc}\!\left(\frac{\varepsilon - \mu}{\sigma}\right).
$$

States well below μ weigh 1 and those well above weigh 0; σ is the width of the transition. Choosing μ and σ by hand
requires knowing where the states stop being described by atomic orbitals. The rule of
[Vitale et al. (2020)](https://doi.org/10.1038/s41524-020-0312-y) does it from the **projectability** of each state, the
fraction of it that lies in the space of the pseudopotential's atomic orbitals A:

$$
p_{n\mathbf{k}} = \langle \psi_{n\mathbf{k}} \rvert\, P_A \,\lvert \psi_{n\mathbf{k}} \rangle ,
$$

which `projwfc.x` prints. The projectability is close to 1 in the valence states and falls to 0 in the high-energy
(free-electron-like) states. A least-squares fit of $\tfrac{1}{2}\mathrm{erfc}\big((\varepsilon-\mu_{fit})/\sigma_{fit}\big)$
to these points gives

$$
\mu = \mu_{fit} - 3\,\sigma_{fit}, \qquad \sigma = \sigma_{fit}
$$

(eqs. 16, 22 and 23 of the paper). The 3σ shift makes the weight $\tfrac12\mathrm{erfc}(3) \approx 10^{-5}$ where the
projectability starts to fall, so that only well-described states really weigh.

## When Lain uses the rule

```mermaid
flowchart TD
    A["SCDM chosen"] --> B{"μ and σ typed?"}
    B -- yes --> Z["uses the typed ones"]
    B -- no --> C{"PDOS folder with the<br/>projectabilities of projwfc.x?"}
    C -- no --> Y["asks for both values"]
    C -- yes --> D["fits the erfc to p_nk of all the states"]
    D --> E{"1. does the fit converge<br/>with σ_fit > 0?"}
    E -- no --> Y
    E -- yes --> F{"2. μ_fit between the lowest and the<br/>highest state energy?"}
    F -- no --> Y
    F -- yes --> G{"3. is the mean of p_nk over the<br/>last 1 eV below 0.1?"}
    G -- no --> Y
    G -- yes --> H["μ = μ_fit − 3 σ_fit<br/>σ = σ_fit"]
```

Condition 3 is the one that weighs most: the fit is only an interpolation, not an extrapolation, if the PDOS's NSCF
reaches the states that atomic orbitals no longer describe. In an NSCF that is too short, the projectability is still
high at the top and the rule would give a μ below the conduction band, which would be left out. When a condition fails, a
note under the μ field gives the first reason and both values are asked for: type them, or redo the PDOS with more bands.
A σ equal to zero or negative leaves **Create** disabled, because `pw2wannier90.x` stops with it.

`geracao.md` records the values used, where they came from, the projectability fit and, when the rule did not hold, why.

## Which to choose

| | Random | SCDM |
|---|---|---|
| Effort | none | a PDOS with enough bands, or typed μ and σ |
| Risk | local minimum, especially with many functions | badly chosen μ and σ; a short NSCF in the PDOS |
| After running | check the convergence and the localisation | same: SCDM is only the starting point |

In both cases, the result is only valid after checking the `.wout` warnings in the figures
([How to trust a result](quality.md)): SCDM improves the starting point, but `wannier90.x` still has to converge.

Code: `core/calc_create/wannier/scdm.py` and `core/calc_create/types/wannier90_scdm.py`; the projectabilities are read by
`core/qe/projectability.py`.
