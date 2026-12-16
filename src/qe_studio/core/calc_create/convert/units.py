"""The cell and the positions of a pw.x input in other units, the same structure (spec 144 R2).

Only the three numbers of each row change, where they stand: labels, ``if_pos``, comments and every
other card stay as written. With ``ibrav = 0`` the unit of the cell decides alat too, as in pw.x
(``QE:Modules/cell_base.f90:cell_base_init``):

- ``alat`` takes ``celldm(1)``, else ``A``; without either ``celldm(1) = |v1|`` is written;
- ``bohr`` and ``angstrom`` make alat ``|v1|``, and ``celldm(1)`` or ``A`` beside them stops pw.x
  ("lattice parameter specified twice"), so both go.

When alat changes, what is still measured in it (positions in ``alat``, k points in ``2π/alat``) is
rescaled to the same places.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ....i18n import _
from ...qe.input_edit import InputEditor
from ...qe.lattice import BOHR_ANGSTROM
from ...qe.pw_input import fortran_float, fortran_int
from .source import ConvertError, Source, lattice_parameter, pw_unit

__all__ = ["CELL_UNITS", "POSITION_UNITS", "UnitsText", "convert_units"]

CELL_UNITS = ("angstrom", "bohr", "alat")
POSITION_UNITS = ("angstrom", "bohr", "alat", "crystal")
K_CARDS = ("K_POINTS", "ADDITIONAL_K_POINTS")
DECIMALS = 12  # R2 asks for 10 at least: 12 bring a round trip back within 1e-8 Å
SAME_ALAT = 1e-10  # relative: below it the two alat are the same number, rounded


@dataclass(frozen=True)
class UnitsText:
    text: str
    notes: tuple[str, ...] = ()


def _code_end(row: str) -> int:
    """Where the comment of a card row starts."""
    return min((at for at in (row.find("!"), row.find("#")) if at >= 0), default=len(row))


def _split(row: str, skip: int) -> tuple[str, list[float], str] | None:
    """``(before, three numbers, after)`` of a card row whose numbers come after ``skip`` words; None
    when they are not plain numbers (pw.x would also evaluate ``1/3``)."""
    end, at, spans = _code_end(row), 0, []
    for word in row[:end].split()[: skip + 3]:
        start = row.index(word, at)
        at = start + len(word)
        spans.append((start, at))
    if len(spans) < skip + 3:
        return None
    values = [fortran_float(row[a:b]) for a, b in spans[skip:]]
    if any(value is None for value in values):
        return None
    return row[: spans[skip][0]], [float(v) for v in values if v is not None], row[spans[-1][1] :]


def _text(value: float) -> str:
    return f"{round(value, DECIMALS) + 0.0:.{DECIMALS}f}"  # + 0.0: no "-0.000"


class _Rows:
    """The numbers of a card, read once and written back aligned."""

    def __init__(self, card: str, rows: list[str], skip: int, only: int | None = None):
        self.rows, self.first, self.parts = rows, 0, []
        for row in rows[:only]:
            part = _split(row, skip)
            if part is None:
                raise ConvertError(
                    _("linha de {card} ilegível: {row}").format(card=card, row=row.strip())
                )
            self.parts.append(part)

    @property
    def values(self) -> np.ndarray:
        return np.array([numbers for __, numbers, __ in self.parts], float).reshape(-1, 3)

    def written(self, values: np.ndarray) -> list[str]:
        """The rows with ``values``: labels and columns aligned, what follows them as it was."""
        heads = [head.rstrip() for head, __, __ in self.parts]
        pad = max(map(len, heads), default=0)
        texts = [[_text(v) for v in row] for row in values]
        width = max((len(t) for row in texts for t in row), default=0)
        new = [
            "  ".join([head.ljust(pad), *(t.rjust(width) for t in row)]) + after
            for head, row, (__, __, after) in zip(heads, texts, self.parts, strict=True)
        ]
        return new + self.rows[len(new) :]  # rows pw.x does not read


def _rescale_kpoints(editor: InputEditor, name: str, header: str, factor: float) -> bool:
    """Multiply the points of a card in units of 2π/alat by ``factor``; False for another card."""
    rows = editor.card_rows(name)
    if not rows or pw_unit(name, header) not in ("tpiba", ""):
        return False
    count = fortran_int(rows[0][: _code_end(rows[0])].split()[0])
    if count is None or count < 1 or len(rows) < count + 1:
        raise ConvertError(_("{card} incompleto").format(card=name))
    points = _Rows(name, rows[1 : count + 1], 0)
    card = editor.card(name)
    option = card.option if card is not None else ""
    body = [rows[0], *points.written(points.values * factor), *rows[count + 1 :]]
    editor.rewrite_card(name, option, body)
    return True


def _set_alat(editor: InputEditor, cell_unit: str, length: float) -> tuple[float, list[str]]:
    """What ``&SYSTEM`` needs for a cell written in ``cell_unit``, its first vector ``length`` long
    (Bohr): the alat pw.x will use (Bohr) and the notes."""
    key = lattice_parameter(editor)
    if cell_unit == "alat":
        if key is None:
            editor.set("system", "celldm(1)", _text(length))
            note = _("celldm(1) = {value} escrito: o comprimento do primeiro vetor, em Bohr")
            return float(_text(length)), [note.format(value=_text(length))]
        value = fortran_float(editor.get("system", key) or "") or 0.0
        return value if key == "celldm(1)" else value / BOHR_ANGSTROM, []
    removed = [name for name in ("celldm(1)", "a") if editor.remove("system", name)]
    if not removed:
        return length, []
    note = _(
        "{key} removido: com CELL_PARAMETERS {unit} o pw.x pararia em 'lattice parameter specified twice'"
    )
    key = "A" if removed[0] == "a" else removed[0]  # never both: ``source`` refuses them together
    return length, [note.format(key=key, unit=cell_unit)]


def _own_line_comments(text: str, units: dict[str, str]) -> tuple[str, list[str]]:
    """Move a header's comment to a ``!`` line above it when pw.x would read its unit there instead
    of the one written (``units``: card → unit). Between cards pw.x skips a line that starts with ``!``."""
    editor = InputEditor.from_text(text)
    lines, notes = text.split("\n"), []
    found = [(card.line - 1, name) for name in units if (card := editor.card(name)) is not None]
    for index, name in sorted(found, reverse=True):
        line = lines[index]
        if pw_unit(name, line) == units[name]:
            continue
        cr = "\r" if line.endswith("\r") else ""
        code, comment = line[: _code_end(line)], line[_code_end(line) :].strip().lstrip("!# ")
        lines[index : index + 1] = [f"! {comment}{cr}", code.rstrip() + cr]
        notes.append(
            _(
                "O comentário da linha de {card} foi para a linha de cima: o pw.x leria a unidade citada nele"
            ).format(card=name)
        )
    return "\n".join(lines), notes


def _alat_notes(old: float, new: float, rescaled: list[str]) -> list[str]:
    change = {"old": f"{old:.10g}", "new": f"{new:.10g}"}
    if rescaled:
        first = _(
            "alat mudou de {old} para {new} Bohr: {cards} reescalado para os mesmos pontos"
        ).format(cards=", ".join(rescaled), **change)
    else:
        first = _("alat mudou de {old} para {new} Bohr").format(**change)
    return [first, _("Outros inputs que medem em 2π/alat (o xq do ph.x) precisam ser revistos")]


def convert_units(source: Source, cell_unit: str, position_unit: str) -> UnitsText:
    """The text of ``source`` with the cell in ``cell_unit`` (ignored when it comes from the ibrav)
    and the positions in ``position_unit``. The text as it was when both are the units read. Raises
    ``ConvertError``."""
    if source.problem or source.crystal is None:
        raise ConvertError(source.problem)
    own_cell = source.ibrav == 0
    cell_unit = cell_unit if own_cell else source.cell_unit
    if (cell_unit, position_unit) == (source.cell_unit, source.position_unit):
        return UnitsText(source.text)
    if position_unit not in POSITION_UNITS or (own_cell and cell_unit not in CELL_UNITS):
        raise ValueError((cell_unit, position_unit))

    editor = InputEditor.from_text(source.text)
    cell = source.crystal.cell / BOHR_ANGSTROM  # Bohr from here on
    old_alat = source.crystal.alat / BOHR_ANGSTROM
    alat, notes = old_alat, []
    if own_cell:
        alat, notes = _set_alat(editor, cell_unit, float(np.linalg.norm(cell[0])))
        rows = _Rows("CELL_PARAMETERS", editor.card_rows("CELL_PARAMETERS") or [], 0, only=3)
        if cell_unit != source.cell_unit:
            scale = {"bohr": 1.0, "angstrom": 1 / BOHR_ANGSTROM, "alat": alat}[cell_unit]
            editor.rewrite_card("CELL_PARAMETERS", cell_unit, rows.written(cell / scale))
    moved = abs(alat - old_alat) > SAME_ALAT * old_alat

    rows = _Rows("ATOMIC_POSITIONS", editor.card_rows("ATOMIC_POSITIONS") or [], 1)
    rescaled = []
    if position_unit != source.position_unit or (position_unit == "alat" and moved):
        scales = {"bohr": 1.0, "angstrom": 1 / BOHR_ANGSTROM}
        was, unit = source.position_unit, position_unit
        bohr = (
            rows.values @ cell
            if was == "crystal"
            else rows.values * {**scales, "alat": old_alat}[was]
        )
        new = (
            bohr @ np.linalg.inv(cell)
            if unit == "crystal"
            else bohr / {**scales, "alat": alat}[unit]
        )
        editor.rewrite_card("ATOMIC_POSITIONS", unit, rows.written(new))
        if was == unit:
            rescaled.append("ATOMIC_POSITIONS")
    elif not source.position_written:
        editor.rewrite_card("ATOMIC_POSITIONS", position_unit, rows.rows)
    if own_cell and cell_unit == source.cell_unit and not source.cell_written:
        editor.rewrite_card("CELL_PARAMETERS", cell_unit, editor.card_rows("CELL_PARAMETERS") or [])
    if moved:
        lines = editor.text().split("\n")
        for name in K_CARDS:
            card = editor.card(name)
            if card is not None and _rescale_kpoints(
                editor, name, lines[card.line - 1], alat / old_alat
            ):
                rescaled.append(name)
        notes += _alat_notes(old_alat, alat, rescaled)
    if editor.issues:
        raise ConvertError("; ".join(editor.issues))
    units = {"ATOMIC_POSITIONS": position_unit}
    if own_cell:
        units["CELL_PARAMETERS"] = cell_unit
    text, comments = _own_line_comments(editor.text(), units)
    return UnitsText(text, tuple(notes + comments))
