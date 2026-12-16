"""What is checked in the "Exportar projeto" window (spec 146 R1), without widgets.

Figures and notes are checked or not; a folder's box says what is below it. The texts of a figure
("Descrição", "Método") follow a rule until the user touches a box: the first checked figure of each
type has them, so the same text does not come out in every folder.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import Enum, StrEnum
from pathlib import Path

from ..thumbs import FigureState
from .outline import FigureItem, FigureKey, FolderNode, Section, sections

CHECKED_AT_START = (FigureState.GENERATED, FigureState.STALE)


class Check(Enum):
    NONE = 0
    PARTIAL = 1
    ALL = 2

    @classmethod
    def of(cls, answers: Iterable[bool]) -> Check:
        found = set(answers)
        if found == {True}:
            return cls.ALL
        return cls.PARTIAL if True in found else cls.NONE


class TextKind(StrEnum):
    DESCRIPTION = "description"
    METHOD = "method"


class Selection:
    def __init__(self, tree: FolderNode):
        self.tree = tree
        self._nodes = {node.folder: node for node in tree.walk()}
        self._items: dict[FigureKey, FigureItem] = {
            item.key: item for node in tree.walk() for item in node.figures if item.available
        }
        self.figures: set[FigureKey] = {
            key for key, item in self._items.items() if item.state in CHECKED_AT_START
        }
        self.notes: set[Path] = {node.folder for node in tree.walk() if node.has_note}
        # The boxes the user decided: one figure's, or every one (``None``: by the rule).
        self._texts: dict[tuple[TextKind, FigureKey], bool] = {}
        self._every: dict[TextKind, bool | None] = dict.fromkeys(TextKind)

    # -- figures, notes and folders --------------------------------------------------------------
    def set_figure(self, key: FigureKey, checked: bool) -> None:
        if key in self._items:
            (self.figures.add if checked else self.figures.discard)(key)

    def set_note(self, folder: Path, checked: bool) -> None:
        if self._nodes[folder].has_note:
            (self.notes.add if checked else self.notes.discard)(folder)

    def set_folder(self, folder: Path, checked: bool) -> None:
        """Everything in ``folder`` and below it."""
        for node in self._nodes[folder].walk():
            self.set_note(node.folder, checked)
            for item in node.figures:
                self.set_figure(item.key, checked)

    def set_all(self, checked: bool) -> None:
        self.set_folder(self.tree.folder, checked)

    def set_all_notes(self, checked: bool) -> None:
        for folder in self._nodes:
            self.set_note(folder, checked)

    def has_choices(self, folder: Path) -> bool:
        """Is there anything to check in ``folder`` or below it (not only unavailable figures)?"""
        return bool(self._answers(folder))

    def folder_state(self, folder: Path) -> Check:
        return Check.of(self._answers(folder))

    def notes_state(self) -> Check:
        return Check.of(node.folder in self.notes for node in self._nodes.values() if node.has_note)

    def _answers(self, folder: Path) -> list[bool]:
        answers = []
        for node in self._nodes[folder].walk():
            if node.has_note:
                answers.append(node.folder in self.notes)
            answers += [item.key in self.figures for item in node.figures if item.available]
        return answers

    # -- the texts of the figures ----------------------------------------------------------------
    def set_text(self, kind: TextKind, key: FigureKey, checked: bool) -> None:
        self._texts[kind, key] = checked

    def set_all_texts(self, kind: TextKind, checked: bool) -> None:
        """ "Incluir descrições", "Incluir métodos": every figure, the ones checked later too."""
        self._texts = {k: v for k, v in self._texts.items() if k[0] is not kind}
        self._every[kind] = checked

    def texts(self, kind: TextKind) -> set[FigureKey]:
        """The checked figures that come out with the text ``kind``."""
        found, seen = set(), set()
        for key in self._items:  # in the order of the document
            if key not in self.figures:
                continue
            every = self._every[kind]
            automatic = key.kind not in seen if every is None else every
            if self._texts.get((kind, key), automatic):
                found.add(key)
            seen.add(key.kind)
        return found

    def texts_state(self, kind: TextKind) -> Check:
        chosen = self.texts(kind)
        return Check.of(key in chosen for key in self.figures)

    # -- the document ----------------------------------------------------------------------------
    @property
    def empty(self) -> bool:
        return not self.figures and not self.notes

    def sections(self) -> list[Section]:
        return sections(self.tree, self.figures.__contains__, self.notes.__contains__)
