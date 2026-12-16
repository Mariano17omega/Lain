"""The values the ``.win`` template writes, formatted as the user's own ``.win`` has them.

The template (``resources/templates/qe/wannier90/seed.win.j2``) is the user's file with a variable in each
key their protocol sets. Everything here only formats; the physics is in ``windows`` and ``geometry``.

- ``unit_cell_cart`` and ``atoms_cart`` are in ``Ang``, whatever units the SCF used (``crystal``,
  ``bohr``, ``alat``, ``angstrom``): Lain's ``Crystal`` keeps the cell as pw.x builds it (``latgen``
  included) in Å, and the atoms as fractions of it. pw2wannier90.x compares the cell Wannier90 wrote in
  the ``.nnkp`` with pw.x's own to 1e-6 in units of ``alat`` ("Direct lattice mismatch",
  ``QE:PP/src/pw2wannier90.f90:1731-1735``), so the 9 and 10 decimals written here leave room to spare.
- ``kpoint_path`` writes each segment of the band path as ``A ax ay az    B bx by bz``, as the user's
  file does (``G   0.0  0.0  0.0    Z   0.0  0.5  0.0``).
- ``kpoints`` is the ``kmesh.pl`` list without weights (``kmesh.kmesh_wannier``), the same points as the
  NSCF.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from ....i18n import _
from ...qe.lattice import Crystal
from ..kpath import KMesh, KPath
from .kmesh import kmesh_wannier
from .windows import FROZ_MAX, FROZ_MIN, MU_MAX, MU_MIN, WIN_MAX, WIN_MIN, Windows

__all__ = [
    "UNLABELLED",
    "atom_rows",
    "cell_rows",
    "energy_notes",
    "energy_text",
    "parse_boltz_kmesh",
    "path_rows",
    "unlabelled_points",
    "win_values",
]

UNLABELLED = _("Ponto {n} do caminho sem rótulo: o kpoint_path do .win o chama de K{n}")


def _clean(value: float, decimals: int) -> float:
    """``value`` without the ``-0`` a rounding to ``decimals`` would print."""
    return round(float(value), decimals) + 0.0


def cell_rows(crystal: Crystal) -> list[str]:
    """The rows a1, a2, a3 of ``unit_cell_cart`` in Å, ``%14.9f`` each (the user's format)."""
    return ["".join(f"{_clean(v, 9):14.9f}" for v in row) for row in np.asarray(crystal.cell)]


def atom_rows(crystal: Crystal) -> list[str]:
    """The rows of ``atoms_cart`` in Å: the ``ATOMIC_POSITIONS`` label as ``%-6s``, then the Cartesian
    position (the fractions times the cell) as ``%20.10f`` each (the user's format)."""
    cartesian = np.asarray(crystal.frac, dtype=float) @ np.asarray(crystal.cell, dtype=float)
    return [
        f"{label:<6}" + "".join(f"{_clean(v, 10):20.10f}" for v in position)
        for label, position in zip(crystal.labels, cartesian, strict=True)
    ]


def _coordinate(value: float) -> str:
    """A fractional coordinate as short as it can be, with up to 8 decimals and at least one: ``0.5``,
    ``-0.5``, ``0.0``, ``0.33333333``."""
    text = f"{float(value):.8f}".rstrip("0")
    if text.endswith("."):
        text += "0"
    return "0.0" if float(text) == 0 else text


def _label(path: KPath, index: int) -> str:
    """The label of point ``index``: as typed (inner spaces become ``_``, since the ``.win`` row is split
    on blanks), or ``K<n>`` when it has none."""
    label = "_".join(path.points[index].label.split())
    return label or f"K{index + 1}"


def _point(path: KPath, index: int) -> str:
    coordinates = "".join(f" {_coordinate(v):>4}" for v in path.points[index].frac)
    return f"{_label(path, index):<2}{coordinates}"


def path_rows(path: KPath | None) -> list[str]:
    """The rows of ``kpoint_path``: one per segment ``i → i+1`` of the band path. A point of weight 1
    (the last, and the one before a jump ``X|U``) starts no segment, so a jump is not drawn."""
    if path is None:
        return []
    weights = path.weights()
    return [
        f"{_point(path, i)}    {_point(path, i + 1)}"
        for i in range(len(path.points) - 1)
        if weights[i] > 1
    ]


def unlabelled_points(path: KPath | None) -> list[int]:
    """The 1-based positions of the points with no label (the ``.win`` calls them ``K<n>``)."""
    if path is None:
        return []
    return [i + 1 for i, point in enumerate(path.points) if not point.label.strip()]


def energy_text(value: float | None) -> str:
    """An energy as the ``.win`` writes it: 3 decimals (``-2.033``) unless typed with more; "" when
    unknown (the plan has an error then)."""
    if value is None:
        return ""
    if abs(value * 1000 - round(value * 1000)) < 1e-6:
        return f"{value + 0.0:.3f}"
    return f"{value:.10f}".rstrip("0")


def energy_notes(rules: Mapping[str, str]) -> dict[str, str]:
    """The end-of-line comments of the energy lines: the rule of each value computed (nothing for a
    typed one). As in the user's file, the outer and frozen windows comment only their ``_max`` line,
    which then carries the rules of both ends (``max / min``); when only the ``_min`` end was computed,
    its own line carries the rule, so a comment never sits on the line of a typed value."""

    def note(spaces: str, *keys: str) -> str:
        texts = [rules[key] for key in keys if key in rules]
        return f"{spaces}! {' / '.join(texts)}" if texts else ""

    def window(high: str, low: str) -> tuple[str, str]:
        """The comments of a pair of lines: both rules on the ``_max`` line unless only the ``_min``
        was computed."""
        if low in rules and high not in rules:
            return "", note("  ", low)
        return note("  ", high, low), ""

    win_max_note, win_min_note = window(WIN_MAX, WIN_MIN)
    froz_max_note, froz_min_note = window(FROZ_MAX, FROZ_MIN)
    return {
        "mu_min_note": note("   ", MU_MIN),
        "mu_max_note": note("   ", MU_MAX),
        "win_max_note": win_max_note,
        "win_min_note": win_min_note,
        "froz_max_note": froz_max_note,
        "froz_min_note": froz_min_note,
    }


def parse_boltz_kmesh(text: str | None) -> str | None:
    """BoltzWann's ``kmesh`` as the ``.win`` takes it, 1 or 3 positive integers (``60`` means ``60 60
    60``), normalized (``60 60 1``); None when it is not one."""
    tokens = (text or "").split()
    if len(tokens) not in (1, 3):
        return None
    try:
        numbers = [int(token) for token in tokens]
    except ValueError:
        return None
    return " ".join(str(n) for n in numbers) if min(numbers) > 0 else None


def win_values(
    *,
    boltz_2d_dir: str,
    boltz_kmesh: str,
    found: Windows,
    num_bands: int | None,
    num_wann: int | None,
    crystal: Crystal | None,
    path: KPath | None,
    mesh: KMesh | None,
) -> dict[str, Any]:
    """Every variable of the ``.win`` template. An unknown value is written empty (the plan already has
    an error for it): the preview still shows the whole file."""

    def number(value: int | None) -> str:
        return "" if value is None else str(value)

    return {
        "boltz_2d_dir": boltz_2d_dir,
        "kmesh": boltz_kmesh,
        "mu_min": energy_text(found.mu_min),
        "mu_max": energy_text(found.mu_max),
        "win_max": energy_text(found.win_max),
        "win_min": energy_text(found.win_min),
        "froz_max": energy_text(found.froz_max),
        "froz_min": energy_text(found.froz_min),
        **energy_notes(found.rules),
        "num_bands": number(num_bands),
        "num_wann": number(num_wann),
        "cell_rows": cell_rows(crystal) if crystal is not None else [],
        "atom_rows": atom_rows(crystal) if crystal is not None else [],
        "path_rows": path_rows(path),
        "mp_grid": " ".join(str(n) for n in mesh.n) if mesh is not None else "",
        "kpoint_rows": kmesh_wannier(mesh) if mesh is not None else [],
        # SCDM's line in place of the ``random`` block (spec 126): the plan sets it with its choice.
        "auto_projections": False,
        # The lines after ``random`` (spec 142, ``orbitals.py``): the plan sets them with its choice.
        "projection_lines": [],
    }
