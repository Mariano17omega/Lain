"""The left column of the "Grids" window (spec 136 R1, R4): the − value + of rows and columns, and
the list of saved grids."""

from __future__ import annotations

from collections.abc import Sequence

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from ....i18n import _
from ...theme.manager import ThemeManager
from ..common import IconButton, set_variant

ICON_PX = 14


class CountStepper(QWidget):
    """A label over − value +. A button only asks (``stepped``, with the value it would be): the
    owner answers with ``set_value``, so a refused change never shows."""

    stepped = pyqtSignal(int)

    def __init__(
        self,
        theme: ThemeManager,
        label: str,
        minimum: int,
        maximum: int,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.minimum, self.maximum, self.value = minimum, maximum, minimum
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        column.addWidget(set_variant(QLabel(label), "fieldLabel"))
        row = QHBoxLayout()
        row.setSpacing(6)
        self.less = IconButton(
            theme, "remove", _("Menos: {label}").format(label=label), size=ICON_PX
        )
        self.more = IconButton(theme, "add", _("Mais: {label}").format(label=label), size=ICON_PX)
        self.shown = set_variant(QLabel(), "gridCount")
        self.shown.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.less)
        row.addWidget(self.shown, 1)
        row.addWidget(self.more)
        column.addLayout(row)
        self.less.clicked.connect(self._on_less)
        self.more.clicked.connect(self._on_more)
        self.set_value(minimum)

    def set_value(self, value: int) -> None:
        self.value = value
        self.shown.setText(str(value))
        self.less.setEnabled(value > self.minimum)
        self.more.setEnabled(value < self.maximum)

    def _on_less(self) -> None:
        self.stepped.emit(self.value - 1)

    def _on_more(self) -> None:
        self.stepped.emit(self.value + 1)


class SavedGrids(QListWidget):
    """The saved grids of the project; a click (or Enter) asks for one."""

    chosen = pyqtSignal(str)

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("savedGrids")
        self.theme = theme
        self.setIconSize(QSize(ICON_PX, ICON_PX))
        self.itemClicked.connect(self._choose)

    def show_names(self, names: Sequence[str], current: str | None) -> None:
        self.clear()
        for name in names:
            item = QListWidgetItem(
                self.theme.icon("dashboard", "text_muted", "text", ICON_PX), name
            )
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.addItem(item)
            if name == current:
                self.setCurrentItem(item)
        if not names:
            item = QListWidgetItem(_("Nenhuma grade salva"))
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.addItem(item)
        elif current not in names:
            self.setCurrentRow(-1)

    def names(self) -> list[str]:
        items = (self.item(row) for row in range(self.count()))
        return [n for i in items if i is not None and (n := i.data(Qt.ItemDataRole.UserRole))]

    def keyPressEvent(self, event) -> None:
        # Enter opens the grid: left alone it would go on to the window's "Gerar".
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if item := self.currentItem():
                self._choose(item)
        else:
            super().keyPressEvent(event)

    def _choose(self, item: QListWidgetItem) -> None:
        if name := item.data(Qt.ItemDataRole.UserRole):
            self.chosen.emit(name)
