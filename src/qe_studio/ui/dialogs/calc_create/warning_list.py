"""The warnings of a plan as callouts (spec 139 R4): they are read, and never block "Criar"."""

from __future__ import annotations

from collections.abc import Sequence

from PyQt6.QtWidgets import QVBoxLayout, QWidget

from ...theme.manager import ThemeManager
from ...widgets.callout import Callout
from ...widgets.common import clear_layout


class WarningList(QWidget):
    """A callout per warning, one under the other; hidden while there is none."""

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme = theme
        self.warnings: tuple[str, ...] = ()
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)
        self.hide()

    def show_warnings(self, warnings: Sequence[str]) -> None:
        if tuple(warnings) != self.warnings:
            self.warnings = tuple(warnings)
            clear_layout(self._layout)
            for warning in self.warnings:
                self._layout.addWidget(Callout(self.theme, "warn", warning))
        self.setVisible(bool(self.warnings))

    def text(self) -> str:
        """Every warning shown, one per line ("" = none)."""
        return "\n".join(f"• {warning}" for warning in self.warnings)
