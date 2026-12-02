"""The explicit k-point lists of a Wannier90 run: a port of Wannier90's ``utility/kmesh.pl``.

Wannier90 needs every k-point of the full Monkhorst-Pack mesh, with no symmetry reduction, both in the
NSCF (``K_POINTS crystal``, with weights) and in the ``kpoints`` block of the ``.win`` (without them).
pw2wannier90.x stops when the two lists differ in count ("Wrong number of k-points") or in a point by
more than 1e-6 ("problems with k-points"; ``QE:PP/src/pw2wannier90.f90:1777-1793``, QE 7.3, which reads
the ``.nnkp`` Wannier90 made of the ``.win``), so both lists come from the same loop, exactly as
``kmesh.pl`` writes them:

- the points are ``(x/n1, y/n2, z/n3)`` for ``x < n1``, ``y < n2``, ``z < n3``, with ``z`` the innermost
  loop and ``x`` the outermost;
- each coordinate is ``%12.8f``; the QE list adds the weight ``1/(n1 n2 n3)`` as ``%14.6e``.

The mesh's shift is not used: ``kmesh.pl`` always makes a Γ-centred mesh (the type warns when the SCF's
mesh is shifted).
"""

from __future__ import annotations

from collections.abc import Iterator

from ..kpath import KMesh

__all__ = ["kmesh_qe", "kmesh_wannier", "qe_card"]


def _points(mesh: KMesh) -> Iterator[tuple[float, float, float]]:
    """The fractional points in ``kmesh.pl``'s order (x outermost, z innermost)."""
    n1, n2, n3 = mesh.n
    for x in range(n1):
        for y in range(n2):
            for z in range(n3):
                yield x / n1, y / n2, z / n3


def kmesh_wannier(mesh: KMesh) -> list[str]:
    """The rows of the ``.win``'s ``kpoints`` block (``kmesh.pl n1 n2 n3 wannier``)."""
    return [f"{x:12.8f}{y:12.8f}{z:12.8f}" for x, y, z in _points(mesh)]


def kmesh_qe(mesh: KMesh) -> list[str]:
    """The rows of the NSCF's ``K_POINTS crystal`` card (``kmesh.pl n1 n2 n3``): each point and its
    weight ``1/N``, which pw.x normalizes anyway."""
    weight = 1 / mesh.count
    return [f"{x:12.8f}{y:12.8f}{z:12.8f}{weight:14.6e}" for x, y, z in _points(mesh)]


def qe_card(mesh: KMesh) -> tuple[str, list[str]]:
    """Option and body of the NSCF's ``K_POINTS`` card: ``crystal``, the count, then the points."""
    return "crystal", [str(mesh.count), *kmesh_qe(mesh)]
