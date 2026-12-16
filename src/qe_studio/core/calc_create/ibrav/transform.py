"""From spglib's primitive cell to QE's, the check of the result and the k-points (spec 108 R2, R3).

spglib's primitive vectors ``P`` and QE's ``V = cell_vectors(ibrav, celldm)`` span the same lattice
with the same metric, but they are different *bases* of it: each QE vector is an integer combination
of spglib's, ``V = M · P`` up to a rotation, with ``M`` integer and ``det M = ±1`` (a change of basis
that keeps the cell volume). ``integer_matrix`` finds ``M`` by search, as the user's script does, and
the fractional positions follow from it: ``frac_QE = frac_spglib · M⁻¹``.

Positions in fractional coordinates do not care about the orientation of the cell, so only two
things need the rotation ``T`` that takes the input's Cartesian frame to QE's: explicit k-point lists
(their Cartesian ``k`` must turn with the crystal) and partial ``if_pos`` flags (``0 0 1`` fixes x and
y in the Cartesian frame, which the rotation changes). ``T`` is spglib's ``std_rotation_matrix``
(input frame → standardized frame) followed by the polar rotation from spglib's primitive vectors
``M · P`` to QE's ``V``.

``verify`` reads the text written back and maps every original atom onto the new structure, a rotation
and a translation apart: it tests what the user will run, not the numbers before they were formatted.

The automatic k mesh keeps its density in the Brillouin zone (points per Å⁻³ of reciprocal volume):
the new cell is ``n`` times smaller, so its zone is ``n`` times larger and needs ``n`` times the
points. An axis that had 1 point (the vacuum of a slab) keeps 1, and points are added until no more
than 5 % of the density is lost.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from itertools import product
from typing import Any

import numpy as np

from ....i18n import _
from ...qe.input_edit import InputEditor
from ...qe.lattice import Flags, StructureError, crystal_from_editor
from ...qe.pw_input import fortran_int
from ..kpath import KMesh
from .symmetry import IbravConversionError, Structure

__all__ = [
    "DENSITY_KEPT",
    "TURN_TOLERANCE",
    "TWO_PI",
    "MeshChange",
    "allowed_deviation",
    "convert_kpoints",
    "integer_matrix",
    "map_atoms",
    "mesh_change",
    "polar",
    "reciprocal",
    "rotation",
    "split_comment",
    "transfer_flags",
    "verify",
]

TWO_PI = 2.0 * math.pi
DENSITY_KEPT = 0.95  # the share of the k density a converted mesh must keep (R3.1)
TURN_TOLERANCE = 1e-6  # above this the lattice was turned (entries of the rotation matrix)
_MAX_RAISES = 1000  # points the 95 % rule may add: a guard, never reached by a real cell
_NEIGHBOURS = np.array(list(product((-1, 0, 1), repeat=3)))
_COMMENT = re.compile(r"[!#]")


def polar(matrix: np.ndarray) -> np.ndarray:
    """The rotation of the polar decomposition ``matrix = R · S`` (S symmetric): the rotation closest
    to a linear map that is a rotation up to the idealization of the cell."""
    u, __, vt = np.linalg.svd(matrix)
    return u @ vt


def integer_matrix(primitive: np.ndarray, qe: np.ndarray, nmax: int = 3) -> np.ndarray:
    """The integer ``M`` (``det M = ±1``) with ``M · primitive`` of the same metric (lengths and
    angles) and the same handedness as ``qe``: rows of each candidate are integer combinations
    ``m · P`` with the length of a QE vector, kept when the angles and the determinant match too."""
    gram = qe @ qe.T
    tol = 1e-5 * np.abs(gram).max()
    for reach in (nmax, nmax + 2):
        candidates = np.array(
            [n for n in product(range(-reach, reach + 1), repeat=3) if any(n)], dtype=float
        )
        vectors = candidates @ primitive
        lengths = np.einsum("ij,ij->i", vectors, vectors)
        rows = [candidates[np.abs(lengths - gram[i, i]) < tol] for i in range(3)]
        for m0 in rows[0]:
            for m1 in rows[1]:
                if abs((m0 @ primitive) @ (m1 @ primitive) - gram[0, 1]) > tol:
                    continue
                for m2 in rows[2]:
                    matrix = np.array([m0, m1, m2])
                    if abs(round(np.linalg.det(matrix))) != 1:
                        continue
                    mp = matrix @ primitive
                    if (
                        np.abs(mp @ mp.T - gram).max() < tol
                        and np.linalg.det(mp) * np.linalg.det(qe) > 0
                    ):
                        return matrix
    raise IbravConversionError(
        _("não encontrei a transformação entre a célula primitiva do spglib e a do QE")
    )


def rotation(
    found: Any, matrix: np.ndarray, primitive: np.ndarray, qe: np.ndarray, cell: np.ndarray
) -> np.ndarray:
    """``T``: Cartesian input frame → QE's frame. spglib's ``std_rotation_matrix`` takes the input
    to the standardized frame (where spglib's primitive cell lives); the polar part of
    ``qe · (M · P)⁻¹`` turns that onto QE's vectors (R2.3)."""
    standard = getattr(found, "std_rotation_matrix", None)
    if standard is None:  # spglib < 1.16: the polar part of std_lattice against the input cell
        conventional = cell.T @ np.linalg.inv(np.asarray(found.transformation_matrix, float))
        standard = polar(np.asarray(found.std_lattice, float).T @ np.linalg.inv(conventional))
    to_qe = polar(qe.T @ np.linalg.inv((matrix @ primitive).T))
    return to_qe @ np.asarray(standard, float)


def map_atoms(
    cell: np.ndarray,
    frac: np.ndarray,
    labels: tuple[str, ...] | list[str],
    turn: np.ndarray,
    qe: np.ndarray,
    new_frac: np.ndarray,
    new_labels: tuple[str, ...] | list[str],
) -> tuple[float, list[int]]:
    """Each original atom on an atom of the new structure, after the rotation ``turn`` and the one
    translation that puts the first atom on a new atom of its species (each candidate tried):
    ``(largest distance in Å, index of the new atom of each original one)``. Distances take the
    nearest periodic image."""
    original = (frac @ cell) @ turn.T
    new = new_frac @ qe
    inverse = np.linalg.inv(qe)
    names = np.array(new_labels)

    def nearest(delta: np.ndarray) -> np.ndarray:
        f = delta @ inverse
        f -= np.round(f)
        images = (f[:, None, :] + _NEIGHBOURS[None, :, :]) @ qe
        return np.linalg.norm(images, axis=2).min(axis=1)

    best: tuple[float, list[int] | None] = (np.inf, None)
    for start in np.where(names == labels[0])[0]:
        shift = new[start] - original[0]
        worst, found = 0.0, []
        for i, label in enumerate(labels):
            same = np.where(names == label)[0]
            if not len(same):
                break
            distance = nearest(original[i] + shift - new[same])
            k = int(np.argmin(distance))
            worst = max(worst, float(distance[k]))
            found.append(int(same[k]))
            if worst > best[0]:
                break
        else:
            if worst < best[0]:
                best = (worst, found)
    if best[1] is None:
        raise IbravConversionError(_("não consegui sobrepor as estruturas"))
    return best[0], best[1]


def transfer_flags(
    flags: tuple[Flags | None, ...], mapping: list[int], turn: np.ndarray, count: int
) -> tuple[Flags | None, ...]:
    """The ``if_pos`` of each new atom, from the original atoms that land on it. A partial flag
    (``0 0 1``) names Cartesian axes: it survives only when the lattice was not turned."""
    if not any(flag is not None for flag in flags):
        return (None,) * count
    partial = any(flag is not None and len(set(flag)) > 1 for flag in flags)
    if partial and np.abs(turn - np.eye(3)).max() > TURN_TOLERANCE:
        raise IbravConversionError(
            _(
                "há if_pos parciais (ex.: 0 0 1) e a rede foi girada: as restrições cartesianas "
                "mudariam de sentido"
            )
        )
    out: list[Flags | None] = [None] * count
    for i, k in enumerate(mapping):
        flag = (flags[i] if i < len(flags) else None) or (1, 1, 1)
        if out[k] is not None and out[k] != flag:
            raise IbravConversionError(_("átomos equivalentes têm if_pos diferentes"))
        out[k] = flag
    return tuple(out)


def allowed_deviation(symprec: float) -> float:
    """The largest distance (Å) an atom may be from where it was."""
    return max(2 * symprec, 1e-4)


def verify(
    text: str,
    structure: Structure,
    turn: np.ndarray,
    qe: np.ndarray,
    ibrav: int,
    lattice_points: int,
    symprec: float,
) -> float:
    """Read the written input back and check it is the original structure (R2.6): the lattice rebuilt
    from its ``ibrav`` and ``celldm`` by ``cell_vectors``, every original atom on a new one (a rotation
    and a translation apart), ``lattice_points`` atoms on each new site and the same volume per atom.
    Returns the largest distance (Å); raises when it passes ``allowed_deviation``."""
    editor = InputEditor.from_text(text)
    try:
        crystal = crystal_from_editor(editor)
    except StructureError as exc:
        raise IbravConversionError(_("A verificação falhou: {exc}").format(exc=exc)) from exc
    card = editor.card("ATOMIC_POSITIONS")
    nat = fortran_int(editor.get("system", "nat"))
    rows = len(card.lines) if card is not None else 0
    if fortran_int(editor.get("system", "ibrav")) != ibrav or nat != rows:
        raise IbravConversionError(
            _("A verificação falhou: ibrav, nat e ATOMIC_POSITIONS do texto gerado não conferem")
        )
    cell = np.asarray(crystal.cell, float)
    turn_read = polar(cell.T @ np.linalg.inv(qe.T)) @ turn  # the 10 written digits of celldm
    deviation, mapping = map_atoms(
        structure.cell,
        structure.frac,
        structure.labels,
        turn_read,
        cell,
        crystal.frac,
        crystal.labels,
    )
    counts = np.bincount(mapping, minlength=rows)
    per_atom = abs(np.linalg.det(structure.cell)) / len(structure.labels)
    volume = per_atom - abs(np.linalg.det(cell)) / max(rows, 1)
    if (
        np.any(counts != lattice_points)
        or deviation > allowed_deviation(symprec)
        or abs(volume) > 1e-3
    ):
        raise IbravConversionError(
            _(
                "A verificação falhou: desvio máximo {deviation} Å, átomos por sítio {counts}, "
                "diferença de volume por átomo {volume} Å³"
            ).format(
                deviation=f"{deviation:.2e}",
                counts=", ".join(str(c) for c in sorted(set(counts.tolist()))),
                volume=f"{abs(volume):.2e}",
            )
        )
    return deviation


# -- k-points -----------------------------------------------------------------------------------
def reciprocal(cell: np.ndarray) -> np.ndarray:
    return TWO_PI * np.linalg.inv(cell).T  # rows b1 b2 b3 in Å⁻¹


def _density(n: tuple[int, ...] | list[int], cell: np.ndarray) -> float:
    """k points per Å⁻³ of Brillouin zone: ``n1 n2 n3 · V / (2π)³``."""
    return float(np.prod(n)) * abs(float(np.linalg.det(cell))) / TWO_PI**3


@dataclass(frozen=True)
class MeshChange:
    """An automatic mesh carried to the new cell (R3.1): both meshes, spacings (Å⁻¹) and densities
    (points/Å⁻³), and the mesh the plain proportion gave before the 95 % rule."""

    before: KMesh | None  # None: a mesh forced over a card that was not automatic
    after: KMesh
    proportional: tuple[int, int, int]
    spacing_before: tuple[float, float, float] | None
    spacing_after: tuple[float, float, float]
    density_before: float | None
    density_after: float
    forced: bool

    @property
    def raised(self) -> bool:
        """Did the 95 % rule add points to the plain proportion?"""
        return not self.forced and self.after.n != self.proportional

    @property
    def kept(self) -> bool:
        """Does the new mesh keep at least 95 % of the old density?"""
        before = self.density_before
        return before is None or self.density_after >= DENSITY_KEPT * before * (1 - 1e-12)


def _proportional(
    n_old: tuple[int, int, int], cell: np.ndarray, qe: np.ndarray, turn: np.ndarray
) -> tuple[list[int], set[int]]:
    """The script's ``malha_k``: the same density, spread so the spacing is even on the three axes;
    an axis whose reciprocal vector lies along an old axis with 1 point keeps 1 (and is locked)."""
    old, new = reciprocal(cell), reciprocal(qe)
    lengths = np.linalg.norm(new, axis=1)
    target = np.prod(n_old) * abs(np.linalg.det(cell)) / abs(np.linalg.det(qe))
    step = (np.prod(lengths) / target) ** (1 / 3)
    n = [max(1, int(round(length / step))) for length in lengths]
    locked: set[int] = set()
    for j in range(3):
        if n_old[j] != 1:
            continue
        axis = turn @ old[j]
        for i in range(3):
            if abs(axis @ new[i]) / (np.linalg.norm(axis) * lengths[i]) > 0.999:
                n[i] = 1
                locked.add(i)
    return n, locked


def mesh_change(
    before: KMesh | None,
    cell: np.ndarray,
    qe: np.ndarray,
    turn: np.ndarray,
    forced: KMesh | None = None,
) -> MeshChange:
    """The new automatic mesh: ``forced`` as it is (R3.5), else the proportional one raised, one
    point at a time on the free axis with the largest spacing, until 95 % of the density is kept."""
    lengths = np.linalg.norm(reciprocal(qe), axis=1)
    old_lengths = np.linalg.norm(reciprocal(cell), axis=1)
    density_before = _density(before.n, cell) if before is not None else None
    spacing_before = (
        tuple(float(v) for v in old_lengths / np.array(before.n)) if before is not None else None
    )
    if forced is not None:
        proportional, after = forced.n, forced
    elif before is None or density_before is None:
        raise ValueError("an automatic mesh, or a forced one, is needed")
    else:
        n, locked = _proportional(before.n, cell, qe, turn)
        proportional = (n[0], n[1], n[2])
        free = [i for i in range(3) if i not in locked]
        for __ in range(_MAX_RAISES):
            if not free or _density(n, qe) >= DENSITY_KEPT * density_before:
                break
            widest = max(free, key=lambda i: lengths[i] / n[i])
            n[widest] += 1
        after = KMesh((n[0], n[1], n[2]), before.shift)
    spacing_after = tuple(float(v) for v in lengths / np.array(after.n))
    return MeshChange(
        before,
        after,
        proportional,
        (spacing_before[0], spacing_before[1], spacing_before[2]) if spacing_before else None,
        (spacing_after[0], spacing_after[1], spacing_after[2]),
        density_before,
        _density(after.n, qe),
        forced is not None,
    )


def convert_kpoints(
    points: np.ndarray,
    option: str,
    cell: np.ndarray,
    alat: float,
    qe: np.ndarray,
    new_alat: float,
    turn: np.ndarray,
) -> np.ndarray:
    """The same k points in the new cell (R3.4): to Cartesian (Å⁻¹) in the old frame, turned by
    ``turn``, then in the new units. ``crystal*`` are in units of the reciprocal vectors, ``tpiba*``
    of 2π/alat. Called with the cells swapped and ``turn.T`` it is its own inverse."""
    k = np.asarray(points, float).reshape(-1, 3)
    crystal = option.startswith("crystal")
    cartesian = k @ reciprocal(cell) if crystal else k * TWO_PI / alat
    cartesian = cartesian @ turn.T
    return cartesian @ qe.T / TWO_PI if crystal else cartesian * new_alat / TWO_PI


def split_comment(row: str) -> tuple[str, str]:
    """``(code, comment)`` of a card row; the comment keeps its ``!`` (or ``#``)."""
    found = _COMMENT.search(row)
    if found is None:
        return row, ""
    return row[: found.start()], row[found.start() :].strip()
