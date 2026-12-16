"""An on/off switch (spec 139): a ``QCheckBox`` painted as a sliding knob before its text, so it
keeps the check box's keys, signals and accessibility."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, QRectF, QSize, Qt
from PyQt6.QtGui import QPainter, QPen
from PyQt6.QtWidgets import QCheckBox, QWidget

from ..theme.manager import ThemeManager
from ..theme.scale import scaled

TRACK_WIDTH = 30
TRACK_HEIGHT = 17
KNOB = 13
GAP = 8
RING = 2  # around the track, for the keyboard focus ring


class Switch(QCheckBox):
    def __init__(self, theme: ThemeManager, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.theme = theme
        theme.theme_changed.connect(self._repaint)

    def sizeHint(self) -> QSize:
        metrics = self.fontMetrics()
        width = scaled(TRACK_WIDTH) + 2 * RING
        if self.text():
            width += scaled(GAP) + metrics.horizontalAdvance(self.text())
        return QSize(width, max(scaled(TRACK_HEIGHT) + 2 * RING, metrics.height()))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def hitButton(self, pos: QPoint) -> bool:
        return self.rect().contains(pos)

    def _repaint(self, *_args) -> None:
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(0.4)
        width, height, knob = scaled(TRACK_WIDTH), scaled(TRACK_HEIGHT), scaled(KNOB)
        track = QRectF(RING, (self.height() - height) / 2, width, height)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.theme.color("accent" if self.isChecked() else "border_strong"))
        painter.drawRoundedRect(track, height / 2, height / 2)
        margin = (height - knob) / 2
        x = track.right() - margin - knob if self.isChecked() else track.left() + margin
        painter.setBrush(Qt.GlobalColor.white)
        painter.drawEllipse(QRectF(x, track.top() + margin, knob, knob))
        if self.hasFocus():
            painter.setPen(QPen(self.theme.color("focus_ring"), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            ring = track.adjusted(-1.5, -1.5, 1.5, 1.5)
            painter.drawRoundedRect(ring, ring.height() / 2, ring.height() / 2)
        painter.setPen(self.theme.color("text_secondary"))
        area = self.rect().adjusted(int(track.right()) + scaled(GAP), 0, 0, 0)
        painter.drawText(area, Qt.AlignmentFlag.AlignVCenter, self.text())
        painter.end()
