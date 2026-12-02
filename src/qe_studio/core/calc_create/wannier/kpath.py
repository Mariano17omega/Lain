"""The ``.win``'s band path from a bands folder (spec 112 R3): the same points as its ``bands.in``.

The user plots Wannier90's interpolated bands over the DFT ones to check they are the same bands, so the
``kpoint_path`` must follow the very path of the bands run, only written in Wannier90's way (``win.py``):

- ``K_POINTS crystal_b`` (the usual): its vertices, weights and labels as they are.
- ``K_POINTS crystal`` (an explicit list, as a path tool writes it): the vertices are the points of the
  list where bands.x found its high-symmetry points. bands.x prints their x coordinate (and a rounded
  Cartesian position); the x of each point of the list is computed the way bands.x does
  (``bands_x.path_coordinates``) and matched in order, so the coordinates written are the list's own.
- ``tpiba`` and ``tpiba_b``: the same, converted to crystal coordinates with the cell of the bands input.

Labels: those typed in Lain for the folder's plot, else the card's comments, else ``G`` for Γ and
``K<n>`` for the others (with a warning). ``Gamma`` becomes ``G``, as in the user's ``.win``: the
``kpoint_path`` labels end up as they are in Wannier90's ``_band.labelinfo.dat``.
"""

from __future__ import annotations

import numpy as np

from ....i18n import _
from ...qe.bands_x import path_coordinates
from ..kpath import KPath, KPoint
from .sources import BandsSource

__all__ = [
    "CELL_DIFFERS",
    "GENERATED_LABELS",
    "NO_PATH",
    "cell_differs",
    "path_from_bands",
]

GENERATED_LABELS = _("Rótulos gerados no kpoint_path: confira")
NO_PATH = _("A pasta de bandas não dá um caminho: digite o kpoint_path")
CELL_DIFFERS = _(
    "A pasta de bandas usa outra célula: as coordenadas do caminho podem não corresponder"
)
GAMMA_NAMES = {"gamma", "g", "γ", "\\gamma", "gm"}
X_TOLERANCE = 6e-4  # bands.x prints x with 4 decimals
CELL_TOLERANCE = 1e-4  # Å


def _label(text: str) -> str:
    text = text.strip()
    return "G" if text.lower() in GAMMA_NAMES else text


def _triple(row: np.ndarray) -> tuple[float, float, float]:
    return (float(row[0]) + 0.0, float(row[1]) + 0.0, float(row[2]) + 0.0)  # + 0.0: no -0.0


def _crystal(points: np.ndarray, mode: str, source: BandsSource) -> np.ndarray | None:
    """The points in crystal coordinates (None: a tpiba card without a cell to convert it)."""
    if not mode.startswith("tpiba"):
        return points
    if source.cell is None or source.alat <= 0:
        return None
    return points @ source.cell.T / source.alat  # k·a_i in units of 2π


def _match(x: np.ndarray, cartesian: np.ndarray, source: BandsSource) -> list[int] | None:
    """The index in the list of each high-symmetry point bands.x printed, in order."""
    found: list[int] = []
    for n, target in enumerate(source.hs_x):
        start = found[-1] + 1 if found else 0
        near = [i for i in range(start, len(x)) if abs(x[i] - target) <= X_TOLERANCE]
        if not near:
            return None
        if n < len(source.hs_kpoints) and len(near) > 1:
            printed = np.asarray(source.hs_kpoints[n], dtype=float)
            # Points at the same x (a jump, a repeated point): the nearest to the printed position.
            near.sort(key=lambda i: (float(np.linalg.norm(cartesian[i] - printed)), i))
        found.append(near[0])
    return found if len(found) >= 2 else None


def _vertices(points: np.ndarray, mode: str, source: BandsSource) -> tuple[list[int], list[int]]:
    """The indices of the path's vertices in the card and the points to the next of each."""
    if mode.endswith("_b"):
        card = source.card
        assert card is not None
        weights = [max(int(round(w)), 1) for w in card.weights]
        return list(range(len(points))), weights
    if source.cell is None or not source.hs_x:
        return [], []
    reciprocal = np.linalg.inv(source.cell).T * source.alat  # rows b_i in units of 2π/alat
    cartesian = points @ reciprocal
    indices = _match(path_coordinates(cartesian), cartesian, source)
    if indices is None:
        return [], []
    steps = [b - a for a, b in zip(indices, indices[1:], strict=False)] + [1]
    return indices, steps


def _labels(source: BandsSource, indices: list[int], frac: np.ndarray) -> tuple[list[str], bool]:
    """The label of each vertex and whether some had to be generated."""
    card = source.card
    assert card is not None
    from_card = [card.labels[i] for i in indices] if len(card.labels) == len(card.points) else []
    typed = list(source.labels) + [""] * len(indices)
    labels, generated = [], False
    for n, index in enumerate(indices):
        label = _label(typed[n]) or (_label(from_card[n]) if from_card else "")
        if not label:
            generated = True
            label = "G" if np.allclose(frac[index], 0.0, atol=1e-8) else f"K{n + 1}"
        labels.append(label)
    return labels, generated


def path_from_bands(source: BandsSource) -> tuple[KPath | None, list[str]]:
    """The band path of the folder's ``bands.in`` and the warnings about it (None: there is none)."""
    card = source.card
    if card is None or len(card.points) < 2:
        return None, [NO_PATH]
    mode = card.mode.lower()
    if mode not in ("crystal_b", "tpiba_b", "crystal", "tpiba"):
        return None, [NO_PATH]
    frac = _crystal(np.asarray(card.points, dtype=float), mode, source)
    if frac is None:
        return None, [NO_PATH]
    indices, steps = _vertices(frac, mode, source)
    if len(indices) < 2:
        return None, [NO_PATH]
    labels, generated = _labels(source, indices, frac)
    points = tuple(
        KPoint(label, _triple(frac[i]), step)
        for label, i, step in zip(labels, indices, steps, strict=True)
    )
    last = len(points) - 1
    breaks = frozenset(n for n, step in enumerate(steps) if n < last and step <= 1)
    return KPath(points, breaks), [GENERATED_LABELS] if generated else []


def cell_differs(source: BandsSource, cell: np.ndarray | None) -> bool:
    """Whether the bands input's cell is not the SCF's (Å): its path may not mean the same points."""
    if source.cell is None or cell is None:
        return False
    return bool(np.abs(np.asarray(cell, dtype=float) - source.cell).max() > CELL_TOLERANCE)
