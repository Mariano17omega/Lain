"""A stepper (spec 128): numbered steps joined by a line, the current one filled, a done one
ticked."""

from __future__ import annotations

from collections.abc import Sequence

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QFont, QPainter, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from ..theme.manager import ThemeManager
from ..theme.scale import scaled
from .common import set_variant
from .painting import mono_font

MARK_PX = 20
CHECK_PX = 12


class StepMark(QWidget):
    """The circle of a step: its number, or a tick once done. ``state``: todo, current or done.
    ``solid`` fills it, done in green (the steps of "Primeiros passos", spec 131)."""

    def __init__(
        self,
        theme: ThemeManager,
        number: int,
        parent: QWidget | None = None,
        px: int = MARK_PX,
        solid: bool = False,
    ):
        super().__init__(parent)
        self.theme, self.number = theme, number
        self.px, self.solid = px, solid
        self.state = "todo"
        self._resize()
        theme.theme_changed.connect(self._repaint)
        theme.scale_changed.connect(self._resize)

    def set_state(self, state: str) -> None:
        self.state = state
        self.update()

    def _repaint(self, *_args) -> None:
        self.update()

    def _resize(self, *_args) -> None:
        self.setFixedSize(scaled(self.px), scaled(self.px))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        circle = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        if self.state == "current":
            border, fill, ink = "accent", self.theme.color("accent"), "primary_fg"
        else:
            border = "success" if self.state == "done" else "border_strong"
            fill, ink = Qt.BrushStyle.NoBrush, "text_muted"
        tick_token = "success"
        if self.solid:
            if self.state == "done":
                fill, tick_token = self.theme.color("success"), "workspace"
            else:
                fill, ink = self.theme.color("panel_alt"), "text_secondary"
        painter.setPen(QPen(self.theme.color(border), 1.5))
        painter.setBrush(fill)
        painter.drawEllipse(circle)
        if self.state == "done":
            size = scaled(CHECK_PX + 4 if self.solid else CHECK_PX)
            tick = self.theme.pixmap("check", tick_token, size)
            painter.drawPixmap((self.width() - size) // 2, (self.height() - size) // 2, tick)
        else:
            painter.setFont(mono_font(12 if self.solid else 10, QFont.Weight.DemiBold))
            painter.setPen(self.theme.color(ink))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, str(self.number))
        painter.end()


class Stepper(QFrame):
    def __init__(self, theme: ThemeManager, names: Sequence[str], parent: QWidget | None = None):
        super().__init__(parent)
        set_variant(self, "stepper")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(7)
        self.marks: list[StepMark] = []
        self.names: list[QLabel] = []
        for index, name in enumerate(names):
            if index:
                line = set_variant(QFrame(), "stepLine")
                line.setFixedHeight(1)
                line.setMinimumWidth(12)
                line.setMaximumWidth(80)
                layout.addWidget(line, 1)
            mark = StepMark(theme, index + 1)
            label = set_variant(QLabel(name), "stepName")
            layout.addWidget(mark)
            layout.addWidget(label)
            self.marks.append(mark)
            self.names.append(label)
        layout.addStretch(1)
        self.current = 0
        self.set_current(0)

    def set_current(self, index: int) -> None:
        """The steps before ``index`` are done; ``len(names)`` means every one is."""
        self.current = index
        for step, (mark, label) in enumerate(zip(self.marks, self.names, strict=True)):
            state = "done" if step < index else "current" if step == index else "todo"
            mark.set_state(state)
            label.setProperty("state", state)
            style = label.style()
            if style is not None:
                style.unpolish(label)
                style.polish(label)
