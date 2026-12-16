"""The sums of a convergence test, without files or figures: the order of the meshes, the step of the
energy from one point to the next and the point from which every step is small enough."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np

# Of ``K_POINTS automatic``: n1 n2 n3 and the shifts s1 s2 s3.
Mesh = tuple[int, int, int, int, int, int]

# Ry. pw.x prints 8 decimals: past these a difference is binary noise, which would decide whether a
# step equal to the tolerance passes.
DECIMALS = 10


def mesh_order(mesh: Mesh) -> tuple[int, ...]:
    """The sort key of a mesh: n1·n2·n3, then n1, n2, n3 and the shifts."""
    return (mesh[0] * mesh[1] * mesh[2], *mesh)


def mesh_labels(meshes: Iterable[Mesh]) -> list[str]:
    """``5 3 2``, or ``5 3 2 1 1 1`` for all of them when one has a shift."""
    meshes = list(meshes)
    shown = 6 if any(any(mesh[3:]) for mesh in meshes) else 3
    return [" ".join(str(n) for n in mesh[:shown]) for mesh in meshes]


def steps(energies: Sequence[float]) -> list[float]:
    """E_i − E_(i−1), from the second point on."""
    return [round(b - a, DECIMALS) for a, b in zip(energies, energies[1:], strict=False)]


def converged_index(deltas: Sequence[float], tolerance: float) -> int | None:
    """The first point after which every step is within ``tolerance``; None when the last step is not
    (or there is none: a point with nothing after it shows no convergence). ``deltas[i]`` leads from
    point ``i`` to point ``i + 1``."""
    index = None
    for i in range(len(deltas) - 1, -1, -1):
        if abs(deltas[i]) > tolerance:
            break
        index = i
    return index


def plain_number(value: float) -> str:
    """``value`` written out, with a decimal point: ``0.00001``, never ``1e-05``."""
    return np.format_float_positional(value, trim="-")
