"""The "Primeiros passos" window (spec 131 R2): three steps, each done or to do. Not modal, so
the menus stay at hand while a step is being done. It shows what its controller gives it."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...i18n import _
from ..shell.app_identity import app_icon
from ..theme.manager import ThemeManager
from ..theme.scale import scaled
from ..widgets.common import clear_layout, set_variant
from ..widgets.stepper import StepMark

WIDTH = 760
LOGO_PX = 52
MARK_PX = 28
BUTTON_ICON_PX = 14


@dataclass(frozen=True)
class StepButton:
    label: str
    slot: Callable[[], object]
    variant: str = ""
    icon: str = ""
    enabled: bool = True


@dataclass(frozen=True)
class Step:
    title: str
    text: str
    done: bool
    buttons: tuple[StepButton, ...]


class StepCard(QFrame):
    def __init__(self, theme: ThemeManager, number: int, parent: QWidget | None = None):
        super().__init__(parent)
        set_variant(self, "welcomeStep")
        self.theme = theme
        self.step: Step | None = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)
        self.mark = StepMark(theme, number, px=MARK_PX, solid=True)
        self.title = set_variant(QLabel(), "stepTitle")
        self.text = set_variant(QLabel(), "stepText")
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.TextFormat.PlainText)  # it holds a path
        column = QVBoxLayout()
        column.setSpacing(2)
        column.addWidget(self.title)
        column.addWidget(self.text)
        self._row = QHBoxLayout()
        self._row.setSpacing(6)
        self.buttons: dict[str, QPushButton] = {}
        layout.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(column, 1)
        layout.addLayout(self._row)

    def set_step(self, step: Step) -> None:
        if step == self.step:  # a poll that changes nothing keeps the buttons, and the focus
            return
        self.step = step
        self.title.setText(step.title)
        self.text.setText(step.text)
        self.mark.set_state("done" if step.done else "todo")
        clear_layout(self._row)
        self.buttons = {}
        for spec in step.buttons:
            button = QPushButton(spec.label)
            button.setProperty("compact", True)
            if spec.variant:
                set_variant(button, spec.variant)
            if spec.icon:
                button.setIcon(self.theme.icon(spec.icon, "text_secondary", size=BUTTON_ICON_PX))
                button.setIconSize(QSize(BUTTON_ICON_PX, BUTTON_ICON_PX))
            button.setEnabled(spec.enabled)
            button.clicked.connect(spec.slot)
            self._row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
            self.buttons[spec.label] = button


class WelcomeDialog(QDialog):
    hide_toggled = pyqtSignal(bool)  # "Não mostrar de novo"
    shortcuts_requested = pyqtSignal()

    def __init__(self, theme: ThemeManager, hidden: bool, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("welcomeDialog")
        self.setWindowTitle(_("Primeiros passos"))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(scaled(WIDTH))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        hero = QHBoxLayout()
        hero.setContentsMargins(22, 22, 22, 6)
        hero.setSpacing(16)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(QSize(scaled(LOGO_PX), scaled(LOGO_PX))))
        heading = QVBoxLayout()
        heading.setSpacing(2)
        self.title = set_variant(QLabel(_("Bem-vindo ao Lain")), "welcomeTitle")
        self.subtitle = set_variant(
            QLabel(_("Navegue, sincronize e plote seus cálculos do Quantum ESPRESSO.")),
            "welcomeSubtitle",
        )
        self.subtitle.setWordWrap(True)
        heading.addWidget(self.title)
        heading.addWidget(self.subtitle)
        hero.addWidget(logo)
        hero.addLayout(heading, 1)
        layout.addLayout(hero)

        steps = QVBoxLayout()
        steps.setContentsMargins(22, 14, 22, 14)
        steps.setSpacing(8)
        self.cards = [StepCard(theme, number) for number in (1, 2, 3)]
        for card in self.cards:
            steps.addWidget(card)
        layout.addLayout(steps)
        layout.addStretch(1)

        footer_frame = set_variant(QFrame(), "welcomeFooter")
        footer = QHBoxLayout(footer_frame)
        footer.setContentsMargins(16, 12, 16, 12)
        footer.setSpacing(8)
        self.hide_box = QCheckBox(_("Não mostrar de novo"))
        self.hide_box.setChecked(hidden)
        self.shortcuts = set_variant(QPushButton(_("Atalhos")), "ghost")
        self.start = set_variant(QPushButton(_("Começar")), "primary")
        self.start.setDefault(True)
        footer.addWidget(self.hide_box)
        footer.addStretch(1)
        footer.addWidget(self.shortcuts)
        footer.addWidget(self.start)
        layout.addWidget(footer_frame)

        self.hide_box.toggled.connect(self.hide_toggled)
        self.shortcuts.clicked.connect(self.shortcuts_requested)
        self.start.clicked.connect(self.accept)
        self.start.setFocus()

    def set_steps(self, steps: Sequence[Step]) -> None:
        for card, step in zip(self.cards, steps, strict=True):
            card.set_step(step)
        self._fit()

    def _fit(self) -> None:
        """As tall as the wrapped texts need at this width, no spare band above the footer."""
        layout = self.layout()
        assert layout is not None
        width = max(self.width(), self.minimumWidth())
        self.resize(width, layout.totalHeightForWidth(width))
