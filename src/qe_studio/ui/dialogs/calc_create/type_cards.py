"""The types of step 1 as cards (spec 139 R2): a grid with one per type of ``REGISTRY``, each with
its mark, its name and a line on what it is for (all data of the type). One is chosen at a time; the
arrows move between the cards and Space chooses, as in a group of radio buttons."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import (
    QButtonGroup,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ....core.calc_create.types import REGISTRY, CalcType
from ...theme.manager import ThemeManager
from ...widgets.common import set_variant
from ...widgets.painting import badge_rect, paint_badge

COLUMNS = 3


class _Mark(QWidget):
    """The type's short mark, painted as the other badges of the app."""

    def __init__(self, theme: ThemeManager, text: str, style: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme, self.text, self.style_token = theme, text, style
        self.setFixedSize(self.sizeHint())
        theme.theme_changed.connect(self._repaint)

    def sizeHint(self) -> QSize:
        return badge_rect(0, 0, self.text).size().toSize()

    def _repaint(self, *_args) -> None:
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        area = QRectF(self.rect())
        paint_badge(
            painter, area.right(), area.center().y(), self.text, self.theme, self.style_token
        )
        painter.end()


class TypeCard(QToolButton):
    def __init__(self, theme: ThemeManager, calc_type: CalcType, parent: QWidget | None = None):
        super().__init__(parent)
        set_variant(self, "typeCard")
        self.calc_type = calc_type
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(calc_type.label)
        self.setAccessibleDescription(calc_type.summary)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.mark = _Mark(theme, calc_type.badge, calc_type.badge_style)
        self.name = set_variant(QLabel(calc_type.label), "typeCardName")
        self.summary = set_variant(QLabel(calc_type.summary), "typeCardSummary")
        for label in (self.name, self.summary):
            label.setWordWrap(True)
        head = QHBoxLayout()
        head.setSpacing(6)
        head.addWidget(self.mark)
        head.addWidget(self.name, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(4)
        layout.addLayout(head)
        layout.addWidget(self.summary)
        layout.addStretch(1)
        for widget in (self.mark, self.name, self.summary):  # the click is the card's
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def sizeHint(self) -> QSize:
        """The layout's: a tool button would size itself by the text it does not have."""
        layout = self.layout()
        return layout.totalSizeHint() if layout is not None else super().sizeHint()

    def minimumSizeHint(self) -> QSize:
        layout = self.layout()
        return layout.totalMinimumSize() if layout is not None else super().minimumSizeHint()


class TypeCards(QWidget):
    changed = pyqtSignal()  # another type was chosen

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.cards: dict[str, TypeCard] = {}
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        for index, calc_type in enumerate(REGISTRY):
            card = TypeCard(theme, calc_type)
            self.cards[calc_type.id] = card
            self.group.addButton(card)
            grid.addWidget(card, index // COLUMNS, index % COLUMNS)
        for column in range(COLUMNS):
            grid.setColumnStretch(column, 1)
        self.group.buttonToggled.connect(self._on_toggled)

    @property
    def calc_type(self) -> CalcType | None:
        card = self.group.checkedButton()
        return card.calc_type if isinstance(card, TypeCard) else None

    def set_type(self, type_id: str) -> None:
        self.cards[type_id].setChecked(True)

    def _on_toggled(self, _card, on: bool) -> None:
        if on:  # the one that went off is the same change
            self.changed.emit()
