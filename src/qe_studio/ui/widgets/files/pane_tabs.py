"""The tab row on top of the files column (spec 129 R5): "Arquivos" (in the cluster mode "Arquivos
do cluster"), underlined in ``accent`` while on, with the column's buttons on the right.

As tall as a panel header, and one for the QSS (the ``panelHeader`` variant), so the cluster mode's
red band covers it too. The local files have a second tab, "Gráficos" (spec 135).
"""

from __future__ import annotations

from typing import TypeVar

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import QButtonGroup, QHBoxLayout, QSizePolicy, QToolButton, QWidget

from ...theme.manager import ThemeManager
from ..common import set_variant

W = TypeVar("W", bound=QWidget)
TAB_ICON_PX = 14


class PaneTabs(QWidget):
    current_changed = pyqtSignal(str)  # the key of the tab turned on

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        set_variant(self, "panelHeader")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.theme = theme
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 6, 0)
        layout.setSpacing(4)
        self._layout = layout
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._group.buttonToggled.connect(self._on_toggled)
        self.tabs: dict[str, QToolButton] = {}
        self._icons: dict[str, str] = {}
        layout.addStretch(1)
        self._buttons_at = layout.count()  # the trailing buttons go after the stretch
        theme.theme_changed.connect(self._refresh_icons)

    def add_tab(self, key: str, icon: str, text: str) -> QToolButton:
        button = set_variant(QToolButton(), "paneTab")
        button.setText(text)
        button.setCheckable(True)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setIconSize(QSize(TAB_ICON_PX, TAB_ICON_PX))
        # As tall as the row: the line of the tab that is on sits on the row's bottom edge.
        button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        self._group.addButton(button)
        self._layout.insertWidget(len(self.tabs), button)
        self._buttons_at += 1
        self.tabs[key] = button
        self._icons[key] = icon
        if len(self.tabs) == 1:
            button.setChecked(True)
        self._refresh_icons()
        return button

    def set_text(self, key: str, text: str) -> None:
        self.tabs[key].setText(text)

    def set_current(self, key: str) -> None:
        self.tabs[key].setChecked(True)

    def current(self) -> str:
        return next((key for key, button in self.tabs.items() if button.isChecked()), "")

    def add_button(self, widget: W) -> W:
        """A widget on the right of the row (``ViewControls``' "Ordenar" and "Grade | Lista")."""
        self._layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        return widget

    def _on_toggled(self, button, on: bool) -> None:
        if on:
            self.current_changed.emit(next(k for k, b in self.tabs.items() if b is button))

    def _refresh_icons(self, *_args) -> None:
        for key, button in self.tabs.items():
            button.setIcon(self.theme.icon(self._icons[key], "text_muted", "text", TAB_ICON_PX))
