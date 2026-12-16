"""One figure as a thumbnail (spec 135 R2-R5), painted: the paper with the picture, or a dashed frame
with ⚡ (not generated) or a lock (unavailable), the ``stale`` dot, the label and, while pointed at or
while something is selected, the selection box.

``ThumbShape`` is where it is: the "Gráficos" grid, its list, or the strip under a figure.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum

from PyQt6.QtCore import QPointF, QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QImage, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from ....core.plotting.gallery import FigureEntry
from ....core.plotting.thumbs import FigureState, Thumb
from ....i18n import _
from ...theme.manager import ThemeManager
from ..common import set_variant

CELL_MIN = 84  # the narrowest column of the grid
GAP = 8
PAD = 4
LABEL_GAP = 4
LIST_PAPER = 44
STRIP_WIDTH = 76
CHECK = 16
DOT = 8


class ThumbShape(Enum):
    CELL = "cell"
    ROW = "row"
    STRIP = "strip"


class Thumbnail(QWidget):
    clicked = pyqtSignal(str)  # the figure's kind: open it
    pick_toggled = pyqtSignal(str)  # select or unselect it

    def __init__(
        self,
        theme: ThemeManager,
        entry: FigureEntry,
        shape: ThumbShape = ThumbShape.CELL,
        parent: QWidget | None = None,
        *,
        pickable: bool = True,  # False: no selection box (the "Grids" window, the strip)
    ):
        super().__init__(parent)
        set_variant(self, "thumb")
        self.theme, self.kind, self.shape = theme, entry.kind, shape
        self.pickable = pickable and shape is not ThumbShape.STRIP
        self.current = False  # the figure on view
        self.picked = False
        self.picking = False  # something is selected: every box shows
        self._hover = False
        self._image = QImage()
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if shape is ThumbShape.STRIP:
            self.setFixedWidth(STRIP_WIDTH)
        else:
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.set_entry(entry)
        theme.theme_changed.connect(self._on_theme_changed)

    @property
    def state(self) -> FigureState:
        return self.entry.thumb.state

    @property
    def available(self) -> bool:
        return self.state is not FigureState.UNAVAILABLE

    def set_entry(self, entry: FigureEntry) -> None:
        self.entry = entry
        self._image = QImage()
        if entry.thumb.png:
            self._image.loadFromData(entry.thumb.png)
        notes = {
            FigureState.NONE: _("ainda não gerada: clique para gerar"),
            FigureState.STALE: _("desatualizada"),
            FigureState.UNAVAILABLE: _("indisponível"),
        }
        tip = entry.name
        if note := notes.get(self.state):
            tip = f"{tip}\n{note}"
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if self.available else Qt.CursorShape.ArrowCursor
        )
        self.updateGeometry()
        self.update()

    def set_thumb(self, thumb: Thumb) -> None:
        if self.available:
            self.set_entry(FigureEntry(self.kind, self.entry.label, self.entry.name, thumb))

    def set_marks(self, current: bool, picked: bool, picking: bool) -> None:
        if (current, picked, picking) != (self.current, self.picked, self.picking):
            self.current, self.picked, self.picking = current, picked, picking
            self.update()

    # -- sizes --------------------------------------------------------------------------------
    def height_at(self, width: int) -> int:
        line = self.fontMetrics().height()
        if self.shape is ThumbShape.ROW:
            return max(LIST_PAPER * 3 // 4, line) + 6
        return (width - 2 * PAD) * 3 // 4 + LABEL_GAP + line + 2 * PAD

    def sizeHint(self) -> QSize:
        width = STRIP_WIDTH if self.shape is ThumbShape.STRIP else CELL_MIN
        return QSize(width, self.height_at(width))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paper_rect(self) -> QRect:
        if self.shape is ThumbShape.ROW:
            height = LIST_PAPER * 3 // 4
            return QRect(6, (self.height() - height) // 2, LIST_PAPER, height)
        width = self.width() - 2 * PAD
        return QRect(PAD, PAD, width, width * 3 // 4)

    def check_rect(self) -> QRect:
        """The selection box, empty where there is none (see ``pickable``, an unavailable
        figure)."""
        if not self.pickable or not self.available:
            return QRect()
        if self.shape is ThumbShape.ROW:
            return QRect(self.width() - CHECK - 6, (self.height() - CHECK) // 2, CHECK, CHECK)
        return QRect(7, 7, CHECK, CHECK)

    # -- input --------------------------------------------------------------------------------
    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        position = event.position().toPoint()
        if not self.rect().contains(position):
            return
        ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        self.activate(pick=ctrl or self.check_rect().contains(position))

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activate(pick=bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier))
        else:
            super().keyPressEvent(event)

    def activate(self, pick: bool = False) -> None:
        if not self.available:
            return
        if pick and self.pickable:
            self.pick_toggled.emit(self.kind)
        else:
            self.clicked.emit(self.kind)

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()

    def _on_theme_changed(self, _name: str) -> None:
        self.update()

    # -- painting -----------------------------------------------------------------------------
    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if not self.available:
            painter.setOpacity(0.4 if self.shape is ThumbShape.STRIP else 0.55)
        self._paint_frame(painter)
        paper = self.paper_rect()
        self._paint_paper(painter, paper)
        self._paint_label(painter, paper)
        if self.state is FigureState.STALE:
            self._paint_dot(painter, paper)
        box = self.check_rect()
        if not box.isEmpty() and (self._hover or self.picking or self.hasFocus()):
            self._paint_check(painter, box)
        painter.end()

    def _paint_frame(self, painter: QPainter) -> None:
        color = self.theme.color
        fill, border, width = None, None, 1.0
        if self._hover and self.available:
            fill = color("hover")
        if self.current:
            fill, border = color("accent_soft"), color("accent_border")
        if self.picked:
            border = color("accent")
        if self.shape is ThumbShape.STRIP:
            fill, width = None, 1.5
            border = color("accent") if self.current else None
            if border is None and self._hover and self.available:
                border = color("border_strong")
        if self.hasFocus():
            border = color("accent")
        painter.setPen(QPen(border, width) if border else Qt.PenStyle.NoPen)
        painter.setBrush(fill if fill else Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75), 7, 7)

    def _paint_paper(self, painter: QPainter, paper: QRect) -> None:
        color = self.theme.color
        frame = QRectF(paper).adjusted(0.5, 0.5, -0.5, -0.5)
        if not self._image.isNull():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color("thumb_paper"))
            painter.drawRoundedRect(frame, 4, 4)
            size = self._image.size().scaled(paper.size(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRect(0, 0, size.width(), size.height())
            target.moveCenter(paper.center())
            corners = QPainterPath()
            corners.addRoundedRect(frame, 4, 4)
            painter.save()
            painter.setClipPath(corners)  # the picture is square: its corners stay inside
            painter.drawImage(target, self._image)
            painter.restore()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(color("border"), 1))
            painter.drawRoundedRect(frame, 4, 4)
            return
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(color("border_strong"), 1, Qt.PenStyle.DashLine))
        painter.drawRoundedRect(frame, 4, 4)
        if self.shape is ThumbShape.STRIP and not self.available:
            return
        icon = "bolt" if self.available else "lock"
        size = min(18, paper.height() - 4)
        pixmap = self.theme.pixmap(icon, "text_muted", size)
        painter.drawPixmap(
            QPointF(paper.center().x() - size / 2, paper.center().y() - size / 2), pixmap
        )

    def _paint_label(self, painter: QPainter, paper: QRect) -> None:
        metrics = self.fontMetrics()
        token = "text_secondary"
        if self.shape is ThumbShape.STRIP:
            token = "accent_text" if self.current else "text_muted"
        painter.setPen(self.theme.color(token))
        if self.shape is ThumbShape.ROW:
            left = paper.right() + 8
            area = QRect(left, 0, self.width() - left - CHECK - 22, self.height())
            align, text = Qt.AlignmentFlag.AlignLeft, self.entry.name
        else:
            top = paper.bottom() + LABEL_GAP
            area = QRect(PAD, top, self.width() - 2 * PAD, metrics.height())
            align, text = Qt.AlignmentFlag.AlignHCenter, self.entry.label
        shown = metrics.elidedText(text, Qt.TextElideMode.ElideRight, area.width())
        painter.drawText(area, align | Qt.AlignmentFlag.AlignVCenter, shown)

    def _paint_dot(self, painter: QPainter, paper: QRect) -> None:
        color = self.theme.color
        if self.shape is ThumbShape.ROW:  # beside the name, at the right
            center = QPointF(self.width() - CHECK - 14, self.height() / 2)
            painter.setPen(Qt.PenStyle.NoPen)
        else:
            center = QPointF(paper.right() - 3, paper.top() + 5)
            painter.setPen(QPen(color("thumb_paper"), 2))
        painter.setBrush(color("stale"))
        painter.drawEllipse(center, DOT / 2, DOT / 2)

    def _paint_check(self, painter: QPainter, box: QRect) -> None:
        color = self.theme.color
        frame = QRectF(box).adjusted(0.75, 0.75, -0.75, -0.75)
        painter.setPen(QPen(color("accent" if self.picked else "text_muted"), 1.5))
        painter.setBrush(color("accent" if self.picked else "thumb_paper"))
        painter.drawRoundedRect(frame, 4, 4)
        if self.picked:
            painter.drawPixmap(box.topLeft() + QPointF(2, 2).toPoint(), self._tick())

    def _tick(self):
        return self.theme.pixmap("check", "primary_fg", CHECK - 4)


class ThumbGrid(QWidget):
    """Thumbnails in as many equal columns as fit (at least ``CELL_MIN`` wide), or one per row."""

    def __init__(
        self, thumbs: Sequence[Thumbnail], as_list: bool = False, parent: QWidget | None = None
    ):
        super().__init__(parent)
        self.thumbs = list(thumbs)
        self.as_list = as_list
        for thumb in self.thumbs:
            thumb.setParent(self)
        self._arrange()

    def minimumSizeHint(self) -> QSize:
        return QSize(CELL_MIN, self.minimumHeight())

    def resizeEvent(self, event) -> None:
        self._arrange()

    def showEvent(self, event) -> None:
        self._arrange()  # the fonts of the QSS are in effect now

    def _arrange(self) -> None:
        width = max(self.width(), CELL_MIN)
        gap = 2 if self.as_list else GAP
        columns = 1 if self.as_list else max(1, (width + gap) // (CELL_MIN + gap))
        cell = (width - gap * (columns - 1)) // columns
        y, row_height = 0, 0
        for index, thumb in enumerate(self.thumbs):
            column = index % columns
            if column == 0 and index:
                y, row_height = y + row_height + gap, 0
            height = thumb.height_at(cell)
            thumb.setGeometry(column * (cell + gap), y, cell, height)
            row_height = max(row_height, height)
        total = y + row_height
        if total != self.minimumHeight() or total != self.maximumHeight():
            self.setFixedHeight(total)
