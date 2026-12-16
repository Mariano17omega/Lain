"""What runs now, in the window's bottom right corner (spec 130 R3; spec 15 R2 had it in the status
bar).

A spinner and the label of what started last, shown while anything runs. It has no countdown and
a click does not close it; it never holds back the notices of the ``Toast``: it sits above the one
on screen, in the same corner, and moves when that one comes or goes.
"""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject, QSize, Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from ...theme.manager import ThemeManager
from ..spinner import CircularProgress
from ..toast import MARGIN, WIDTH, Toast, toast_position, toast_width

GAP = 8  # between it and the notice below
SPINNER_PX = 12


class BusyToast(QFrame):
    def __init__(self, theme: ThemeManager, notices: Toast, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("busyToast")
        self.notices = notices
        self._parent: QWidget | None = parent
        self.spinner = CircularProgress(theme, SPINNER_PX)
        self.label = QLabel()
        self.label.setObjectName("busyToastText")
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(10)
        row.addWidget(self.spinner, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.label, 1)
        notices.shown.connect(self._on_notice)
        notices.closed.connect(self.place)
        parent.installEventFilter(self)
        self.hide()

    @property
    def text(self) -> str:
        """The label on show; "" when nothing runs."""
        return self.label.text() if not self.isHidden() else ""

    def set_busy(self, text: str | None) -> None:
        """Show the spinner with ``text``; None hides it."""
        if self._parent is None:  # the window closed
            return
        if text is None:
            self.hide()
            self.label.clear()
            return
        self.label.setText(text)
        self.show()
        self.place()

    def place(self) -> None:
        """Bottom right corner of the window, above the notice on screen, narrowed to fit."""
        parent = self.parentWidget()
        if parent is None or self.isHidden():
            return
        width = toast_width(parent.width(), min(WIDTH, self.sizeHint().width()), MARGIN)
        self.setFixedWidth(width)
        height = self.sizeHint().height()
        self.setFixedHeight(height)
        notice = self.notices
        above = notice.height() + GAP if notice.isVisible() else 0
        self.move(toast_position(parent.size(), QSize(width, height), MARGIN, above))
        self.raise_()

    def shutdown(self) -> None:
        """The window is closing: nothing may show afterwards."""
        self.hide()
        if self._parent is not None:
            self._parent.removeEventFilter(self)
            self._parent = None

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        if watched is self._parent and event is not None:
            kind = event.type()
            if kind in (QEvent.Type.Resize, QEvent.Type.Show):
                self.place()
            elif kind == QEvent.Type.Close:
                self.shutdown()
        return False

    def _on_notice(self, _text: str) -> None:
        self.place()
