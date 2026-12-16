"""A pull's conflict inside the sync window (spec 138 R3, PRD §5.4): a warning callout above the
preview's list, in place of a dialog of its own. One conflict at a time; each button takes the
same ``Decision`` the old dialog's button of the same meaning took. No button is the default and
the callout itself holds the keyboard focus, so an Enter never chooses: "Cancelar" in the window's
footer (or closing it) cancels the pull."""

from __future__ import annotations

import html

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...core.files.file_kinds import human_size
from ...core.sync.planner import Decision, PlanItem
from ...core.sync.preview import format_mtime
from ...i18n import _
from ..theme.manager import ThemeManager
from ..theme.scale import scaled
from ..widgets.callout import ICON_PX, LEVELS
from ..widgets.common import set_variant

LEVEL = "warn"


def _when_and_size(mtime: float | None, size: int | None) -> str:
    when = format_mtime(mtime)
    return when if size is None else f"{when} · {human_size(size)}"


class ConflictNotice(QFrame):
    decided = pyqtSignal(object)  # Decision

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        set_variant(self, "callout")
        self.setProperty("level", LEVEL)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # the focus, never a button's
        self.theme = theme
        self.item: PlanItem | None = None
        self._sent = True  # nothing to decide until ``show_item``
        self.icon = QLabel()
        self.text = QLabel()
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setWordWrap(True)
        self.local = set_variant(QLabel(), "mono")
        self.cluster = set_variant(QLabel(), "mono")
        when = QGridLayout()
        when.setContentsMargins(0, 0, 0, 0)
        when.setHorizontalSpacing(scaled(8))
        when.addWidget(QLabel(_("Local:")), 0, 0)
        when.addWidget(self.local, 0, 1)
        when.addWidget(QLabel(_("Cluster:")), 1, 0)
        when.addWidget(self.cluster, 1, 1)
        when.setColumnStretch(1, 1)
        self.keep_button = self._button(_("Manter o local"), self.keep)
        self.overwrite_button = self._button(_("Sobrescrever este"), self.overwrite)
        self.folder_button = self._button(
            _("Sobrescrever todos nesta pasta"), self.overwrite_folder
        )
        set_variant(self.folder_button, "ghost")
        buttons = QHBoxLayout()
        buttons.setSpacing(scaled(6))
        for button in (self.keep_button, self.overwrite_button, self.folder_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        body = QVBoxLayout()
        body.setSpacing(scaled(6))
        body.addWidget(self.text)
        body.addLayout(when)
        body.addLayout(buttons)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(scaled(12), scaled(10), scaled(12), scaled(10))
        layout.setSpacing(scaled(10))
        layout.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(body, 1)
        self._refresh_icon()
        theme.theme_changed.connect(self._refresh_icon)

    def _button(self, text: str, slot) -> QPushButton:
        button = QPushButton(text)
        button.setProperty("compact", True)
        button.setAutoDefault(False)  # Enter never overwrites nor keeps by itself
        button.setDefault(False)
        button.clicked.connect(slot)
        return button

    @property
    def buttons(self) -> tuple[QPushButton, ...]:
        return (self.keep_button, self.overwrite_button, self.folder_button)

    @property
    def pending(self) -> bool:
        """A conflict is shown and still waits for its decision."""
        return self.item is not None and not self._sent

    def show_item(self, item: PlanItem) -> None:
        self.item = item
        self._sent = False
        sentence = _("{file} mudou aqui e no cluster.")
        self.text.setText(sentence.format(file=f"<b>{html.escape(item.path)}</b>"))
        self.local.setText(_when_and_size(item.local_mtime, item.local_size))
        self.cluster.setText(_when_and_size(item.remote_mtime, item.size))
        self.setAccessibleName(sentence.format(file=item.path))
        for button in self.buttons:
            button.setEnabled(True)

    # -- the buttons ------------------------------------------------------------------------------
    def keep(self) -> None:
        self.decide(Decision.SKIP)

    def overwrite(self) -> None:
        self.decide(Decision.OVERWRITE)

    def overwrite_folder(self) -> None:
        self.decide(Decision.OVERWRITE_FOLDER)

    def decide(self, decision: Decision) -> None:
        """Once per conflict: the buttons wait for the next one (a double click decides once)."""
        if not self.pending:
            return
        self._sent = True
        for button in self.buttons:
            button.setEnabled(False)
        self.decided.emit(decision)

    def _refresh_icon(self, *_args) -> None:
        name, token = LEVELS[LEVEL]
        self.icon.setPixmap(self.theme.pixmap(name, token, ICON_PX))
