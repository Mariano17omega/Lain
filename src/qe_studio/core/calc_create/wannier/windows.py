"""The energy windows of the ``.win``: BoltzWann's chemical potentials and the disentanglement windows.

Six energies (eV, absolute, on the same scale as pw.x's eigenvalues) decide what Wannier90 and
BoltzWann see. The user's protocol sets them from the SCF's Fermi level so that they "cover the whole gap
and a little of the valence and conduction bands". This module turns that into rules, applied as a
chain: each window starts from the one inside it.

1. **Chemical potentials** ``boltz_mu_min`` / ``boltz_mu_max``: the range of μ BoltzWann scans. From the
   two band edges (``Edges``): ``mu_min = low - 1.5`` and ``mu_max = high + 1.0`` (the margins of the
   user's example: ``-2.033`` is E_F - 1.5 and ``1.967`` is the CBM + 1).
2. **Frozen (inner) window** ``dis_froz_min`` / ``dis_froz_max``: the states kept exactly as pw.x
   computed them. Transport at a given μ and temperature T involves states up to about 10 kT away from
   μ (where the derivative of the Fermi function has decayed by ~e^-10), so those must be exact:
   ``froz_min = mu_min - 10 kT`` and ``froz_max = mu_max + 10 kT`` at T = ``boltz_temp_max`` (900 K in
   the template), the rule of the user's ``check_janelas.py``. The user's example does not follow it
   (its ``dis_froz_max = 0.467`` is below ``boltz_mu_max = 1.967``); every value can be typed.
3. **Outer window** ``dis_win_min`` / ``dis_win_max``: the states disentanglement may mix. It must hold
   the frozen window with room to spare: ``win_min = froz_min - 5.0`` and ``win_max = froz_max + 4.0``,
   the margins of the user's example.

A value typed by the user is used as it is and the next window in the chain starts from it. A computed
value is rounded to 3 decimals, the user's precision. The frozen window is rounded **outwards** (floor of
the minimum, ceiling of the maximum), so the 10 kT rule still holds after rounding.

The checks (``order_problems``, ``tail_problems``) say what wannier90.x or postw90.x would stop on, or what
would make the results unreliable.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field

from ....i18n import _

__all__ = [
    "ENERGY_KEYS",
    "FROZ_MAX",
    "FROZ_MIN",
    "K_B",
    "MU_BELOW",
    "MU_MAX",
    "MU_MIN",
    "NO_FERMI",
    "T_MAX",
    "WIN_MAX",
    "WIN_MIN",
    "Edges",
    "Windows",
    "edge_notes",
    "order_problems",
    "scf_edges",
    "tail",
    "tail_problems",
    "windows",
]

# The ``.win`` keys, which are also the ids of their form fields.
MU_MIN = "boltz_mu_min"
MU_MAX = "boltz_mu_max"
FROZ_MIN = "dis_froz_min"
FROZ_MAX = "dis_froz_max"
WIN_MIN = "dis_win_min"
WIN_MAX = "dis_win_max"
ENERGY_KEYS = (MU_MIN, MU_MAX, FROZ_MIN, FROZ_MAX, WIN_MIN, WIN_MAX)  # from the inside out

K_B = 8.617333262e-5  # eV/K, Boltzmann's constant (CODATA 2018), as in the user's check_janelas.py
T_MAX = 900.0  # K: ``boltz_temp_max`` of the template, the hottest temperature BoltzWann computes
TAILS = 10  # how many kT around μ the frozen window keeps
MU_BELOW = 1.5  # eV below the lower edge: the bottom of μ
MU_ABOVE = 1.0  # eV above the upper edge: the top of μ
WIN_BELOW = 5.0  # eV of outer window below the frozen one
WIN_ABOVE = 4.0  # eV of outer window above the frozen one
DECIMALS = 3
SCALE = 10**DECIMALS
ROUNDING_SLACK = 1e-6  # in units of the last decimal: floating-point noise is not a step
TOLERANCE = 1e-6  # eV: what the comparisons forgive (the values carry 3 decimals)

NO_FERMI = _(
    "Sem a saída do SCF base (E_F) nem uma pasta de bandas ou PDOS, digite as janelas de energia do "
    ".win"
)
NO_CONDUCTION_EDGE = _(
    "A saída do SCF base não dá o fundo da banda de condução: μ e as janelas saem do {name}. Confira "
    "se boltz_mu_max e dis_froz_max passam dele"
)
TAIL_OUTSIDE = _(
    "A cauda de Fermi de μ a {t} K sai da janela congelada: as propriedades nessa ponta ficam "
    "imprecisas"
)
MU_INVERTED = _("boltz_mu_max precisa ser maior ou igual a boltz_mu_min: o postw90.x para")
FROZ_INVERTED = _("dis_froz_max precisa ser maior ou igual a dis_froz_min: o wannier90.x para")
FROZ_BELOW_OUTER = _("dis_froz_min precisa ficar dentro da janela externa (acima de dis_win_min)")
FROZ_ABOVE_OUTER = _("dis_froz_max precisa ficar dentro da janela externa (abaixo de dis_win_max)")


@dataclass(frozen=True)
class Edges:
    """The two energies (eV) the windows start from: the top of the occupied states (``low``) and the
    bottom of the empty ones (``high``), with the symbols the ``.win``'s comments call them by. Equal
    when only the Fermi level is known (a metal, or a smearing SCF that printed only E_F)."""

    low: float
    high: float
    low_name: str = "E_F"
    high_name: str = "E_F"


def scf_edges(fermi: float | None, lumo: float | None, kind: str | None) -> Edges | None:
    """The edges an SCF output gives (``PwOutput.fermi``, ``lumo``, ``fermi_kind``): HOMO and LUMO when
    pw.x printed both (fixed occupations with empty bands), the HOMO alone when it printed only that,
    else its Fermi energy on both sides. None without an output."""
    if fermi is None:
        return None
    if kind == "homo_lumo" and lumo is not None:
        return Edges(fermi, lumo, "HOMO", "LUMO")
    if kind == "homo":
        return Edges(fermi, fermi, "HOMO", "HOMO")
    return Edges(fermi, fermi)


def tail(t_max: float = T_MAX) -> float:
    """``10 kT`` at ``t_max`` (eV): how far from μ the Fermi window still reaches (0.776 eV at 900 K)."""
    return TAILS * K_B * t_max


def _nearest(value: float) -> float:
    return round(value, DECIMALS) + 0.0  # + 0.0: no "-0.000"


def _down(value: float) -> float:
    return math.floor(value * SCALE + ROUNDING_SLACK) / SCALE + 0.0


def _up(value: float) -> float:
    return math.ceil(value * SCALE - ROUNDING_SLACK) / SCALE + 0.0


@dataclass(frozen=True)
class Windows:
    """The six energies in force (eV; None: neither typed nor computable) and, for each value computed
    here, the rule it came from (by ``.win`` key), written only with symbols so the ``.win`` does not
    depend on the language."""

    mu_min: float | None
    mu_max: float | None
    froz_min: float | None
    froz_max: float | None
    win_min: float | None
    win_max: float | None
    rules: Mapping[str, str] = field(default_factory=dict)

    def by_key(self) -> dict[str, float | None]:
        return {
            MU_MIN: self.mu_min,
            MU_MAX: self.mu_max,
            FROZ_MIN: self.froz_min,
            FROZ_MAX: self.froz_max,
            WIN_MIN: self.win_min,
            WIN_MAX: self.win_max,
        }


def windows(
    edges: Edges | None,
    t_max: float = T_MAX,
    typed: Mapping[str, float | None] | None = None,
) -> Windows:
    """The six energies by the chain of the module's docstring. ``typed`` holds what the user typed, by
    ``.win`` key (None or missing: compute it). Without ``edges``, μ can only be typed, and a window
    whose inner one is unknown stays None."""
    typed = typed or {}
    rules: dict[str, str] = {}
    kt = f"10 kT({t_max:.0f} K)"

    def pick(key: str, computed: float | None, rule: str) -> float | None:
        value = typed.get(key)
        if value is not None:
            return value
        if computed is not None:
            rules[key] = rule
        return computed

    mu_min = pick(
        MU_MIN,
        _nearest(edges.low - MU_BELOW) if edges else None,
        f"{edges.low_name if edges else 'E_F'} - {MU_BELOW:.3f} eV",
    )
    mu_max = pick(
        MU_MAX,
        _nearest(edges.high + MU_ABOVE) if edges else None,
        f"{edges.high_name if edges else 'E_F'} + {MU_ABOVE:.3f} eV",
    )
    reach = tail(t_max)
    froz_min = pick(
        FROZ_MIN, _down(mu_min - reach) if mu_min is not None else None, f"mu_min - {kt}"
    )
    froz_max = pick(FROZ_MAX, _up(mu_max + reach) if mu_max is not None else None, f"mu_max + {kt}")
    win_min = pick(
        WIN_MIN,
        _nearest(froz_min - WIN_BELOW) if froz_min is not None else None,
        f"froz_min - {WIN_BELOW:.3f} eV",
    )
    win_max = pick(
        WIN_MAX,
        _nearest(froz_max + WIN_ABOVE) if froz_max is not None else None,
        f"froz_max + {WIN_ABOVE:.3f} eV",
    )
    return Windows(mu_min, mu_max, froz_min, froz_max, win_min, win_max, rules)


def _below(a: float | None, b: float | None) -> bool:
    """``a < b`` within ``TOLERANCE``; True when either is unknown (nothing to check)."""
    return a is None or b is None or a < b - TOLERANCE


def _not_above(a: float | None, b: float | None) -> bool:
    """``a ≤ b`` within ``TOLERANCE``; True when either is unknown."""
    return a is None or b is None or a <= b + TOLERANCE


def order_problems(values: Mapping[str, float | None]) -> list[tuple[str, str]]:
    """(field, error) for each energy that breaks ``win_min < froz_min ≤ froz_max < win_max`` or
    ``mu_min ≤ mu_max``.

    wannier90.x stops on an inverted pair of windows (``readwrite.F90``: "check disentanglement
    windows") and postw90.x on an inverted μ range ("boltz_mu_max must be greater than boltz_mu_min").
    A frozen window that reaches past the outer one does not stop it: the frozen states are looked
    for only inside the outer window (``disentangle.F90``, ``dis_windows``), so the part outside is lost
    in silence. The user's protocol asks for the outer window strictly around the frozen one."""
    found = []
    if not _not_above(values.get(MU_MIN), values.get(MU_MAX)):
        found.append((MU_MAX, MU_INVERTED))
    if not _not_above(values.get(FROZ_MIN), values.get(FROZ_MAX)):
        found.append((FROZ_MAX, FROZ_INVERTED))
    if not _below(values.get(WIN_MIN), values.get(FROZ_MIN)):
        found.append((FROZ_MIN, FROZ_BELOW_OUTER))
    if not _below(values.get(FROZ_MAX), values.get(WIN_MAX)):
        found.append((FROZ_MAX, FROZ_ABOVE_OUTER))
    return found


def tail_problems(
    values: Mapping[str, float | None], t_max: float = T_MAX
) -> list[tuple[str, str]]:
    """(field, warning) for each end of μ whose 10 kT tail at ``t_max`` leaves the frozen window: the
    transport there mixes states that disentanglement changed. A warning, never an error."""
    reach = tail(t_max)
    message = TAIL_OUTSIDE.format(t=f"{t_max:.0f}")
    found = []
    mu_min, mu_max = values.get(MU_MIN), values.get(MU_MAX)
    if mu_min is not None and not _not_above(values.get(FROZ_MIN), mu_min - reach):
        found.append((MU_MIN, message))
    if mu_max is not None and not _not_above(mu_max + reach, values.get(FROZ_MAX)):
        found.append((MU_MAX, message))
    return found


def edge_notes(edges: Edges | None, found: Windows) -> list[tuple[str, str]]:
    """(field, warning) when μ was computed with no gap known (both edges the same energy): with
    smearing pw.x prints only E_F, and with fixed occupations and no empty bands only the HOMO. Then
    1 eV above it may not reach the conduction band of a semiconductor (the user's example: E_F =
    -0.533 eV, conduction band from 0.966 eV)."""
    if edges is None or edges.low != edges.high or MU_MAX not in found.rules:
        return []
    return [(MU_MAX, NO_CONDUCTION_EDGE.format(name=edges.high_name))]
