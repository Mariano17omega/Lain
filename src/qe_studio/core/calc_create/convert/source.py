"""The pw.x input a conversion starts from (spec 144 R1): its bytes, what it says of the cell and the
positions, and why it cannot be converted.

The refusals cover what the app's reader (``crystal_from_editor``) would read differently from pw.x
without saying so: there a conversion could pass its own check and still be another structure.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ....i18n import _
from ...qe.input_edit import InputEditor
from ...qe.input_lint import lint
from ...qe.lattice import Crystal, StructureError, crystal_from_editor
from ...qe.pw_input import fortran_float, fortran_int
from ...sniff import INPUT_READ_LIMIT

__all__ = [
    "NOT_PW",
    "ConvertError",
    "Source",
    "lattice_parameter",
    "pw_unit",
    "read_source",
    "source_of",
]

NOT_PW = _("Este arquivo não é um input do pw.x.")
# The unit words pw.x looks for, in its order, anywhere in the header line and the comment in it too
# (``QE:Modules/read_cards.f90``: ``matches(word, input_line)`` on the capitalized line).
UNIT_WORDS = {
    "CELL_PARAMETERS": ("bohr", "angstrom", "alat"),
    "ATOMIC_POSITIONS": ("crystal_sg", "crystal", "bohr", "angstrom", "alat"),
    "K_POINTS": ("automatic", "crystal", "tpiba", "gamma"),
    "ADDITIONAL_K_POINTS": ("automatic", "crystal", "tpiba", "gamma"),
}
ONCE = ("CELL_PARAMETERS", "ATOMIC_POSITIONS", "K_POINTS")  # twice in a neb.x input (its images)
_CELLDM = re.compile(r"celldm\([1-6]\)")
_ABC = ("a", "b", "c", "cosab", "cosac", "cosbc")


class ConvertError(Exception):
    """Why nothing is converted or written, as a translated sentence."""


@dataclass(frozen=True)
class Source:
    """An input as read from the disk. ``problem`` says why it cannot be converted ("" when it can);
    the fields after it are set only when it can."""

    path: Path
    data: bytes = field(repr=False)
    encoding: str = "utf-8"
    text: str = field(default="", repr=False)
    problem: str = ""
    crystal: Crystal | None = field(default=None, repr=False)
    ibrav: int = 0
    cell_unit: str = ""  # "" when the cell comes from the ibrav
    cell_written: bool = True  # False: the unit is the one pw.x assumes
    position_unit: str = ""
    position_written: bool = True

    def output(self, suffix: str) -> Path:
        """``a/scf.in`` → ``a/scf-units.in``: where a conversion of it goes, when the name is free."""
        return self.path.with_name(f"{self.path.stem}-{suffix}{self.path.suffix}")

    def facts(self) -> list[tuple[str, str]]:
        """What was read, for the window: ``(label, value)``."""
        if self.crystal is None:
            return []
        cell = self._unit(self.cell_unit, self.cell_written)
        return [
            ("ibrav", str(self.ibrav)),
            (_("Unidade da célula"), cell if self.cell_unit else _("a do ibrav e do celldm")),
            (_("Unidade das posições"), self._unit(self.position_unit, self.position_written)),
            (_("Átomos"), str(len(self.crystal.labels))),
        ]

    @staticmethod
    def _unit(unit: str, written: bool) -> str:
        return unit if written else _("{unit} (não escrita: a que o pw.x assume)").format(unit=unit)


def pw_unit(card: str, header: str) -> str:
    """The unit pw.x reads in the ``header`` line of ``card``, "" when it finds no unit word."""
    line = header.lower()
    return next((word for word in UNIT_WORDS[card] if word in line), "")


def _decode(data: bytes) -> tuple[str, str]:
    """The text and its encoding, as ``read_input_text`` reads it."""
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1"


def _lattice_problem(editor: InputEditor) -> str:
    """What ``lattice._celldm`` would skip or misread in ``&SYSTEM``."""
    keys = editor.keys("system")
    celldm = [key for key in keys if key.startswith("celldm")]
    abc = [key for key in keys if key in _ABC]
    for key in celldm:
        value = fortran_float(editor.get("system", key) or "")
        if not _CELLDM.fullmatch(key) or value is None:
            return _("{key} ilegível: escreva um número por índice, como celldm(1) = 10.2").format(
                key=key
            )
    for key in abc:
        if fortran_float(editor.get("system", key) or "") is None:
            return _("{key} ilegível: escreva um número").format(key=key)
    if celldm and abc:
        return _("celldm e A, B, C no mesmo &SYSTEM: deixe só um deles")
    return ""


def _card_problem(text: str, editor: InputEditor) -> str:
    cards = lint(text).cards
    for name in ONCE:
        if sum(card.name == name for card in cards) > 1:
            return _("{card} aparece mais de uma vez no input").format(card=name)
    lines = text.split("\n")
    for name in ("CELL_PARAMETERS", "ATOMIC_POSITIONS"):
        card = editor.card(name)
        if card is None:
            continue
        if card.option == "crystal_sg":
            return _("ATOMIC_POSITIONS crystal_sg não é suportado: as posições dependem do grupo")
        read = pw_unit(name, lines[card.line - 1])
        if read and read != card.option:
            return _(
                "O comentário na linha de {card} cita a unidade {unit}, e o pw.x leria essa: tire-a do comentário"
            ).format(card=name, unit=read)
    return ""


def _problem(text: str, editor: InputEditor) -> str:
    if lint(text).program != "pw" or "cp" in (editor.get("control", "calculation") or "").lower():
        return NOT_PW  # cp.x reads the same namelists
    if editor.get("system", "space_group") is not None:
        return _("input com space_group não é suportado")
    return _lattice_problem(editor) or _card_problem(text, editor)


def source_of(path: Path, data: bytes) -> Source:
    """``read_source`` without the disk."""
    if len(data) > INPUT_READ_LIMIT:
        problem = _("{name} passa de 2 MB: grande demais para um input").format(name=path.name)
        return Source(path, data, problem=problem)
    text, encoding = _decode(data)
    editor = InputEditor.from_text(text)
    problem = _problem(text, editor)
    if problem:
        return Source(path, data, encoding, text, problem)
    try:
        crystal = crystal_from_editor(editor)
    except StructureError as exc:
        return Source(path, data, encoding, text, str(exc))
    cell, positions = editor.card("CELL_PARAMETERS"), editor.card("ATOMIC_POSITIONS")
    assert positions is not None  # the reader has just read it
    ibrav = fortran_int(editor.get("system", "ibrav")) or 0
    cell_unit = ""
    if ibrav == 0 and cell is not None:
        cell_unit = cell.option or ("alat" if lattice_parameter(editor) is not None else "bohr")
    return Source(
        path,
        data,
        encoding,
        text,
        crystal=crystal,
        ibrav=ibrav,
        cell_unit=cell_unit,
        cell_written=cell is None or bool(cell.option),
        position_unit=positions.option or "alat",
        position_written=bool(positions.option),
    )


def lattice_parameter(editor: InputEditor) -> str | None:
    """The key that sets alat with ``ibrav = 0``: ``celldm(1)``, else ``a``; None when neither does."""
    for key in ("celldm(1)", "a"):
        if (fortran_float(editor.get("system", key) or "") or 0.0) > 0:
            return key
    return None


def read_source(path: Path) -> Source:
    """``path`` as a conversion reads it. Raises ``OSError`` only. Workers only."""
    path = Path(path)
    with open(path, "rb") as handle:
        return source_of(path, handle.read(INPUT_READ_LIMIT + 1))
