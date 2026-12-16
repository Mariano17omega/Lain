"""The keys of the input that name the axes or the origin of the old cell.

The conversion may pick other cell vectors, turn the crystal and move the origin. ``verify`` compares
only the structures, so a key that points at the old cell would be carried over and mean something
else. ``check_frame`` looks at what each one needs to keep its meaning:

- ``tefield`` (``edir``, ``emaxpos``, ``eopreg``) and ``gate`` (``zgate``, ``block_1``, ``block_2``,
  always along the third axis) are fractions along one reciprocal vector: that vector, and every
  atom's fraction along it, must be the same, or the ramp may cross the atoms. Refused otherwise.
- ``lelfield`` (``gdir``, ``efield_cart``) needs the same cell vectors. Refused otherwise.
- ``cell_dofree`` with a value that names axes: a note, since an input may carry it without using it.
- ``angle1``/``angle2`` with ``lspinorb`` are directions in the Cartesian frame: a note when the
  crystal was turned. Without spin-orbit the energy does not depend on them.

The rotation found by the conversion may be a symmetry of the crystal, which then did not turn at all:
when the new crystal is the old one merely moved, the check goes on without the rotation.
"""

from __future__ import annotations

import numpy as np

from ....i18n import _
from ...qe.input_edit import InputEditor, unquote
from ...qe.pw_input import fortran_int
from ..edits import is_true
from .symmetry import IbravConversionError, Structure
from .transform import TURN_TOLERANCE, TWO_PI, map_atoms, reciprocal

__all__ = ["check_frame"]

DEFAULT_EDIR = 1  # QE:Modules/read_namelists.f90:251
GATE_AXIS = 3  # the gate lies along the third vector (QE:PW/src/add_gatefield.f90)
FREE_OF_AXES = ("", "all", "default", "ibrav", "volume", "shape")  # cell_dofree naming no axis


def _same_heights(
    axis: int,
    structure: Structure,
    turn: np.ndarray,
    qe: np.ndarray,
    new_frac: np.ndarray,
    mapping: list[int],
    tolerance: float,
) -> bool:
    """Whether a fraction along ``axis`` (0, 1 or 2) means the same plane of the crystal in both
    cells: the same reciprocal vector, once turned, and every atom at the fraction it had."""
    old, new = turn @ reciprocal(structure.cell)[axis], reciprocal(qe)[axis]
    size = float(np.linalg.norm(new))
    spacing = TWO_PI / size  # Å, the height of the cell along the axis
    if float(np.linalg.norm(old - new)) / size * spacing > tolerance:
        return False
    moved = new_frac[mapping, axis] - structure.frac[:, axis]
    return float(np.abs(moved - np.round(moved)).max()) * spacing <= tolerance


def _unneeded_turn(
    structure: Structure,
    qe: np.ndarray,
    new_frac: np.ndarray,
    labels: list[str],
    tolerance: float,
) -> list[int] | None:
    """Where each atom went when the new crystal is the old one, only translated; None when it had to
    be turned."""
    same = np.eye(3)
    back = np.linalg.inv(qe)
    if np.abs((combined := structure.cell @ back) - np.round(combined)).max() > 1e-3:
        return None  # another lattice in this frame: the atoms cannot all fall in place
    deviation, mapping = map_atoms(
        structure.cell, structure.frac, structure.labels, same, qe, new_frac, labels
    )
    return mapping if deviation <= tolerance else None


def check_frame(
    editor: InputEditor,
    structure: Structure,
    turn: np.ndarray,
    qe: np.ndarray,
    new_frac: np.ndarray,
    labels: list[str],
    mapping: list[int],
    tolerance: float,
) -> list[str]:
    """Raise for a field the new cell would misplace; the notes of what the user must check.
    ``new_frac``, ``labels`` and ``mapping``: the new atoms and where each original one went;
    ``tolerance`` in Å."""
    if np.abs(turn - np.eye(3)).max() > TURN_TOLERANCE:
        unturned = _unneeded_turn(structure, qe, new_frac, labels, tolerance)
        if unturned is not None:
            turn, mapping = np.eye(3), unturned

    def same_heights(axis: int) -> bool:
        return _same_heights(axis - 1, structure, turn, qe, new_frac, mapping, tolerance)

    if is_true(editor.get("control", "tefield")):
        written = editor.get("system", "edir")
        edir = DEFAULT_EDIR if written is None else fortran_int(written)
        if edir not in (1, 2, 3):
            raise IbravConversionError(_("edir deve ser 1, 2 ou 3"))
        if not same_heights(edir):
            raise IbravConversionError(
                _(
                    "o input usa tefield e a conversão muda o eixo ou a origem da célula: edir e "
                    "emaxpos apontariam para outro lugar. Converta sem o campo e ligue-o de novo "
                    "na célula nova"
                )
            )
    if is_true(editor.get("control", "gate")) and not same_heights(GATE_AXIS):
        raise IbravConversionError(
            _(
                "o input usa gate e a conversão muda o eixo ou a origem da célula: zgate apontaria "
                "para outro lugar. Converta à mão"
            )
        )
    same_cell = float(np.abs(structure.cell - qe).max()) <= tolerance
    if is_true(editor.get("control", "lelfield")) and not same_cell:
        raise IbravConversionError(
            _("o input usa lelfield e a conversão muda os eixos da célula: converta à mão")
        )

    notes = []
    dofree = unquote(editor.get("cell", "cell_dofree") or "").strip()
    if dofree not in FREE_OF_AXES and not same_cell:
        notes.append(
            _(
                "cell_dofree = '{value}' copiado, mas os eixos da célula mudaram: confira se ainda "
                "libera as direções certas"
            ).format(value=dofree)
        )
    angles = any(key.startswith(("angle1(", "angle2(")) for key in editor.keys("system"))
    turned = float(np.abs(turn - np.eye(3)).max()) > TURN_TOLERANCE
    if angles and turned and is_true(editor.get("system", "lspinorb")):
        notes.append(
            _(
                "angle1/angle2 copiados, mas o cristal foi girado: com lspinorb a direção dos "
                "momentos em relação à rede mudou; recalcule os ângulos"
            )
        )
    return notes
