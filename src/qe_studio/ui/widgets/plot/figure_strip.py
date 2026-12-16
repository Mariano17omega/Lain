"""The strip of thumbnails under the figure of a folder with several (spec 135 R5): the folder's
name, a chip "Todas" and one per group, "Recolher", and the thumbnails by group with the figure on
view marked. A chip filters it, and opens it when collapsed. It only shows: ``FigureStrips`` fills it.
"""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ....core.plotting.gallery import FigureGroup, FolderFigures
from ....core.plotting.thumbs import Thumb
from ....i18n import _
from ...theme.manager import ThemeManager
from ..common import clear_layout, set_variant
from .thumb import Thumbnail, ThumbShape

ICON_PX = 14
ALL = -1  # the filter "Todas"


class FigureStrip(QWidget):
    figure_requested = pyqtSignal(str)
    open_toggled = pyqtSignal(bool)  # the user opened or collapsed it

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        set_variant(self, "figureStrip")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.theme = theme
        self.data: FolderFigures | None = None
        self.current = ""
        self.is_open = True
        self.filtered = ALL
        self.thumbs: dict[str, Thumbnail] = {}
        self.chips: dict[int, QToolButton] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        head = QHBoxLayout()
        head.setContentsMargins(10, 4, 10, 4)
        head.setSpacing(8)
        self.icon = QLabel()
        self.name = set_variant(QLabel(), "stripFolder")
        head.addWidget(self.icon)
        head.addWidget(self.name)
        self.chip_row = QHBoxLayout()
        self.chip_row.setContentsMargins(2, 0, 0, 0)
        self.chip_row.setSpacing(4)
        head.addLayout(self.chip_row)
        head.addStretch(1)
        self.toggle = set_variant(QToolButton(), "stripToggle")
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setIconSize(QSize(ICON_PX, ICON_PX))
        head.addWidget(self.toggle)
        layout.addLayout(head)

        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content = set_variant(QWidget(), "stripRow")
        self.row = QHBoxLayout(self.content)
        self.row.setContentsMargins(10, 0, 10, 8)
        self.row.setSpacing(14)
        self.area.setWidget(self.content)
        layout.addWidget(self.area)

        self._filters = QButtonGroup(self)
        self.toggle.clicked.connect(self._toggle)
        theme.theme_changed.connect(self._refresh_icons)
        self._refresh_icons()
        self.hide()  # until it knows the folder has several figures

    def set_data(self, data: FolderFigures) -> None:
        if data == self.data:
            return
        rebuild_chips = self.data is None or [g.name for g in self.data.groups] != [
            g.name for g in data.groups
        ]
        self.data = data
        self.name.setText(data.folder.name)
        if rebuild_chips:
            self._build_chips()
        self._build_row()
        self.setVisible(len(data.figures()) > 1)

    def set_thumb(self, kind: str, thumb: Thumb) -> None:
        if self.data is not None:
            self.data = self.data.with_thumb(kind, thumb)
        if widget := self.thumbs.get(kind):
            widget.set_thumb(thumb)

    def set_current(self, kind: str) -> None:
        self.current = kind
        for name, thumb in self.thumbs.items():
            thumb.set_marks(name == kind, False, False)
        if thumb := self.thumbs.get(kind):
            self.area.ensureWidgetVisible(thumb)

    def set_open(self, open_: bool) -> None:
        self.is_open = open_
        self.area.setVisible(open_)
        self.toggle.setText(_("Recolher") if open_ else _("Mostrar"))
        self._refresh_icons()

    def _toggle(self) -> None:
        self.set_open(not self.is_open)
        self.open_toggled.emit(self.is_open)

    def _build_chips(self) -> None:
        for chip in self.chips.values():
            self._filters.removeButton(chip)
        clear_layout(self.chip_row)
        self.chips, self.filtered = {}, ALL
        assert self.data is not None
        named = [(i, g.name) for i, g in enumerate(self.data.groups) if g.name]
        if not named:
            return
        for index, text in [(ALL, _("Todas")), *named]:
            chip = set_variant(QToolButton(), "stripChip")
            chip.setText(text)
            chip.setCheckable(True)
            chip.setChecked(index == ALL)
            chip.setProperty("group", index)
            self._filters.addButton(chip)
            chip.clicked.connect(self._on_chip)
            self.chip_row.addWidget(chip)
            self.chips[index] = chip

    def _on_chip(self) -> None:
        chip = self.sender()
        if not isinstance(chip, QToolButton):
            return
        self.filtered = int(chip.property("group"))
        self._build_row()
        if not self.is_open:
            self.set_open(True)
            self.open_toggled.emit(True)

    def _build_row(self) -> None:
        clear_layout(self.row)
        self.thumbs = {}
        assert self.data is not None
        for index, group in enumerate(self.data.groups):
            if self.filtered in (ALL, index):
                self.row.addWidget(self._group(group))
        self.row.addStretch(1)
        self.set_current(self.current)
        self.content.adjustSize()
        bar = self.area.horizontalScrollBar()
        assert bar is not None
        self.area.setFixedHeight(self.content.sizeHint().height() + bar.sizeHint().height())
        self.set_open(self.is_open)

    def _group(self, group: FigureGroup) -> QWidget:
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(3)
        if group.name:
            title = QHBoxLayout()
            title.setSpacing(4)
            if group.reason:
                lock = QLabel()
                lock.setPixmap(self.theme.pixmap("lock", "text_muted", 12))
                lock.setToolTip(group.reason)
                title.addWidget(lock)
            title.addWidget(set_variant(QLabel(group.name), "stripGroup"))
            title.addStretch(1)
            column.addLayout(title)
        row = QHBoxLayout()
        row.setSpacing(6)
        for entry in group.figures:
            thumb = Thumbnail(self.theme, entry, ThumbShape.STRIP)
            thumb.clicked.connect(self.figure_requested)
            self.thumbs[entry.kind] = thumb
            row.addWidget(thumb, 0, Qt.AlignmentFlag.AlignBottom)
        row.addStretch(1)
        column.addLayout(row)
        return box

    def _refresh_icons(self, *_args) -> None:
        self.icon.setPixmap(self.theme.pixmap("dashboard", "text_muted", ICON_PX))
        name = "expand_more" if self.is_open else "unfold_less"
        self.toggle.setIcon(self.theme.icon(name, "text_muted", size=ICON_PX))
