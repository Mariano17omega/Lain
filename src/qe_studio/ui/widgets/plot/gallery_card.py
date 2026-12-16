"""The container of one folder in the "Gráficos" tab (spec 135 R3): a header (arrow, folder name,
``stale`` dot, badges, "Abrir no workspace") and, open, its groups of thumbnails. The body is built
only while open. It decides nothing: ``GalleryController`` opens, picks and remembers.
"""

from __future__ import annotations

from collections.abc import Set
from functools import partial
from pathlib import Path

from PyQt6.QtCore import QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ....core.plotting.gallery import Badge, FigureGroup, FolderFigures
from ....core.plotting.thumbs import Thumb
from ....i18n import _
from ...theme.manager import ThemeManager
from ..common import IconButton, clear_layout, set_variant
from ..elided_label import ElidedLabel
from ..painting import badge_rect, paint_badge
from ..status_dot import StatusDot
from .thumb import ThumbGrid, Thumbnail, ThumbShape

ARROW_PX = 14


class ClickRow(QWidget):
    """A header row clicked as a whole (and with Enter or Space)."""

    clicked = pyqtSignal()

    def __init__(self, variant: str, parent: QWidget | None = None):
        super().__init__(parent)
        set_variant(self, variant)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event) -> None:
        left = event.button() == Qt.MouseButton.LeftButton
        if left and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(event)


