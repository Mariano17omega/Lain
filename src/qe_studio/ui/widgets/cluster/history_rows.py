"""The rows of the run history (spec 137 R3): two or three lines of text, painted.

The first line is the seal of the state, the job's name in mono and the date on the right; the second,
the folder in mono. A failure has a third, in the colour of errors: the reason the history keeps and,
when the local copy of the file that judged it exists, the link "Abrir {arquivo}". ``row_geometry`` is
the one arithmetic of both the painting and the link's hit-test, so a click cannot drift from what is
drawn. The list emits ``link_activated`` for a click on a link and leaves the row as it was (no
selection change, no ``itemClicked``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QModelIndex, QPoint, QRect, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QFontMetrics, QMouseEvent, QPainter, QPen
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from ....core.remote.history import dates
from ....core.remote.history.store import FAILED, Run
from ....i18n import _
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ..painting import badge_height, badge_width, mono_font, paint_badge, ui_font
from .run_texts import BADGE_TOKEN, badge_text

ID_ROLE = Qt.ItemDataRole.UserRole
ROW_ROLE = Qt.ItemDataRole.UserRole + 1
PAD_X, PAD_Y, GAP, LINE_GAP = 8, 7, 8, 3  # px at scale 1
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
SLACK = 2  # px: what the painter's metrics may round up over QFontMetrics'


@dataclass(frozen=True)
class RowView:
    """What a row shows: the run, its folder below ``paths.remote_root``, the reason of a failure
    ("" for none) and the local copy of the file that judged it (None: no link)."""

    run: Run
    folder: str
    reason: str = ""
    log: Path | None = None

    @property
    def failed(self) -> bool:
        return self.run.status == FAILED and bool(self.reason)

    @property
    def link_text(self) -> str:
        """ "Abrir {arquivo}", or "" when there is no local copy to open."""
        if not self.failed or self.log is None:
            return ""
        return _("Abrir {file}").format(file=self.log.name)

    @property
    def date(self) -> str:
        run = self.run
        return dates.short(dates.latest(run.ended_at, run.started_at, run.submitted_at))


def name_font() -> QFont:
    return mono_font(12, QFont.Weight.Bold)


def meta_font() -> QFont:
    return mono_font(11)


def reason_font() -> QFont:
    return ui_font(11)


def link_font() -> QFont:
    font = mono_font(11)
    font.setUnderline(True)
    return font


@dataclass(frozen=True)
class RowGeometry:
    first: QRect  # the seal, the name and the date
    second: QRect  # the folder
    third: QRect | None  # the reason and the link of a failure
    reason: QRect | None  # where the reason goes, the link's room left out
    link: QRect | None


def _line_heights(row: RowView) -> list[int]:
    first = max(
        badge_height(), QFontMetrics(name_font()).height(), QFontMetrics(meta_font()).height()
    )
    heights = [first, QFontMetrics(meta_font()).height()]
    if row.failed:
        heights.append(
            max(QFontMetrics(reason_font()).height(), QFontMetrics(link_font()).height())
        )
    return heights


def row_height(row: RowView) -> int:
    heights = _line_heights(row)
    return 2 * scaled(PAD_Y) + sum(heights) + (len(heights) - 1) * scaled(LINE_GAP)


def row_geometry(rect: QRect, row: RowView) -> RowGeometry:
    """Where each line of ``row`` goes inside ``rect``."""
    left, width = rect.left() + scaled(PAD_X), rect.width() - 2 * scaled(PAD_X)
    top = rect.top() + scaled(PAD_Y)
    lines: list[QRect] = []
    for height in _line_heights(row):
        lines.append(QRect(left, top, max(0, width), height))
        top += height + scaled(LINE_GAP)
    third = lines[2] if len(lines) > 2 else None
    reason = link = None
    if third is not None:
        link_text = row.link_text
        link_width = (
            QFontMetrics(link_font()).horizontalAdvance(link_text) + SLACK if link_text else 0
        )
        room = max(0, third.width() - (link_width + scaled(GAP) if link_text else 0))
        used = min(room, QFontMetrics(reason_font()).horizontalAdvance(row.reason) + SLACK)
        reason = QRect(third.left(), third.top(), used, third.height())
        if link_text:
            start = third.left() + used + scaled(GAP)
            link = QRect(
                start, third.top(), min(link_width, third.right() - start + 1), third.height()
            )
    return RowGeometry(lines[0], lines[1], third, reason, link)


class HistoryRowDelegate(QStyledItemDelegate):
    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme = theme

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        row = index.data(ROW_ROLE)
        if not isinstance(row, RowView):
            return super().sizeHint(option, index)
        return QSize(option.rect.width(), row_height(row))

    def paint(
        self, painter: QPainter | None, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        row = index.data(ROW_ROLE)
        if painter is None or not isinstance(row, RowView):
            return
        theme, rect, state = self.theme, option.rect, option.state
        painter.save()
        if state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, theme.color("accent_soft"))
        elif state & QStyle.StateFlag.State_MouseOver:
            painter.fillRect(rect, theme.color("hover"))
        painter.setPen(QPen(theme.color("border"), 1))
        painter.drawLine(rect.left(), rect.bottom(), rect.right(), rect.bottom())
        if state & QStyle.StateFlag.State_HasFocus:  # the keyboard focus ring (spec 19 R4.2)
            painter.setPen(QPen(theme.color("focus_ring"), 2))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))
        geometry = row_geometry(rect, row)
        self._first_line(painter, geometry.first, row)
        painter.setFont(meta_font())
        painter.setPen(theme.color("text_meta"))
        self._text(painter, geometry.second, row.folder, Qt.TextElideMode.ElideMiddle)
        if geometry.reason is not None:
            painter.setFont(reason_font())
            painter.setPen(theme.color("error"))
            self._text(painter, geometry.reason, row.reason, Qt.TextElideMode.ElideRight)
        if geometry.link is not None:
            painter.setFont(link_font())
            painter.setPen(theme.color("error"))
            self._text(painter, geometry.link, row.link_text, Qt.TextElideMode.ElideRight)
        painter.restore()

    def _first_line(self, painter: QPainter, line: QRect, row: RowView) -> None:
        status = row.run.status
        seal = badge_text(status)
        seal_right = line.left() + badge_width(seal)
        token = BADGE_TOKEN.get(status)
        paint_badge(painter, seal_right, line.center().y() + 0.5, seal, self.theme, token)
        seal_end = seal_right + scaled(GAP)
        painter.setFont(meta_font())
        date_width = painter.fontMetrics().horizontalAdvance(row.date)
        date = QRect(line.right() - date_width, line.top(), date_width + 1, line.height())
        painter.setPen(self.theme.color("text_meta"))
        painter.drawText(date, RIGHT, row.date)
        name = QRect(
            int(seal_end),
            line.top(),
            max(0, date.left() - scaled(GAP) - int(seal_end)),
            line.height(),
        )
        painter.setFont(name_font())
        painter.setPen(self.theme.color("text"))
        self._text(painter, name, row.run.job_name, Qt.TextElideMode.ElideMiddle)

    @staticmethod
    def _text(painter: QPainter, rect: QRect, text: str, mode: Qt.TextElideMode) -> None:
        shown = painter.fontMetrics().elidedText(text, mode, rect.width())
        painter.drawText(rect, LEFT, shown)


class HistoryList(QListWidget):
    """The rows; a click on a row's link opens its file instead of the row."""

    link_activated = pyqtSignal(object)  # the RowView whose link was clicked

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("historyList")
        self.setItemDelegate(HistoryRowDelegate(theme, self))
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setUniformItemSizes(False)
        self.setMouseTracking(True)
        self._pressed_link: RowView | None = None

    def row_of(self, item: QListWidgetItem | None) -> RowView | None:
        row = item.data(ROW_ROLE) if item is not None else None
        return row if isinstance(row, RowView) else None

    def link_rect(self, item: QListWidgetItem) -> QRect | None:
        """Where the link of ``item`` is drawn, in the viewport's coordinates; None without one."""
        row = self.row_of(item)
        if row is None:
            return None
        return row_geometry(self.visualItemRect(item), row).link

    def link_at(self, pos: QPoint) -> RowView | None:
        item = self.itemAt(pos)
        rect = self.link_rect(item) if item is not None else None
        return self.row_of(item) if rect is not None and rect.contains(pos) else None

    def mousePressEvent(self, e: QMouseEvent | None) -> None:
        if e is not None and e.button() == Qt.MouseButton.LeftButton:
            self._pressed_link = self.link_at(e.position().toPoint())
            if self._pressed_link is not None:
                e.accept()
                return
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e: QMouseEvent | None) -> None:
        pressed, self._pressed_link = self._pressed_link, None
        if e is not None and pressed is not None:
            if (
                e.button() == Qt.MouseButton.LeftButton
                and self.link_at(e.position().toPoint()) == pressed
            ):
                self.link_activated.emit(pressed)
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def mouseMoveEvent(self, e: QMouseEvent | None) -> None:
        if e is not None:
            over = self.link_at(e.position().toPoint()) is not None
            viewport = self.viewport()
            if viewport is not None:
                if over:
                    viewport.setCursor(Qt.CursorShape.PointingHandCursor)
                else:
                    viewport.unsetCursor()
        super().mouseMoveEvent(e)
