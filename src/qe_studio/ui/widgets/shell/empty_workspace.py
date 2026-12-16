"""The workspace with nothing open (spec 131 R1): what to do next, and a card for each way."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ....i18n import _
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ..common import set_variant

BOX_WIDTH = 520
ICON_BOX = 58
ICON_PX = 28
CARD_ICON_PX = 20


@dataclass(frozen=True)
class QuickAction:
    action: str  # the id of the window action the card runs (``ui/actions.py``)
    icon: str
    name: str
    line: str


CARDS = (
    QuickAction("plot.generate", "bolt", _("Gerar gráfico"), _("Da pasta selecionada")),
    QuickAction(
        "plot.gallery", "bubble_chart", _("Ver gráficos"), _("Os da pasta aberta, por pasta")
    ),
    QuickAction("help.palette", "search", _("Paleta"), _("Ações, pastas, abas e gráficos")),
)


def _label(text: str, variant: str, wrap: bool = True) -> QLabel:
    label = set_variant(QLabel(text), variant)
    label.setWordWrap(wrap)
    # the card is the button: a click on its text is a click on it
    label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    return label


class QuickCard(QPushButton):
    """A button as tall as what it holds: icon, name, one line and the key."""

    def __init__(self, theme: ThemeManager, card: QuickAction, parent: QWidget | None = None):
        super().__init__(parent)
        set_variant(self, "quickCard")
        self.theme, self.card = theme, card
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(card.name)
        self.setAccessibleDescription(card.line)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(12, 12, 12, 12)
        self._layout.setSpacing(6)
        self.icon_label = _label("", "cardIcon", wrap=False)
        self.name = _label(card.name, "cardName")
        self.line = _label(card.line, "cardLine")
        self.key = _label("", "kbd", wrap=False)
        for widget in (self.icon_label, self.name, self.line):
            self._layout.addWidget(widget)
        self._layout.addStretch(1)
        self._layout.addWidget(self.key, 0, Qt.AlignmentFlag.AlignLeft)
        theme.theme_changed.connect(self._paint_icon)
        self._paint_icon()

    def _paint_icon(self, *_args) -> None:
        self.icon_label.setPixmap(self.theme.pixmap(self.card.icon, "accent_text", CARD_ICON_PX))

    def set_key(self, key: str) -> None:
        self.key.setText(key)
        self.key.setVisible(bool(key))

    def sizeHint(self) -> QSize:
        return self._layout.sizeHint()

    def minimumSizeHint(self) -> QSize:
        return self._layout.minimumSize()

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._layout.totalHeightForWidth(width)


class EmptyWorkspace(QWidget):
    """Icon, "Nada aberto ainda", a line about the selected folder and the cards."""

    requested = pyqtSignal(str)  # the action id of the card clicked

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme = theme
        self.setObjectName("emptyWorkspace")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        self.box = QWidget()
        column = QVBoxLayout(self.box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(14)
        self.icon_box = set_variant(QLabel(), "emptyIcon")
        self.icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title = set_variant(QLabel(_("Nada aberto ainda")), "emptyTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text = set_variant(QLabel(), "emptyText")
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text.setWordWrap(True)
        column.addStretch(1)
        column.addWidget(self.icon_box, 0, Qt.AlignmentFlag.AlignHCenter)
        column.addWidget(self.title)
        column.addWidget(self.text)
        row = QHBoxLayout()
        row.setContentsMargins(0, 6, 0, 0)
        row.setSpacing(8)
        self.cards: dict[str, QuickCard] = {}
        for card in CARDS:
            button = QuickCard(theme, card)
            button.clicked.connect(self._on_card)
            row.addWidget(button, 1)
            self.cards[card.action] = button
        column.addLayout(row)
        column.addStretch(1)
        outer.addStretch(1)
        outer.addWidget(self.box, 100)
        outer.addStretch(1)
        theme.theme_changed.connect(self._paint_icon)
        theme.scale_changed.connect(self._resize)
        self._paint_icon()
        self._resize()
        self.set_folder(None)

    def set_folder(self, name: str | None) -> None:
        """``name``: the selected folder when it gives a plot, else None."""
        if name is None:
            self.text.setText(
                _("Escolha uma pasta de simulação na árvore, ou abra um arquivo da grade.")
            )
            return
        text = _("Gere o gráfico de {folder} ou abra um arquivo da grade.")
        self.text.setText(text.format(folder=f"<b>{escape(name)}</b>"))

    def _on_card(self) -> None:
        button = self.sender()
        if isinstance(button, QuickCard):
            self.requested.emit(button.card.action)

    def _paint_icon(self, *_args) -> None:
        self.icon_box.setPixmap(self.theme.pixmap("monitoring", "accent_text", ICON_PX))

    def _resize(self, *_args) -> None:
        self.box.setMaximumWidth(scaled(BOX_WIDTH))
        self.icon_box.setFixedSize(scaled(ICON_BOX), scaled(ICON_BOX))
