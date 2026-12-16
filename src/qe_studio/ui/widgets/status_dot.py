"""A 7 px dot in a colour of the theme (spec 128): a stale figure, a changed field."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QWidget

from ..theme.manager import ThemeManager

DOT_PX = 7


class StatusDot(QWidget):
    def __init__(self, theme: ThemeManager, token: str = "stale", parent: QWidget | None = None):
        super().__init__(parent)
        self.theme, self.token = theme, token
        self.setFixedSize(DOT_PX, DOT_PX)
        theme.theme_changed.connect(self._on_theme_changed)

    def set_token(self, token: str) -> None:
        self.token = token
        self.update()

    def _on_theme_changed(self, _name: str) -> None:
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.theme.color(self.token))
        painter.drawEllipse(0, 0, DOT_PX, DOT_PX)
        painter.end()