class _BadgeChip(QWidget):
    def __init__(self, theme: ThemeManager, badge: Badge, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme, self.badge = theme, badge
        self.setToolTip(badge.tooltip)
        self.setAccessibleName(badge.text)
        self.setFixedSize(self.sizeHint())
        theme.theme_changed.connect(self._on_theme_changed)

    def sizeHint(self) -> QSize:
        return badge_rect(0, 0, self.badge.text).size().toSize()

    def _on_theme_changed(self, _name: str) -> None:
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        area = QRectF(self.rect())
        paint_badge(
            painter, area.right(), area.center().y(), self.badge.text, self.theme, self.badge.token
        )
        painter.end()


class _Arrow(QLabel):
    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme, self._open = theme, False
        self.setFixedSize(ARROW_PX, ARROW_PX)
        theme.theme_changed.connect(self._refresh)
        self._refresh()

    def set_open(self, open_: bool) -> None:
        self._open = open_
        self._refresh()

    def _refresh(self, *_args) -> None:
        name = "expand_more" if self._open else "chevron_right"
        self.setPixmap(self.theme.pixmap(name, "text_muted", ARROW_PX))


class GalleryCard(QFrame):
    toggled = pyqtSignal(Path, bool)  # the folder, open now
    open_requested = pyqtSignal(Path)  # "Abrir no workspace"
    figure_requested = pyqtSignal(Path, str)  # a thumbnail clicked, or "Abrir grupo"
    pick_toggled = pyqtSignal(Path, str)
    group_toggled = pyqtSignal(Path, int, bool)  # the group's index, open now

    def __init__(self, theme: ThemeManager, data: FolderFigures, parent: QWidget | None = None):
        super().__init__(parent)
        set_variant(self, "galleryCard")
        self.theme, self.data = theme, data
        self.is_open = False
        self.as_list = False
        self.closed: set[int] = set()  # groups collapsed, by index
        self.picked: set[str] = set()  # kinds of this folder selected
        self.picking = False
        self.current_kind = ""  # the figure on view, when it is this folder's
        self.thumbs: dict[str, Thumbnail] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)

        self.header = ClickRow("galleryHead")
        row = QHBoxLayout(self.header)
        row.setContentsMargins(10, 8, 6, 8)
        row.setSpacing(8)
        self.arrow = _Arrow(theme)
        self.name = ElidedLabel()
        set_variant(self.name, "galleryName")
        self.name.set_full_text(data.folder.name)
        self.name.setMinimumWidth(20)
        self.dot = StatusDot(theme)
        self.dot.setToolTip(_("Há figuras desatualizadas"))
        row.addWidget(self.arrow)
        row.addWidget(self.name)
        row.addWidget(self.dot)
        row.addStretch(1)
        self.badges = QHBoxLayout()
        self.badges.setSpacing(4)
        row.addLayout(self.badges)
        self.open_button = IconButton(theme, "open_in_new", _("Abrir no workspace"), size=14)
        row.addWidget(self.open_button)
        self.header.setToolTip(str(data.folder))
        self.header.setAccessibleName(data.folder.name)
        layout.addWidget(self.header)
        self.body = QWidget()
        self._body = QVBoxLayout(self.body)
        self._body.setContentsMargins(0, 0, 0, 0)
        self._body.setSpacing(0)
        self.body.hide()
        layout.addWidget(self.body)

        self.header.clicked.connect(self._toggle)
        self.open_button.clicked.connect(self._open_in_workspace)
        self._fill_header()

    @property
    def folder(self) -> Path:
        return self.data.folder

    def set_data(self, data: FolderFigures) -> None:
        self.data = data
        self._fill_header()
        self._build()

    def set_thumb(self, kind: str, thumb: Thumb) -> None:
        self.data = self.data.with_thumb(kind, thumb)
        self.dot.setVisible(self.data.stale)
        if widget := self.thumbs.get(kind):
            widget.set_thumb(thumb)

    def set_open(self, open_: bool) -> None:
        if open_ != self.is_open:
            self.is_open = open_
            self.arrow.set_open(open_)
            self.body.setVisible(open_)
            self._build()

    def set_list(self, as_list: bool) -> None:
        if as_list != self.as_list:
            self.as_list = as_list
            self._build()

    def set_closed(self, closed: Set[int]) -> None:
        if set(closed) != self.closed:
            self.closed = set(closed)
            self._build()

    def set_current(self, active: bool, kind: str) -> None:
        """``active``: the workspace's tab is of this folder (its border in ``accent_border``)."""
        if bool(self.property("selected")) != active:
            self.setProperty("selected", active)
            if style := self.style():
                style.unpolish(self)
                style.polish(self)
        self.current_kind = kind if active else ""
        self._mark()

    def set_picked(self, picked: Set[str], picking: bool) -> None:
        self.picked, self.picking = set(picked), picking
        self._mark()

    # -- inside -------------------------------------------------------------------------------
    def _toggle(self) -> None:
        self.set_open(not self.is_open)
        self.toggled.emit(self.folder, self.is_open)

    def _open_in_workspace(self) -> None:
        self.open_requested.emit(self.folder)

    def _fill_header(self) -> None:
        clear_layout(self.badges)
        for badge in self.data.badges:
            self.badges.addWidget(_BadgeChip(self.theme, badge))
        self.dot.setVisible(self.data.stale)

    def _build(self) -> None:
        clear_layout(self._body)
        self.thumbs = {}
        if not self.is_open:
            return
        for index, group in enumerate(self.data.groups):
            self._add_group(index, group)
        self._mark()

    def _add_group(self, index: int, group: FigureGroup) -> None:
        if not group.figures:  # nothing of it was exported
            return
        closed = bool(group.name) and index in self.closed
        if group.name:
            self._body.addWidget(self._group_head(index, group, closed))
        if closed:
            return
        thumbs = []
        for entry in group.figures:
            thumb = Thumbnail(
                self.theme, entry, ThumbShape.ROW if self.as_list else ThumbShape.CELL
            )
            thumb.clicked.connect(partial(self.figure_requested.emit, self.folder))
            thumb.pick_toggled.connect(partial(self.pick_toggled.emit, self.folder))
            self.thumbs[entry.kind] = thumb
            thumbs.append(thumb)
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(16, 4, 10, 10)
        box.addWidget(ThumbGrid(thumbs, self.as_list))
        self._body.addWidget(holder)

    def _group_head(self, index: int, group: FigureGroup, closed: bool) -> QWidget:
        head = ClickRow("galleryGroup")
        row = QHBoxLayout(head)
        row.setContentsMargins(16, 6, 10, 6)
        row.setSpacing(8)
        arrow = _Arrow(self.theme)
        arrow.set_open(not closed)
        row.addWidget(arrow)
        name = ElidedLabel()
        set_variant(name, "galleryGroupName")
        name.set_full_text(group.name)
        name.setMinimumWidth(20)
        row.addWidget(name)
        row.addStretch(1)
        link = set_variant(QPushButton(_("Abrir grupo")), "link")
        link.setCursor(Qt.CursorShape.PointingHandCursor)
        link.clicked.connect(partial(self._open_group, group.figures[0].kind))
        row.addWidget(link)
        head.setAccessibleName(group.name)
        head.clicked.connect(partial(self._toggle_group, index))
        return head

    def _open_group(self, kind: str, *_args) -> None:
        self.figure_requested.emit(self.folder, kind)

    def _toggle_group(self, index: int) -> None:
        open_now = index in self.closed
        self.closed ^= {index}
        self._build()
        self.group_toggled.emit(self.folder, index, open_now)

    def _mark(self) -> None:
        for kind, thumb in self.thumbs.items():
            thumb.set_marks(kind == self.current_kind, kind in self.picked, self.picking)
