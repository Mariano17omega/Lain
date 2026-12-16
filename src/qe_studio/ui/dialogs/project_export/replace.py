"""The question when the folder of the project is already in the destination (spec 146 R2)."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from PyQt6.QtWidgets import QMessageBox, QWidget

from ....i18n import _


class ReplaceChoice(StrEnum):
    REPLACE = "replace"
    OTHER = "other"
    CANCEL = "cancel"


def ask_replace(parent: QWidget, folder: Path, other: Path) -> ReplaceChoice:
    """``folder`` exists; ``other`` is the free name offered instead. "Cancelar" is the default."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(_("Exportar projeto"))
    box.setText(
        _("A pasta {name}/ já existe em {folder}").format(name=folder.name, folder=folder.parent)
    )
    box.setInformativeText(
        _(
            "Substituir troca o main.tex, as imagens e o PDF: o que você editou no main.tex se "
            "perde. Os outros arquivos da pasta ficam."
        )
    )
    replace = box.addButton(_("Substituir"), QMessageBox.ButtonRole.DestructiveRole)
    new = box.addButton(
        _("Criar {name}").format(name=other.name), QMessageBox.ButtonRole.AcceptRole
    )
    cancel = box.addButton(_("Cancelar"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    clicked = box.clickedButton()
    choice = ReplaceChoice.CANCEL
    if clicked is replace:
        choice = ReplaceChoice.REPLACE
    elif clicked is new:
        choice = ReplaceChoice.OTHER
    box.deleteLater()
    return choice
