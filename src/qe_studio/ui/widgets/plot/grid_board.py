"""The grid of the "Grids" window (spec 136 R2), painted: one cell per position, empty with "+" or
with the picture of its figure (its name when there is none) and its letter. It is the preview.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial

from PyQt6.QtCore import QEvent, QObject, QPointF, QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from ....i18n import _
from ...theme.manager import ThemeManager
from ...theme.scale import scaled

GAP = 6
FOOTER_GAP = 8
MAX_WIDTH = 560  # the whole grid, at the base font
MIN_CELL = 56
ADD_PX = 20
RADIUS = 7


@dataclass(frozen=True)
class BoardCell:
    """What a filled cell shows."""

    name: str  # in place of the picture when there is none, and the tooltip
    png: bytes | None = None
    letter: str = ""  # "a"…, empty with the letters off


class CellButton(QAbstractButton):
    def __init__(self, theme: ThemeManager, row: int, col: int, parent: QWidget):
        super().__init__(parent)
        self.theme, self.row, self.col = theme, row, col
        self.content: BoardCell | None = None
        self.selected = False
        self._image = QImage()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    @property
    def label(self) -> str:
        return _("Célula {row},{col}").format(row=self.row + 1, col=self.col + 1)

    def set_content(self, content: BoardCell | None, selected: bool) -> None:
        if content is None or self.content is None or content.png != self.content.png:
            self._image = QImage()
            if content is not None and content.png:
                self._image.loadFromData(content.png)
        self.content, self.selected = content, selected
        tip = self.label if content is None else f"{self.label} · {content.name}"
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.update()

    def keyPressEvent(self, event) -> None:
        # Enter selects the cell: left alone it would press the window's "Gerar".
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        color = self.theme.color
        frame = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        paper = self.content is not None and not self._image.isNull()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color("thumb_paper" if paper else "card"))
        painter.drawRoundedRect(frame, RADIUS, RADIUS)
        if self.content is None:
            self._paint_empty(painter)
        elif paper:
            self._paint_picture(painter, frame)
        else:
            painter.setPen(color("text_secondary"))
            painter.drawText(
                self.rect().adjusted(8, 8, -8, -8),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                self.content.name,
            )
        self._paint_border(painter, frame)
        if self.content is not None and self.content.letter:
            self._paint_letter(painter, f"({self.content.letter})")
        painter.end()

    def _paint_empty(self, painter: QPainter) -> None:
        center = self.rect().center()
        line = self.fontMetrics().height()
        top = center.y() - (ADD_PX + line) // 2
        pixmap = self.theme.pixmap("add", "text_muted", ADD_PX)
        painter.drawPixmap(QPointF(center.x() - ADD_PX / 2, top), pixmap)
        painter.setPen(self.theme.color("text_muted"))
        area = QRect(0, top + ADD_PX, self.width(), line)
        painter.drawText(area, Qt.AlignmentFlag.AlignCenter, self.label)

    def _paint_picture(self, painter: QPainter, frame: QRectF) -> None:
        area = frame.toRect()
        size = self._image.size().scaled(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
        target = QRect(0, 0, size.width(), size.height())
        target.moveCenter(area.center())
        corners = QPainterPath()
        corners.addRoundedRect(frame, RADIUS, RADIUS)
        painter.save()
        painter.setClipPath(corners)
        painter.drawImage(target, self._image)
        painter.restore()

    def _paint_border(self, painter: QPainter, frame: QRectF) -> None:
        color = self.theme.color
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.selected:
            painter.setPen(QPen(color("accent_soft"), 4))
            painter.drawRoundedRect(frame, RADIUS, RADIUS)
        marked = self.selected or self.hasFocus()
        token = "accent" if marked else "border" if self.content else "border_strong"
        style = Qt.PenStyle.SolidLine if self.content else Qt.PenStyle.DashLine
        painter.setPen(QPen(color(token), 1.5, style))
        painter.drawRoundedRect(frame, RADIUS, RADIUS)

    def _paint_letter(self, painter: QPainter, text: str) -> None:
        font = QFont(self.font())
        font.setFamily("JetBrains Mono")
        font.setBold(True)
        metrics = QFontMetrics(font)
        badge = QRectF(6, 6, metrics.horizontalAdvance(text) + 10, metrics.height() + 2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.theme.color("figure_tag_bg"))
        painter.drawRoundedRect(badge, 3, 3)
        painter.setFont(font)
        painter.setPen(self.theme.color("figure_tag_fg"))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, text)


class GridBoard(QWidget):
    """``rows`` × ``cols`` cells of 4:3, as large as fits, centred at the top, with ``footer``
    (what is said about the grid) right under them."""

    cell_clicked = pyqtSignal(int, int)

    def __init__(self, theme: ThemeManager, footer: QWidget, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme, self.footer = theme, footer
        footer.setParent(self)
        footer.installEventFilter(self)  # a line of it shown or hidden
        self.rows, self.cols = 0, 0
        self.buttons: dict[tuple[int, int], CellButton] = {}
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        theme.theme_changed.connect(self._on_theme_changed)

    def minimumSizeHint(self) -> QSize:
        return QSize(scaled(320), scaled(240) + self.footer.sizeHint().height())

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        if event is not None and event.type() == QEvent.Type.LayoutRequest:
            self._arrange()
        return False

    def show_grid(
        self,
        rows: int,
        cols: int,
        cells: Mapping[tuple[int, int], BoardCell],
        selected: tuple[int, int],
    ) -> None:
        if (rows, cols) != (self.rows, self.cols):
            self._build(rows, cols)
        for position, button in self.buttons.items():
            button.set_content(cells.get(position), position == selected)

    def _build(self, rows: int, cols: int) -> None:
        self.rows, self.cols = rows, cols
        wanted = [(r, c) for r in range(rows) for c in range(cols)]
        for position in [p for p in self.buttons if p not in wanted]:
            button = self.buttons.pop(position)
            button.hide()
            button.deleteLater()
        for row, col in wanted:
            if (row, col) not in self.buttons:
                button = CellButton(self.theme, row, col, self)
                button.clicked.connect(partial(self._on_cell, row, col))
                button.show()
                self.buttons[(row, col)] = button
        self._arrange()

    def _on_cell(self, row: int, col: int, _checked: bool = False) -> None:
        self.cell_clicked.emit(row, col)

    def resizeEvent(self, event) -> None:
        self._arrange()

    def _arrange(self) -> None:
        if not self.buttons:
            return
        width = min(self.width(), scaled(MAX_WIDTH))
        by_width = (width - GAP * (self.cols - 1)) // self.cols
        below = self.footer.heightForWidth(self.width())
        if below < 0:
            below = self.footer.sizeHint().height()
        free = self.height() - below - FOOTER_GAP
        by_height = (free - GAP * (self.rows - 1)) // self.rows * 4 // 3
        cell = max(MIN_CELL, min(by_width, by_height))
        height = cell * 3 // 4
        left = max(0, (self.width() - cell * self.cols - GAP * (self.cols - 1)) // 2)
        for (row, col), button in self.buttons.items():
            button.setGeometry(left + col * (cell + GAP), row * (height + GAP), cell, height)
        top = self.rows * (height + GAP) - GAP + FOOTER_GAP
        self.footer.setGeometry(0, top, self.width(), below)

    def _on_theme_changed(self, _name: str) -> None:
        for button in self.buttons.values():
            button.update()
