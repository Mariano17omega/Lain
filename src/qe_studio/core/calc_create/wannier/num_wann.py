"""``num_wann`` from a PDOS folder (spec 112 R4): the user's ``calc_num_wann.py``, on the outer window.

The user's script counts the orbitals that matter in an energy window: it integrates (trapezoid, on the
grid points inside the window) the projected DOS of each ``pdos_atm`` file, takes each one's share of the
sum, counts a file whose share is 1 % or more (``THRESHOLD``) and adds its multiplicity (s = 1, p = 3,
d = 5, f = 7). The script uses ``E_F ± 5 eV``; the user describes the window as the outer one, so the type
counts in the outer window in force (``dis_win_min`` to ``dis_win_max``). The ``ldos`` column is the sum
over m that the script adds up; a file with ``j`` (spin-orbit) or an unknown ``l`` is left out, as the
script leaves out a file whose name it cannot read.

``window_checks`` are the rules of the user's ``check_janelas.py`` on the PDOS NSCF's eigenvalues, when it
printed them: only warnings, since the Wannier90 NSCF may have another ``nbnd``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from ....i18n import _
from .sources import PdosSource
from .windows import FROZ_MAX, FROZ_MIN, WIN_MAX, WIN_MIN

__all__ = [
    "MULTIPLICITY",
    "THRESHOLD",
    "OrbitalRow",
    "WannierCount",
    "bands_top_checks",
    "count_wannier",
    "window_checks",
]

MULTIPLICITY = {"s": 1, "p": 3, "d": 5, "f": 7}
THRESHOLD = 0.01  # the share of the window's states from which an orbital counts
NUM_WANN = "num_wann"  # the .win key, also the id of its form field
LEFT_OUT = _("Projeções com spin-órbita ou l desconhecido ficam fora do num_wann ({n})")
NO_STATES = _("A PDOS não tem estados na janela externa: digite o num_wann")
FEW_OUTER = _(
    "No NSCF da PDOS (nbnd = {nbnd}), a janela externa tem {n} bandas num k-point: menos que "
    "num_wann = {num_wann}"
)
MANY_FROZEN = _(
    "No NSCF da PDOS (nbnd = {nbnd}), a janela congelada tem {n} bandas num k-point: mais que "
    "num_wann = {num_wann}"
)
LOW_TOP = _(
    "No NSCF da PDOS (nbnd = {nbnd}), a banda mais alta desce a {e} eV, abaixo de dis_win_max: a "
    "janela externa fica cortada"
)
BANDS_LOW_TOP = _(
    "Na pasta de bandas, a banda {nbnd} (a mais alta do NSCF) desce a {e} eV, abaixo de dis_win_max "
    "(estimado no caminho de bandas): a janela externa pode ficar cortada, aumente o nbnd"
)


@dataclass(frozen=True)
class OrbitalRow:
    atom: int
    species: str
    orbital: str  # ``wfc#2(p)``, as the projection file names it
    fraction: float  # of the states in the window
    multiplicity: int
    counted: bool
    l: str = ""  # noqa: E741  (projwfc's letter: s, p, d, f; spec 142)


@dataclass(frozen=True)
class WannierCount:
    num_wann: int
    rows: tuple[OrbitalRow, ...]  # from the largest share down
    notes: tuple[str, ...] = ()


def count_wannier(source: PdosSource, window: tuple[float, float]) -> WannierCount:
    """The orbitals of ``source`` in ``window`` (eV) and the ``num_wann`` they add up to (0 with a note
    when the window holds no states)."""
    low, high = window
    energy = source.energy
    first = int(np.searchsorted(energy, low, side="left"))
    last = int(np.searchsorted(energy, high, side="right")) - 1
    found: list[tuple[int, str, str, float, int, str]] = []
    left_out = 0
    for series in source.series:
        multiplicity = MULTIPLICITY.get(series.l)
        if series.j is not None or multiplicity is None:
            left_out += 1
            continue
        integral = (
            float(series.cumulative[last] - series.cumulative[first]) if last > first else 0.0
        )
        orbital = f"wfc#{series.wfc}({series.l})"
        found.append((series.atom, series.species, orbital, integral, multiplicity, series.l))
    notes = [LEFT_OUT.format(n=left_out)] if left_out else []
    total = sum(item[3] for item in found)
    if total <= 0:
        return WannierCount(0, (), (*notes, NO_STATES))
    rows = sorted(
        (
            OrbitalRow(atom, species, orbital, value / total, mult, value / total >= THRESHOLD, l)
            for atom, species, orbital, value, mult, l in found  # noqa: E741
        ),
        key=lambda row: (-row.fraction, row.atom, row.orbital),
    )
    return WannierCount(sum(r.multiplicity for r in rows if r.counted), tuple(rows), tuple(notes))


def window_checks(
    eigenvalues: np.ndarray, values: Mapping[str, float | None], num_wann: int | None
) -> list[tuple[str, str]]:
    """(field, warning) for each rule of ``check_janelas.py`` the windows break at some k-point of the
    PDOS NSCF: the outer window holds fewer bands than ``num_wann``, the frozen one more, or the top band
    dips under ``dis_win_max``. Nothing without eigenvalues or a ``num_wann``."""
    if num_wann is None or eigenvalues.ndim != 2 or not eigenvalues.size:
        return []
    nbnd = eigenvalues.shape[1]
    found: list[tuple[str, str]] = []
    win_min, win_max = values.get(WIN_MIN), values.get(WIN_MAX)
    froz_min, froz_max = values.get(FROZ_MIN), values.get(FROZ_MAX)
    if win_min is not None and win_max is not None:
        outer = ((eigenvalues >= win_min) & (eigenvalues <= win_max)).sum(axis=1)
        if outer.min() < num_wann:
            found.append(
                (NUM_WANN, FEW_OUTER.format(nbnd=nbnd, n=int(outer.min()), num_wann=num_wann))
            )
    if froz_min is not None and froz_max is not None:
        frozen = ((eigenvalues >= froz_min) & (eigenvalues <= froz_max)).sum(axis=1)
        if frozen.max() > num_wann:
            found.append(
                (NUM_WANN, MANY_FROZEN.format(nbnd=nbnd, n=int(frozen.max()), num_wann=num_wann))
            )
    if win_max is not None:
        top = float(eigenvalues[:, -1].min())
        if top <= win_max:
            found.append((WIN_MAX, LOW_TOP.format(nbnd=nbnd, e=f"{top:.3f}")))
    return found


def bands_top_checks(
    ranges: Sequence[tuple[float, float]], nbnd: int | None, win_max: float | None
) -> list[tuple[str, str]]:
    """(field, warning) when the bands folder shows the NSCF's top band (number ``nbnd``) dipping to
    ``dis_win_max`` or under it at some point of its path: the outer window would be cut there. An
    estimate (the path is not the NSCF's mesh), and only when the folder has that many bands."""
    if nbnd is None or win_max is None or nbnd < 1 or len(ranges) < nbnd:
        return []
    low = ranges[nbnd - 1][0]
    if low > win_max:
        return []
    return [(WIN_MAX, BANDS_LOW_TOP.format(nbnd=nbnd, e=f"{low:.3f}"))]
