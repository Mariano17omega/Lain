"""A callout (spec 128): an inline message with its action inside, instead of a dialog."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from ..theme.manager import ThemeManager
from .common import set_variant

# Level → its icon and the token of its colour.
LEVELS = {
    "info": ("info", "accent_text"),
    "warn": ("warning", "badge_other_fg"),
    "error": ("error", "badge_error_fg"),
}
ICON_PX = 16


class Callout(QFrame):
    action = pyqtSignal()  # the button inside

    def __init__(
        self,
        theme: ThemeManager,
        level: str = "info",
        text: str = "",
        action_text: str = "",
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        set_variant(self, "callout")
        self.theme = theme
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)
        self.icon = QLabel()
        self.label = QLabel(text)
        self.label.setWordWrap(True)
        self.button = QPushButton()
        self.button.setProperty("compact", True)
        self.button.setAutoDefault(False)
        self.button.clicked.connect(self.action)
        layout.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self.label, 1)
        layout.addWidget(self.button, 0, Qt.AlignmentFlag.AlignTop)
        self.set_action(action_text)
        self.level = ""
        self.set_level(level)
        theme.theme_changed.connect(self._refresh_icon)

    def set_level(self, level: str) -> None:
        if level not in LEVELS:
            raise ValueError(level)
        self.level = level
        self.setProperty("level", level)
        for widget in (self, self.label, self.button):  # the rules by level reach the children
            style = widget.style()
            if style is not None:
                style.unpolish(widget)
                style.polish(widget)
        self._refresh_icon()

    def set_text(self, text: str) -> None:
        self.label.setText(text)

    def set_action(self, text: str) -> None:
        """No text, no button."""
        self.button.setText(text)
        self.button.setVisible(bool(text))

    def _refresh_icon(self, *_args) -> None:
        name, token = LEVELS[self.level]
        self.icon.setPixmap(self.theme.pixmap(name, token, ICON_PX))
