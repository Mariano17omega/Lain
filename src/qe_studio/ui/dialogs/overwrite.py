"""Confirmation before replacing figures in plots/ (NFR: no silent overwrite)."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...i18n import _
from ..theme.scale import scaled
from ..widgets.common import set_variant


class OverwriteChoice(StrEnum):
    OVERWRITE = "overwrite"
    NEW_VERSION = "new_version"
    CANCEL = "cancel"


class OverwriteDialog(QDialog):
    def __init__(self, existing: list[Path], new_stem: str | None, parent: QWidget | None = None):
        """``new_stem``: the name "Nova versão" saves under; None for several plots at once, each
        with its own."""
        super().__init__(parent)
        self.setWindowTitle(_("Arquivos já existem"))
        self.setModal(True)
        self.choice = OverwriteChoice.CANCEL
        layout = QVBoxLayout(self)
        layout.addWidget(
            set_variant(QLabel(_("Arquivos com este nome já existem em plots/")), "dialogTitle")
        )
        names = "\n".join(p.name for p in existing)
        layout.addWidget(_name_list(set_variant(QLabel(names), "mono")))
        question = (
            _("Sobrescrever ou salvar como novas versões?")
            if new_stem is None
            else _("Sobrescrever ou salvar como nova versão ({stem})?").format(stem=new_stem)
        )
        layout.addWidget(set_variant(QLabel(question), "dialogText"))
        self.remember = QCheckBox(_("Não perguntar novamente nesta sessão (sobrescrever)"))
        layout.addWidget(self.remember)
        row = QHBoxLayout()
        row.addStretch(1)
        for text, choice, variant in (
            (_("Cancelar"), OverwriteChoice.CANCEL, None),
            (_("Nova versão"), OverwriteChoice.NEW_VERSION, None),
            (_("Sobrescrever"), OverwriteChoice.OVERWRITE, "primary"),
        ):
            button = QPushButton(text)
            if variant:
                set_variant(button, variant)
            button.clicked.connect(lambda _c=False, ch=choice: self._choose(ch))
            row.addWidget(button)
        layout.addLayout(row)

    def _choose(self, choice: OverwriteChoice) -> None:
        self.choice = choice
        self.accept() if choice is not OverwriteChoice.CANCEL else self.reject()


def _name_list(names: QLabel) -> QScrollArea:
    """The files, in a box that scrolls when they are many (all the figures of a tab)."""
    scroll = QScrollArea()
    scroll.setWidget(names)
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QScrollArea.Shape.NoFrame)
    hint = names.sizeHint()
    bar = scroll.verticalScrollBar()
    assert bar is not None
    scroll.setMinimumWidth(hint.width() + bar.sizeHint().width())
    scroll.setFixedHeight(min(hint.height() + 2, scaled(220)))
    return scroll


def ask_overwrite(
    parent: QWidget, existing: list[Path], new_stem: str | None
) -> tuple[OverwriteChoice, bool]:
    """(choice, remember-for-session)."""
    dialog = OverwriteDialog(existing, new_stem, parent)
    dialog.exec()
    remember = dialog.remember.isChecked() and dialog.choice is OverwriteChoice.OVERWRITE
    choice = dialog.choice
    dialog.deleteLater()
    return choice, remember
