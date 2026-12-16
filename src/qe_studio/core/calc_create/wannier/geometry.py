"""The non-periodic direction of the SCF's structure: ``boltz_2d_dir`` and the BoltzWann ``kmesh``.

A slab is periodic in two lattice directions and has vacuum along the third. Two keys of the ``.win``
depend on it (the user's protocol: "ajusto para o bulk ou para a direção da superfície"):

- ``boltz_2d_dir`` (``x``, ``y``, ``z`` or ``no``) is the **Cartesian** direction along which the system
  is not periodic. BoltzWann's conductivity has no response along it, so to get the Seebeck coefficient
  it inverts only the 2×2 block of the other two Cartesian directions (``postw90/boltzwann.F90:416-450``).
  That direction is the normal of the periodic plane, ``a_j × a_k`` for the two periodic lattice
  vectors, not the third lattice vector: in the user's slab ``a3 = (-1.96, 0, 29.9)`` is tilted, but the
  plane of ``a1`` and ``a2`` is (almost) the xy plane, so the value is ``z``. A normal far from every
  Cartesian axis has no right answer: BoltzWann would invert the wrong block.
- ``kmesh`` (the mesh BoltzWann interpolates the bands on) runs along the reciprocal vectors ``b1 b2
  b3``. Along the reciprocal vector of a vacuum axis the bands do not disperse, so one point is enough
  there: ``60 60 1`` in the user's slab, ``60 60 60`` in a bulk.

A lattice axis "has vacuum" when its widest empty gap between atom centres is at least
``MIN_SURFACE_GAP`` (5 Å, the rule of the input checks, ``core/qe/lattice.py:vacuum_gaps``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ....i18n import _
from ...qe.lattice import MIN_SURFACE_GAP, Crystal, vacuum_gaps

__all__ = [
    "BOLTZ_DENSITY",
    "BULK",
    "BOLTZ_DIRECTIONS",
    "DIRECTION_DIFFERS",
    "SLAB_AS_BULK",
    "MAX_TILT",
    "NO_DIRECTION",
    "Periodicity",
    "default_boltz_kmesh",
    "direction_notes",
    "periodicity",
    "periodicity_notes",
]

NO_DIRECTION = "no"  # Wannier90's default: periodic in all three directions
BOLTZ_DIRECTIONS = (NO_DIRECTION, "x", "y", "z")
BOLTZ_DENSITY = (
    60  # points per reciprocal axis of the BoltzWann mesh (the user's 60 60 60 / 60 60 1)
)
MAX_TILT = 10.0  # degrees: above it, the normal of the periodic plane is along no Cartesian axis
CARTESIAN = "xyz"

MANY_AXES = _("O BoltzWann trata sistemas 2D: vácuo em {n} eixos")
TILTED = _(
    "A direção não periódica não está ao longo de x, y ou z: o BoltzWann inverte o bloco 2×2 errado"
)


DIRECTION_DIFFERS = _(
    "A estrutura tem vácuo ao longo de {expected}, mas boltz_2d_dir = {value}: o BoltzWann inverte o "
    "bloco 2×2 errado"
)
SLAB_AS_BULK = _(
    "A estrutura tem vácuo ao longo de {expected}, mas boltz_2d_dir = no: o BoltzWann inverte o "
    "tensor 3×3, singular na direção do vácuo"
)


@dataclass(frozen=True)
class Periodicity:
    """How the structure repeats: the lattice axes with vacuum and the direction ``boltz_2d_dir``
    names."""

    vacuum_axes: tuple[int, ...]  # lattice axes (0 = a1) whose widest empty gap is a vacuum
    axis: int | None  # the one ``boltz_2d_dir`` describes (the widest gap); None in a bulk
    direction: str  # ``no``, ``x``, ``y`` or ``z``
    tilt: float  # degrees between the normal of the periodic plane and that Cartesian axis


BULK = Periodicity((), None, NO_DIRECTION, 0.0)


def periodicity(crystal: Crystal) -> Periodicity:
    """The vacuum axes of ``crystal`` and the Cartesian direction most aligned with the normal of the
    plane of the other two lattice vectors. With vacuum on several axes (a wire, a molecule in a box),
    the widest gap is the one described (``periodicity_notes`` warns)."""
    gaps = vacuum_gaps(crystal.cell, crystal.frac)
    vacuum = tuple(axis for axis, gap in enumerate(gaps) if gap >= MIN_SURFACE_GAP)
    if not vacuum:
        return BULK
    axis = max(vacuum, key=lambda index: gaps[index])
    cell = np.asarray(crystal.cell, dtype=float)
    normal = np.cross(cell[(axis + 1) % 3], cell[(axis + 2) % 3])
    component = int(np.argmax(np.abs(normal)))
    cosine = abs(float(normal[component])) / float(np.linalg.norm(normal))
    tilt = math.degrees(math.acos(min(cosine, 1.0)))
    return Periodicity(vacuum, axis, CARTESIAN[component], tilt)


def default_boltz_kmesh(found: Periodicity) -> str:
    """The BoltzWann ``kmesh``: 60 points per reciprocal axis, 1 on each axis with vacuum."""
    return " ".join("1" if axis in found.vacuum_axes else str(BOLTZ_DENSITY) for axis in range(3))


def direction_notes(found: Periodicity, value: str) -> list[str]:
    """Why ``boltz_2d_dir = value`` does not match the structure: a slab (vacuum on one axis, the
    normal of its plane along a Cartesian axis) with another direction, or with ``no``. A bulk
    structure, or a slab with no Cartesian normal (``periodicity_notes`` says so), has none."""
    if found.axis is None or len(found.vacuum_axes) != 1 or found.tilt > MAX_TILT:
        return []
    if value == found.direction:
        return []
    text = SLAB_AS_BULK if value == NO_DIRECTION else DIRECTION_DIFFERS
    return [text.format(expected=found.direction, value=value)]


def periodicity_notes(found: Periodicity) -> list[str]:
    """Why the structure does not fit BoltzWann's 2D treatment: vacuum on more than one axis, or a
    periodic plane whose normal is more than ``MAX_TILT`` away from x, y and z."""
    notes = []
    if len(found.vacuum_axes) > 1:
        notes.append(MANY_AXES.format(n=len(found.vacuum_axes)))
    if found.axis is not None and found.tilt > MAX_TILT:
        notes.append(TILTED)
    return notes
