"""The band path of "Criar cálculo" (spec 26 R4.3, spec 150): a text the user types as the lines of
``K_POINTS crystal_b``, ``k1 k2 k3 points ! label`` (``core/calc_create/kpath.py:parse_path``).

A line that cannot be read is drawn in the error colour and named under the box. With the SCF's cell
(spec 27-2) the line a collapsing segment starts at is drawn in the warning colour (bands.x gives a
step more than 5× the previous one no x extent) and "Distribuir pelo comprimento" rewrites the number
of points of each segment from its length. Nothing here suggests a path: an ``auto`` field (spec 112)
shows the one its plan computed, and "Restaurar o calculado" empties the box, which gives the field
back to the plan.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ....core.calc_create.kpath import (
    MAX_NPTS,
    KPath,
    collapse_note,
    collapsed_segments,
    distribute,
    format_path,
    parse_path,
)
from ....i18n import _
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ...widgets.common import set_variant
from ...widgets.no_wheel import NoWheelSpinBox
from .labels import repolish

# The format itself, not a message: shown in gray while the box is empty.
EXAMPLE = """0.50000000 0.00000000 0.00000000   20  ! X
0.00000000 0.00000000 0.00000000   20  ! GAMMA"""
DEFAULT_DENSITY = 25  # points per Å⁻¹ of "Distribuir pelo comprimento"
MESSAGES_SHOWN = 5  # a pasted file of the wrong kind must not push the form away
DISTRIBUTE_TIP = _("Ajusta o número de pontos ao comprimento de cada segmento (pontos por Å⁻¹)")
NO_CELL_TIP = _("Estrutura do SCF não legível")
RESTORE_TIP = _("Volta ao caminho calculado (o da pasta de bandas): esvazia o texto")


class KPathEditor(QWidget):
    changed = pyqtSignal(bool)  # the path changed; True when the user did it (not ``set_path``)

    def __init__(
        self,
        theme: ThemeManager,
        cell: np.ndarray | None = None,
        parent: QWidget | None = None,
    ):
        """``cell``: rows a1 a2 a3 in Å of the SCF's structure; None when it could not be read."""
        super().__init__(parent)
        self._theme, self._cell = theme, cell
        self._filling = False
        self._text = ""  # the last one seen: only a new text is a change
        # What ``set_path`` showed: the text does not keep every number of its points (a break's, or
        # a last one under 2).
        self._shown: tuple[str, KPath] | None = None
        theme.theme_changed.connect(self.refresh_marks)

        self.text_box = QPlainTextEdit()
        self.text_box.setObjectName("kpathText")
        self.text_box.setPlaceholderText(EXAMPLE)
        self.text_box.setTabChangesFocus(True)
        self.text_box.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        # a whole fcc path (about 12 points) without scrolling much
        self.text_box.setMinimumHeight(scaled(220))
        self.text_box.textChanged.connect(self._on_text_changed)

        self.density = NoWheelSpinBox()
        self.density.setRange(1, 500)
        self.density.setValue(DEFAULT_DENSITY)
        self.density.setAccessibleName(_("Pontos por Å⁻¹"))
        self.density.setToolTip(_("Pontos por Å⁻¹ de comprimento do segmento"))
        self.distribute_button = QPushButton(_("Distribuir pelo comprimento"))
        self.distribute_button.setAutoDefault(False)
        self.distribute_button.clicked.connect(self.distribute_by_length)
        self.restore_button = QPushButton(_("Restaurar o calculado"))
        self.restore_button.setAutoDefault(False)
        self.restore_button.setToolTip(RESTORE_TIP)
        self.restore_button.hide()  # until ``set_auto``
        self.restore_button.clicked.connect(self.restore)
        self.message = set_variant(QLabel(), "dialogWarning")
        self.message.setWordWrap(True)
        self.message.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.text_box, 1)
        layout.addWidget(self.message)
        spread = QHBoxLayout()
        spread.setContentsMargins(0, 0, 0, 0)
        spread.addWidget(QLabel(_("Pontos por Å⁻¹")))
        spread.addWidget(self.density)
        spread.addWidget(self.distribute_button)
        spread.addStretch(1)
        layout.addLayout(spread)
        restore = QHBoxLayout()
        restore.setContentsMargins(0, 0, 0, 0)
        restore.addWidget(self.restore_button)
        restore.addStretch(1)
        layout.addLayout(restore)
        self._update_buttons()

    # -- value --------------------------------------------------------------------------------
    def value(self) -> KPath:
        """The path as typed (no points: an empty path, which the type reports as too short)."""
        text = self.text_box.toPlainText()
        if self._shown is not None and text == self._shown[0]:
            return self._shown[1]
        return parse_path(text).path

    def has_text(self) -> bool:
        """The user's text, even one with no point yet: an ``auto`` field keeps it."""
        return bool(self.text_box.toPlainText().strip())

    def set_path(self, path: KPath) -> None:
        """Show ``path``: not a user edit."""
        points = tuple(
            replace(point, npts=min(max(int(point.npts), 1), MAX_NPTS)) for point in path.points
        )
        path = replace(path, points=points)
        text = format_path(path)
        self._shown = (text, path)
        self._filling = True
        try:
            self.text_box.setPlainText(text)
        finally:
            self._filling = False
        self._text = text
        self.refresh_marks()
        self._update_buttons()
        self.changed.emit(False)

    def set_auto(self, auto: bool) -> None:
        """Show "Restaurar o calculado": the field's plan computes a path when the box is empty."""
        self.restore_button.setVisible(auto)

    def restore(self) -> None:
        """Empty the box, a user edit: the form gives the field back to the plan's path."""
        self._replace("")

    # -- edits ----------------------------------------------------------------------------------
    def _replace(self, text: str) -> None:
        """Put ``text`` in the box as an edit the user can undo (Ctrl+Z)."""
        cursor = self.text_box.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(text)

    def _on_text_changed(self) -> None:
        text = self.text_box.toPlainText()
        if self._filling or text == self._text:
            return
        self._text = text
        self.refresh_marks()
        self._update_buttons()
        self.changed.emit(True)

    def distribute_by_length(self) -> None:
        """ "Distribuir pelo comprimento": only the numbers of points change in the text."""
        text = self.text_box.toPlainText()
        parsed = parse_path(text)
        if self._cell is None or parsed.invalid or len(parsed.path.points) < 2:
            return
        spread = distribute(parsed.path, self._cell, float(self.density.value()))
        lines = text.split("\n")
        for index, (point, where) in enumerate(zip(spread.points, parsed.lines, strict=True)):
            if index == len(parsed.lines) - 1 or index in spread.breaks:
                continue  # their number does not count
            line, (start, end) = lines[where.line], where.weight
            number = f" {point.npts:>{end - start - 1}}"
            lines[where.line] = line[:start] + number + line[end:]
        if (new := "\n".join(lines)) != text:
            self._replace(new)

    def _update_buttons(self) -> None:
        parsed = parse_path(self.text_box.toPlainText())
        usable = not parsed.invalid and len(parsed.path.points) >= 2
        self.distribute_button.setEnabled(self._cell is not None and usable)
        self.distribute_button.setToolTip(DISTRIBUTE_TIP if self._cell is not None else NO_CELL_TIP)

    # -- marks ----------------------------------------------------------------------------------
    def refresh_marks(self, *_args) -> None:
        """Color the lines that cannot be read, else those a collapsed segment starts at, and say
        why under the box."""
        parsed = parse_path(self.text_box.toPlainText())
        if parsed.invalid:
            color, messages = "error", list(parsed.path.errors)
            marked = list(parsed.invalid)
        else:
            color, messages, marked = "warning", [], []
            if self._cell is not None:
                for segment in collapsed_segments(parsed.path, self._cell):
                    messages.append(collapse_note(parsed.path, segment))
                    marked.append(parsed.lines[segment.a].line)
        self._mark_lines(marked, color)
        variant = "dialogError" if parsed.invalid else "dialogWarning"
        if self.message.property("variant") != variant:
            set_variant(self.message, variant)
            repolish(self.message)
        self.message.setText("\n".join(messages[:MESSAGES_SHOWN]))
        self.message.setVisible(bool(messages))

    def _mark_lines(self, numbers: list[int], color: str) -> None:
        style = QTextCharFormat()
        style.setForeground(self._theme.color(color))
        document = self.text_box.document()
        assert document is not None
        selections = []
        for number in numbers:
            cursor = QTextCursor(document.findBlockByNumber(number))
            cursor.select(QTextCursor.SelectionType.LineUnderCursor)
            selection = QTextEdit.ExtraSelection()
            selection.cursor = cursor
            selection.format = style
            selections.append(selection)
        self.text_box.setExtraSelections(selections)
