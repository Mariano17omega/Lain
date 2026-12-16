"""The tabs of step 2 as a segmented control (spec 139 R4): it mirrors a ``QTabWidget`` whose own
bar is hidden, in both directions, so the control can sit on the dialog's line with "Padrão |
Avançado"."""

from __future__ import annotations

from collections.abc import Collection

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QTabWidget, QWidget

from ...theme.manager import ThemeManager
from ...widgets.segmented import SegmentedControl

ICON_PX = 14


class TabSegments(SegmentedControl):
    def __init__(
        self,
        theme: ThemeManager,
        tabs: QTabWidget,
        files: Collection[QWidget],
        parent: QWidget | None = None,
    ):
        """``files``: the pages that are a generated file, whose segment has the file's icon."""
        super().__init__(parent, wrap=True)
        self.theme, self.tab_widget = theme, tabs
        self._with_icon: list[str] = []
        for index in range(tabs.count()):
            button = self.add(str(index), "")
            if tabs.widget(index) in files:
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self._with_icon.append(str(index))
        bar = tabs.tabBar()
        assert bar is not None
        bar.hide()
        self._refresh_icons()
        self.sync()
        self.toggled.connect(self._on_picked)
        tabs.currentChanged.connect(self._follow)
        theme.theme_changed.connect(self._refresh_icons)

    def sync(self) -> None:
        """Take the labels and what is shown from the tabs (a file's name can change, a tab of
        fields can hide)."""
        for index in range(self.tab_widget.count()):
            button = self.buttons[str(index)]
            button.setText(self.tab_widget.tabText(index))
            button.setVisible(self.tab_widget.isTabVisible(index))
        self._follow(self.tab_widget.currentIndex())
        self.updateGeometry()

    def _follow(self, index: int) -> None:
        if str(index) in self.buttons:
            self.set_checked(str(index))

    def _on_picked(self, key: str, on: bool) -> None:
        if on:
            self.tab_widget.setCurrentIndex(int(key))

    def _refresh_icons(self, *_args) -> None:
        for key in self._with_icon:
            self.buttons[key].setIcon(self.theme.icon("description", "text_muted", None, ICON_PX))
