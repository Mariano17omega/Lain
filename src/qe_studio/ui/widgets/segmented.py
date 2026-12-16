"""A segmented control (spec 128): options side by side in one frame, the ones on raised."""

from __future__ import annotations

from PyQt6.QtCore import QSize, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QSizePolicy,
    QToolButton,
    QWidget,
)

from .common import set_variant
from .flow_layout import FlowLayout

GAP = 2


class SegmentedControl(QFrame):
    """``exclusive``: one option on at a time (the first added starts on); otherwise each one is
    on or off by itself. ``wrap``: options that do not fit one line go to the next (spec 139)."""

    toggled = pyqtSignal(str, bool)  # an option's key, and whether it is on now

    def __init__(
        self, parent: QWidget | None = None, *, exclusive: bool = True, wrap: bool = False
    ):
        super().__init__(parent)
        set_variant(self, "segmented")
        self.wrap = wrap
        vertical = QSizePolicy.Policy.Minimum if wrap else QSizePolicy.Policy.Fixed
        self.setSizePolicy(QSizePolicy.Policy.Maximum, vertical)
        self._layout = FlowLayout(self) if wrap else QHBoxLayout(self)
        self._layout.setContentsMargins(GAP, GAP, GAP, GAP)
        self._layout.setSpacing(GAP)
        self._group = QButtonGroup(self)
        self._group.setExclusive(exclusive)
        self._group.buttonToggled.connect(self._on_toggled)
        self.buttons: dict[str, QToolButton] = {}

    def add(self, key: str, text: str, tooltip: str = "") -> QToolButton:
        button = set_variant(QToolButton(), "segment")
        button.setText(text)
        button.setToolTip(tooltip)
        button.setCheckable(True)
        first = not self.buttons
        self.buttons[key] = button
        self._group.addButton(button)
        self._layout.addWidget(button)
        if first and self._group.exclusive():
            button.setChecked(True)
        return button

    def sizeHint(self) -> QSize:
        """A wrapping control asks for one line: the layout wraps it when there is less."""
        if not self.wrap:
            return super().sizeHint()
        shown = [b.sizeHint() for b in self.buttons.values() if not b.isHidden()]
        frame = self.contentsMargins()
        width = sum(size.width() for size in shown) + GAP * (len(self.buttons) + 2)
        height = max((size.height() for size in shown), default=0) + 2 * GAP
        return QSize(width + frame.left() + frame.right(), height + frame.top() + frame.bottom())

    def set_checked(self, key: str, on: bool = True) -> None:
        """In an exclusive control an option goes off only when another goes on."""
        self.buttons[key].setChecked(on)

    def checked(self) -> list[str]:
        return [key for key, button in self.buttons.items() if button.isChecked()]

    def _on_toggled(self, button: QAbstractButton, on: bool) -> None:
        for key, candidate in self.buttons.items():
            if candidate is button:
                self.toggled.emit(key, on)
