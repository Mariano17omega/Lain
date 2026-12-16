"""The body of the "Gráficos" tab (spec 135 R3, R4): the containers by the folder above them, in a
scroll, and the bar of the selected figures at the foot. It only lays out: ``GalleryController``
fills it.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ....core.plotting.gallery import FolderFigures, container_order, folder_above
from ....i18n import _
from ...theme.manager import ThemeManager
from ..common import IconButton, clear_layout, set_variant
from .gallery_card import GalleryCard

ICON_PX = 14


class SelectionBar(QWidget):
    compose_requested = pyqtSignal()  # "Montar grade" (spec 136 R5)
    export_requested = pyqtSignal()
    clear_requested = pyqtSignal()

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        set_variant(self, "selectionBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(8)
        label = set_variant(QLabel(_("Selecionadas")), "galleryMuted")
        row.addWidget(label)
        row.addStretch(1)
        self.compose = set_variant(QPushButton(_("Montar grade")), "selectionButton")
        self.compose.setIcon(theme.icon("dashboard", "text_secondary", "text", ICON_PX))
        self.compose.setIconSize(QSize(ICON_PX, ICON_PX))
        self.export = IconButton(
            theme, "download", _("Exportar as geradas para plots/"), "headerButton", size=ICON_PX
        )
        self.clear = IconButton(theme, "close", _("Limpar a seleção"), size=ICON_PX)
        row.addWidget(self.compose)
        row.addWidget(self.export)
        row.addWidget(self.clear)
        self.compose.clicked.connect(self.compose_requested)
        self.export.clicked.connect(self.export_requested)
        self.clear.clicked.connect(self.clear_requested)
        self.hide()


class _ParentLine(QWidget):
    """The folder above the containers that follow: icon, name and a rule."""

    def __init__(self, theme: ThemeManager, name: str, tip: str, parent: QWidget | None = None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 12, 4, 0)
        row.setSpacing(6)
        icon = QLabel()
        icon.setPixmap(theme.pixmap("folder", "text_muted", ICON_PX))
        self.label = set_variant(QLabel(name.upper()), "galleryParent")
        self.label.setToolTip(tip)
        rule = set_variant(QFrame(), "galleryRule")
        rule.setFixedHeight(1)
        row.addWidget(icon)
        row.addWidget(self.label)
        row.addWidget(rule, 1)


class GalleryPanel(QWidget):
    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("gallery")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.theme = theme
        self.cards: dict[Path, GalleryCard] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("galleryContent")
        column = QVBoxLayout(content)
        column.setContentsMargins(8, 6, 8, 16)
        column.setSpacing(8)
        self.notice = set_variant(QLabel(), "galleryMuted")
        self.notice.setWordWrap(True)
        self.notice.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.scope = set_variant(QLabel(), "galleryMuted")
        self.scope.setWordWrap(True)
        column.addWidget(self.scope)
        column.addWidget(self.notice)
        self.list = QVBoxLayout()
        self.list.setSpacing(8)
        column.addLayout(self.list)
        column.addStretch(1)
        self.area.setWidget(content)
        layout.addWidget(self.area, 1)
        self.selection = SelectionBar(theme)
        layout.addWidget(self.selection)

    def minimumSizeHint(self) -> QSize:
        return QSize(120, 120)

    def set_notice(self, text: str) -> None:
        self.notice.setText(text)
        self.notice.setVisible(bool(text))

    def set_scope_line(self, text: str, tooltip: str) -> None:
        """The folder the containers are of (spec 143 R2)."""
        self.scope.setText(text)
        self.scope.setToolTip(tooltip)

    def show_folders(self, folders: list[FolderFigures], root: Path) -> list[GalleryCard]:
        """The containers of ``folders`` (in order), under a line naming the folder above each run
        of them. A container already there keeps what it shows; returns the new ones."""
        wanted = {data.folder: data for data in folders}
        for folder in [f for f in self.cards if f not in wanted]:
            self.cards.pop(folder).deleteLater()
        new: list[GalleryCard] = []
        clear_layout(self.list, keep=list(self.cards.values()))
        above: Path | None = None
        for data in sorted(folders, key=lambda d: container_order(d.folder, root)):
            parent = folder_above(data.folder, root)
            if parent != above:
                above = parent
                name = parent.name if parent == root else parent.relative_to(root).as_posix()
                self.list.addWidget(_ParentLine(self.theme, name, str(parent)))
            card = self.cards.get(data.folder)
            if card is None:
                card = self.cards[data.folder] = GalleryCard(self.theme, data)
                new.append(card)
            elif card.data != data:
                card.set_data(data)
            self.list.addWidget(card)
        return new

    def reveal(self, folder: Path) -> None:
        """Scroll so that the container of ``folder`` is in view."""
        card = self.cards.get(folder)
        if card is None:
            return
        content = self.area.widget()
        assert content is not None
        if layout := content.layout():
            layout.activate()  # an opened container has its height only after the layout
        content.adjustSize()
        bar = self.area.verticalScrollBar()
        assert bar is not None
        bar.setValue(card.mapTo(content, card.rect().topLeft()).y() - 8)
