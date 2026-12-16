"""Is the converted text the same structure (spec 144 R4)? Nothing is written when it is not.

Two readings of the converted text against the original: the app's own, and ASE's for an input with
``ibrav = 0``, the only kind it reads. ASE is a second opinion: where it cannot read the text (it
takes neither an ``alat`` cell with ``A`` nor ``alat`` positions without ``celldm(1)``) only the
app's counts, and the window says so.
"""

from __future__ import annotations

import io
import logging
import re
import warnings
from pathlib import Path

import numpy as np

from ....i18n import _
from ...qe.input_edit import InputEditor
from ...qe.lattice import Crystal, StructureError, crystal_from_editor, position_flags
from ..ibrav import convert_to_ibrav
from .source import ConvertError, pw_unit, source_of
from .units import K_CARDS

log = logging.getLogger(__name__)

__all__ = ["LIMIT", "check_ibrav", "check_units", "deviation"]

LIMIT = 1e-6  # Å, and Å⁻¹ for the k points
# ASE's Bohr is 5e-9 smaller than QE's (CODATA 2014): what that moves grows with the distance.
ASE_RELATIVE = 1e-8
_ALAT_VALUE = re.compile(r"alat\s*=", re.I)  # ASE reads the value there, pw.x only the word


def _largest(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b, axis=1).max())


def deviation(a: Crystal, b: Crystal) -> float:
    """The largest move of a cell vector or an atom (Å); infinite when the atoms are not the same."""
    if a.labels != b.labels:
        return float("inf")
    return max(_largest(a.cell, b.cell), _largest(a.frac @ a.cell, b.frac @ b.cell))


def _failed(distance: float) -> ConvertError:
    text = _("A verificação falhou: desvio máximo {d} Å")
    return ConvertError(text.format(d=f"{distance:.2e}"))


def _read(text: str) -> tuple[Crystal, int]:
    """The structure of ``text`` and its ``ibrav``, read with the refusals of ``source_of``: it must not
    say one thing to the app and another to pw.x."""
    source = source_of(Path("input.in"), text.encode("utf-8"))
    if source.crystal is None:
        raise ConvertError(_("A verificação falhou: {exc}").format(exc=source.problem))
    return source.crystal, source.ibrav


def _kpoints(text: str, crystal: Crystal) -> list[tuple[str, np.ndarray | tuple[str, ...]]]:
    """The k-point cards: Cartesian points (Å⁻¹) of one in 2π/alat, the rows as written of another."""
    editor, lines, found = InputEditor.from_text(text), text.split("\n"), []
    for name in K_CARDS:
        card = editor.card(name)
        if card is None:
            continue
        unit = pw_unit(name, lines[card.line - 1])
        rows: np.ndarray | tuple[str, ...] = card.lines
        if unit in ("tpiba", ""):
            try:
                count = int(card.lines[0].split()[0])  # pw.x reads no row past it
                points = [[float(v) for v in row.split()[:3]] for row in card.lines[1 : count + 1]]
                rows = np.array(points, float).reshape(-1, 3) * 2 * np.pi / crystal.alat
            except (ValueError, IndexError):
                pass  # no count, points by name, or a row pw.x does not read: compared as written
        found.append((f"{name} {unit}", rows))
    return found


def _same_kpoints(a: list, b: list) -> bool:
    if [name for name, __ in a] != [name for name, __ in b]:
        return False
    for (__, one), (__, two) in zip(a, b, strict=True):
        if isinstance(one, np.ndarray) and isinstance(two, np.ndarray):
            if one.shape != two.shape or (len(one) and np.abs(one - two).max() > LIMIT):
                return False
        elif isinstance(one, np.ndarray) or isinstance(two, np.ndarray) or one != two:
            return False
    return True


def _ase_deviation(original: Crystal, text: str) -> float | None:
    """The deviation of ``text`` as ASE reads it, from ``original`` as the app read it; None when ASE
    cannot read it."""
    card = InputEditor.from_text(text).card("CELL_PARAMETERS")
    if card is None or _ALAT_VALUE.search(text.split("\n")[card.line - 1]):
        return None
    from ase.io.espresso import read_espresso_in  # slow to import

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            atoms = read_espresso_in(io.StringIO(text))
        cell, positions = np.asarray(atoms.cell.array), np.asarray(atoms.positions)  # type: ignore[union-attr]
    except Exception as exc:  # noqa: BLE001 - ASE raises whatever its parser meets
        log.debug("file: ASE cannot read the converted input: %s", exc)
        return None
    if len(positions) != len(original.labels):
        return float("inf")
    return max(_largest(original.cell, cell), _largest(original.frac @ original.cell, positions))


def check_units(original: str, converted: str) -> bool:
    """Raise ``ConvertError`` when ``converted`` is not the structure and the k points of
    ``original``; whether ASE read it too and agreed."""
    (before, ibrav), (after, __) = _read(original), _read(converted)
    distance = deviation(before, after)
    if not distance <= LIMIT:
        raise _failed(distance)
    flags = [position_flags(InputEditor.from_text(text)) for text in (original, converted)]
    if flags[0] != flags[1]:
        raise ConvertError(_("A verificação falhou: os if_pos dos átomos mudaram"))
    if not _same_kpoints(_kpoints(original, before), _kpoints(converted, after)):
        raise ConvertError(_("A verificação falhou: os pontos k mudaram"))
    size = max(np.abs(before.cell).max(), np.abs(before.frac @ before.cell).max())
    second = _ase_deviation(before, converted) if ibrav == 0 else None
    if second is not None and not second <= LIMIT + ASE_RELATIVE * size:
        raise _failed(second)
    return second is not None


def check_ibrav(original: str, converted: str, symprec: float) -> None:
    """Raise when ``converted`` is not the structure spec 108 makes of ``original`` and checks against it
    (``ibrav.transform.verify``: spglib moves the atoms to their symmetric places within ``symprec``,
    so the limit between the two is its own, not ``LIMIT``)."""
    expected = convert_to_ibrav(original, symprec).text
    if converted == expected:
        return
    try:
        crystals = [crystal_from_editor(InputEditor.from_text(t)) for t in (expected, converted)]
    except StructureError as exc:
        raise ConvertError(_("A verificação falhou: {exc}").format(exc=exc)) from exc
    distance = deviation(*crystals)
    if not distance <= LIMIT:
        raise _failed(distance)
