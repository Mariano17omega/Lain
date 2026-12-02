"""The Wannier90 bands against the DFT ones along the whole path (spec 121). The user's script only
compared them at the high-symmetry points (``transport.py:spurious_states``), so a state off those
points went unseen.

At every k of the DFT path (bands.x), the Wannier90 states of the nearest k of its own path (a denser
one) are compared with the DFT states:

- a Wannier90 state in ``search`` with no DFT state within ``tol`` has no DFT partner: a spurious
  state, such as a band the projections put in a DFT gap. Only within the energies the DFT run has
  bands for at that k: above its last band (a bands.x run with fewer bands) nothing can be said;
- a DFT state inside the frozen window with no Wannier90 state within ``tol`` is not reproduced.
  Inside that window disentanglement keeps the DFT states as they are, so a missing one is an error.
  The ``tol`` next to each edge of the window is left out: a state there may be on either side.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

__all__ = ["PathMismatch", "path_mismatches"]

Point = tuple[float, float]  # (x on the DFT path, E − E_F)


@dataclass(frozen=True)
class PathMismatch:
    w90: tuple[Point, ...] = ()  # Wannier90 states with no DFT partner
    dft: tuple[Point, ...] = ()  # frozen DFT states with no Wannier90 partner


def _far(values: np.ndarray, reference: np.ndarray, tol: float) -> np.ndarray:
    """The ``values`` with no ``reference`` within ``tol`` (all of them without a reference)."""
    if not values.size or not reference.size:
        return values
    distance = np.abs(values[:, None] - reference[None, :]).min(axis=1)
    return values[distance > tol]


def path_mismatches(
    x_w90: np.ndarray,
    w90: np.ndarray,
    x_dft: np.ndarray,
    dft: np.ndarray,
    frozen: tuple[float, float] | None,
    search: tuple[float, float],
    tol: float,
) -> PathMismatch:
    """Compare ``w90`` (``(n_wann, nk_w)`` along ``x_w90``) with ``dft`` (``(nbnd, nk_d)`` along
    ``x_dft``), both E − E_F and both x in the same unit, at every k of the DFT path."""
    x_w90 = np.asarray(x_w90, dtype=float)
    x_dft = np.asarray(x_dft, dtype=float)
    w90 = np.asarray(w90, dtype=float)
    dft = np.asarray(dft, dtype=float)
    if not x_w90.size or not x_dft.size or w90.shape[1] != x_w90.size:
        return PathMismatch()
    if dft.shape[1] != x_dft.size:
        return PathMismatch()
    nearest = np.abs(x_w90[None, :] - x_dft[:, None]).argmin(axis=1)
    w90_marks: list[Point] = []
    dft_marks: list[Point] = []
    for k, j in enumerate(nearest):
        x = float(x_dft[k])
        ed, ew = dft[:, k], w90[:, j]
        lo, hi = max(search[0], float(ed.min()) - tol), min(search[1], float(ed.max()) + tol)
        shown = ew[(ew > lo) & (ew < hi)]
        w90_marks += [(x, float(e)) for e in _far(shown, ed, tol)]
        if frozen is not None:
            inside = ed[(ed > frozen[0] + tol) & (ed < frozen[1] - tol)]
            dft_marks += [(x, float(e)) for e in _far(inside, ew, tol)]
    return PathMismatch(tuple(w90_marks), tuple(dft_marks))
