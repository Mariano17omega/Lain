"""μ and σ of the SCDM projections (spec 126): the rule of Vitale et al. from the PDOS folder.

With ``scdm_proj``, pw2wannier90.x builds the initial projections from the density matrix, each state
weighted by ½ erfc((ε − scdm_mu) / scdm_sigma), ε in eV on the scale of the eigenvalues
(``QE:PP/src/pw2wannier90.f90:5829``). Vitale et al., npj Comput. Mater. 6, 66 (2020), eqs. 16, 22 and
23, take μ and σ from the projectability p_nk of every state (``|psi|^2`` of projwfc.x,
``core/qe/projectability.py``): fit ½ erfc((ε − μ_fit) / σ_fit) to it by least squares, then μ = μ_fit −
3 σ_fit and σ = σ_fit.

The fit is an extrapolation unless the states reach those the atomic orbitals no longer describe, so the
rule holds only when, at the same time (``vitale``):

1. the fit converges with σ_fit > 0;
2. μ_fit lies between the lowest and the highest energy of the states;
3. the mean p_nk of the states in the last 1 eV (``TAIL_WIDTH``, from the highest energy down) is under
   0.1 (``TAIL_MAX``).

Measured on the user's runs: the slab's NSCF stops at 5.74 eV with p = 0.36 there (μ would be −9.04
eV, which leaves the conduction band out), the bulk's μ_fit lies above all its states, and only the Al
fixture, whose NSCF reaches 86 eV, passes.

The fit starts at the median of the energies with σ = 1: from μ = 0 the Al fixture falls into a local
minimum (μ_fit = 0.29, residual 4.66 against 2.76).
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np

from ....i18n import _, ngettext
from ..surface.report import decimal

__all__ = [
    "MIN_STATES",
    "NOT_CONVERGED",
    "NO_PROJECTABILITY",
    "OUTSIDE",
    "SHORT",
    "SIGMA_SHIFT",
    "TAIL_MAX",
    "TAIL_WIDTH",
    "ProjectabilityFit",
    "VitaleRule",
    "fit_projectability",
    "fit_summary",
    "vitale",
]

TAIL_WIDTH = 1.0  # eV: the last stretch of the states, from the highest energy down
TAIL_MAX = 0.1  # the mean p_nk there must be under it: the states reach the poorly projected ones
SIGMA_SHIFT = 3  # μ = μ_fit − 3 σ_fit (Vitale et al., eq. 23)
MIN_STATES = 3  # fewer states than that do not fit two parameters

NO_PROJECTABILITY = _("A saída do projwfc.x da pasta de PDOS não tem as projetabilidades (|psi|^2)")
NOT_CONVERGED = _("O ajuste da projetabilidade não convergiu")
OUTSIDE = _("μ_fit = {mu} eV fica fora das energias da PDOS ({lo} a {hi} eV)")
SHORT = _(
    "O NSCF da PDOS não chega aos estados de projetabilidade baixa (média {p} no último 1 eV, até "
    "{e} eV): a regra de Vitale extrapolaria (μ = {mu} eV)"
)


@dataclass(frozen=True)
class ProjectabilityFit:
    """The fit of ½ erfc((ε − μ_fit) / σ_fit) to the projectabilities, and what the rule checks."""

    count: int  # states
    low: float  # their lowest and highest energy, eV
    high: float
    tail_mean: float  # the mean p_nk of the states in [high − TAIL_WIDTH, high]
    mu_fit: float | None = None  # eV; both None: the fit did not converge
    sigma_fit: float | None = None

    @property
    def converged(self) -> bool:
        return self.mu_fit is not None and self.sigma_fit is not None and self.sigma_fit > 0


@dataclass(frozen=True)
class VitaleRule:
    """μ and σ by the rule (eV, 3 decimals), or why it does not hold."""

    mu: float | None = None
    sigma: float | None = None
    reason: str = ""  # "" when the rule holds

    @property
    def holds(self) -> bool:
        return not self.reason


def _least_squares(energies: np.ndarray, found: np.ndarray) -> tuple[float, float] | None:
    """(μ_fit, σ_fit), None when the fit does not converge or ends on a value that is not finite."""
    from scipy.optimize import OptimizeWarning, curve_fit  # lazy: only a PDOS folder needs them
    from scipy.special import erfc

    def model(energy: np.ndarray, mu: float, sigma: float) -> np.ndarray:
        return 0.5 * erfc((energy - mu) / sigma)

    start = (float(np.median(energies)), 1.0)
    try:
        with warnings.catch_warnings(), np.errstate(all="ignore"):
            warnings.simplefilter("ignore", OptimizeWarning)
            best, __ = curve_fit(model, energies, found, p0=start)
    except (RuntimeError, ValueError):
        return None
    mu, sigma = float(best[0]), float(best[1])
    return (mu, sigma) if np.isfinite(mu) and np.isfinite(sigma) else None


def fit_projectability(energies: np.ndarray, found: np.ndarray) -> ProjectabilityFit | None:
    """The fit over every state of ``energies`` (eV) with its projectability ``found``; None when there
    is no state."""
    energies = np.asarray(energies, dtype=float)
    found = np.asarray(found, dtype=float)
    if not energies.size:
        return None
    high = float(energies.max())
    tail = float(found[energies >= high - TAIL_WIDTH].mean())
    fitted = _least_squares(energies, found) if energies.size >= MIN_STATES else None
    mu_fit, sigma_fit = fitted if fitted is not None else (None, None)
    return ProjectabilityFit(
        int(energies.size), float(energies.min()), high, tail, mu_fit, sigma_fit
    )


def _energy(value: float) -> str:
    return decimal(value + 0.0, 2)


def vitale(fit: ProjectabilityFit | None) -> VitaleRule:
    """μ = μ_fit − 3 σ_fit and σ = σ_fit when the three conditions hold; else the first that fails."""
    if fit is None:
        return VitaleRule(reason=NO_PROJECTABILITY)
    mu_fit, sigma_fit = fit.mu_fit, fit.sigma_fit
    if mu_fit is None or sigma_fit is None or sigma_fit <= 0:
        return VitaleRule(reason=NOT_CONVERGED)
    if not fit.low <= mu_fit <= fit.high:
        reason = OUTSIDE.format(mu=_energy(mu_fit), lo=_energy(fit.low), hi=_energy(fit.high))
        return VitaleRule(reason=reason)
    mu = mu_fit - SIGMA_SHIFT * sigma_fit
    if fit.tail_mean >= TAIL_MAX:
        reason = SHORT.format(p=decimal(fit.tail_mean, 2), e=_energy(fit.high), mu=_energy(mu))
        return VitaleRule(reason=reason)
    return VitaleRule(round(mu, 3) + 0.0, round(sigma_fit, 3) + 0.0)


def fit_summary(fit: ProjectabilityFit) -> str:
    """The fit as ``geracao.md`` tells it: μ_fit and σ_fit (or that it did not converge), the states
    and their energies, and the mean p_nk of the last 1 eV."""
    states = ngettext(
        "{n} estado, de {lo} a {hi} eV", "{n} estados, de {lo} a {hi} eV", fit.count
    ).format(n=fit.count, lo=_energy(fit.low), hi=_energy(fit.high))
    tail = _("média de p_nk {p} no último 1 eV").format(p=decimal(fit.tail_mean, 2))
    if fit.mu_fit is None or fit.sigma_fit is None:
        head = _("não convergiu")
    else:
        head = _("μ_fit = {mu} eV, σ_fit = {sigma} eV").format(
            mu=decimal(fit.mu_fit + 0.0, 3), sigma=decimal(fit.sigma_fit + 0.0, 3)
        )
    return f"{head} ({states}; {tail})"
