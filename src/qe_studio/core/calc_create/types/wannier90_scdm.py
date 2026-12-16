"""The initial projections of the Wannier90 type (spec 126): random, or SCDM with its μ and σ (the
orbitals of the PDOS, spec 142, are ``wannier90_orbitals.py``'s).

``projections`` resolves the choice for the plan of ``wannier90.py``. With SCDM, a typed μ or σ is used as
it is, and an empty one is the rule of Vitale et al. on the PDOS folder (``wannier/scdm.py``), which the
window shows filled (``work.auto``). Without the rule the plan asks for both, and with a PDOS folder a note
under μ says the first reason the rule did not hold. A σ ≤ 0 is fatal to pw2wannier90.x ("Sigma in the
SCDM method must be positive", ``QE:PP/src/pw2wannier90.f90:1096``), so it blocks "Criar".

The windows and the disentanglement stay with SCDM, as in Wannier90's tutorials 27 and 31: the frozen
window keeps the DFT states where μ moves (spec 111). ``num_wann`` stays the PDOS count.

``pw2wan_values`` gives the ``pw2wan.in`` template its SCDM keys, and ``report_lines`` what
``geracao.md`` says of the projections.
"""

from __future__ import annotations

from dataclasses import dataclass

from ....i18n import _
from ..wannier.scdm import ProjectabilityFit, VitaleRule, fit_summary, vitale
from ..wannier.sources import PdosSource
from ..wannier.win import energy_text
from .base import Work
from .wannier90_fields import (
    FILL,
    PROJECTIONS,
    RANDOM,
    SCDM,
    SCDM_MU,
    SCDM_SIGMA,
    scdm_labels,
)
from .wannier90_folders import TYPED

__all__ = [
    "NO_PDOS",
    "SIGMA_POSITIVE",
    "TYPE_THEM",
    "Projections",
    "projections",
    "pw2wan_values",
    "report_lines",
]

RULE_MU = _("regra de Vitale: μ_fit - 3 σ_fit")
RULE_SIGMA = _("regra de Vitale: σ_fit")
NO_PDOS = _("sem a pasta de PDOS")
TYPE_THEM = _("{reason}. Digite μ e σ do SCDM, ou refaça a PDOS com mais bandas")
SIGMA_POSITIVE = _("σ do SCDM precisa ser maior que zero")


@dataclass(frozen=True)
class Projections:
    """The projections chosen and, with SCDM, μ and σ in force (eV) with where they came from."""

    choice: str = RANDOM
    mu: float | None = None
    sigma: float | None = None
    mu_source: str = ""
    sigma_source: str = ""
    fit: ProjectabilityFit | None = None
    reason: str = ""  # why the rule did not hold ("" when it did, or with the random projections)

    @property
    def scdm(self) -> bool:
        return self.choice == SCDM


def projections(work: Work, pdos: PdosSource | None) -> Projections:
    """The projections of the form; with SCDM, μ and σ typed or by the rule, and the errors and the note
    of the plan."""
    if work.values[PROJECTIONS] != SCDM:  # random, or the orbitals of the PDOS (spec 142)
        return Projections(work.values[PROJECTIONS] or RANDOM)
    fit = pdos.projectability if pdos is not None else None
    rule = vitale(fit) if pdos is not None else VitaleRule(reason=NO_PDOS)
    labels = scdm_labels()
    found: dict[str, tuple[float | None, str]] = {}
    rules = {SCDM_MU: (rule.mu, RULE_MU), SCDM_SIGMA: (rule.sigma, RULE_SIGMA)}
    for key, (computed, source) in rules.items():
        typed = work.values[key]
        if typed is not None:
            found[key] = (typed, TYPED)
        elif computed is not None:
            work.auto[key] = computed
            found[key] = (computed, source)
        else:
            work.problem(key, FILL.format(label=labels[key]))
            found[key] = (None, "")
    if pdos is not None and not rule.holds and any(work.values[key] is None for key in rules):
        work.advise(SCDM_MU, TYPE_THEM.format(reason=rule.reason))
    (mu, mu_source), (sigma, sigma_source) = found[SCDM_MU], found[SCDM_SIGMA]
    if sigma is not None and sigma <= 0:
        work.problem(SCDM_SIGMA, SIGMA_POSITIVE)
    return Projections(SCDM, mu, sigma, mu_source, sigma_source, fit, rule.reason)


def pw2wan_values(chosen: Projections) -> dict[str, str] | None:
    """The ``scdm`` variable of the ``pw2wan.in`` template: None with the random projections, else μ and
    σ as the ``.win`` writes its energies ("" when unknown: the plan has an error for it)."""
    if not chosen.scdm:
        return None
    return {"mu": energy_text(chosen.mu), "sigma": energy_text(chosen.sigma)}


def report_lines(chosen: Projections) -> list[tuple[str, str]]:
    """What ``geracao.md`` says: the projections chosen and, with SCDM, μ and σ with their sources, the
    fit of the projectabilities and why the rule did not hold."""
    lines = [(_("Projeções iniciais"), _(chosen.choice))]
    if not chosen.scdm:
        return lines
    unknown = _("desconhecido")
    for key, value, source in (
        (SCDM_MU, chosen.mu, chosen.mu_source),
        (SCDM_SIGMA, chosen.sigma, chosen.sigma_source),
    ):
        lines.append((key, f"{energy_text(value)} eV ({source})" if value is not None else unknown))
    if chosen.fit is not None:
        lines.append((_("Ajuste da projetabilidade"), fit_summary(chosen.fit)))
    if chosen.reason:
        lines.append((_("Regra de Vitale"), chosen.reason))
    return lines
