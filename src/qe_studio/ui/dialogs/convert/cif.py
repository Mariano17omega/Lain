""" "Converter CIF para input do pw.x" (spec 145): the window of spec 144 on a CIF, with what one atom
per site loses above the preview."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path

from PyQt6.QtWidgets import QCheckBox, QFileDialog, QVBoxLayout, QWidget

from ....core.calc_create.convert import CifSource, Preview, preview_cif, read_cif
from ....i18n import _
from .base import ConvertDialog

CHOOSE_CIF = _("Escolha um arquivo CIF")
READING_CIF = _("Lendo o CIF…")


def choose_cif(parent: QWidget, start: Path) -> Path | None:
    path, _filter = QFileDialog.getOpenFileName(
        parent,
        _("Escolher CIF"),
        str(start),
        _("Arquivos CIF (*.cif *.CIF);;Todos os arquivos (*)"),
    )
    return Path(path) if path else None


class CifDialog(ConvertDialog):
    kind = "cif"
    title = _("Converter CIF para input do pw.x")
    file_caption = _("Arquivo CIF")
    reading_text, choose_text = READING_CIF, CHOOSE_CIF
    reader = staticmethod(read_cif)
    saved_text = _("{name} criado. Preencha os campos marcados com ???.")

    # ``jobs.pseudo_dir`` of the config, set by the controller
    pseudo_dir: Callable[[], str | None] = staticmethod(lambda: None)

    def _build_options(self, box: QWidget) -> None:
        self.primitive = QCheckBox(_("Célula primitiva"))
        self.primitive.setToolTip(
            _("Reduz à célula primitiva, sem mudar as distâncias entre os átomos")
        )
        self.primitive.clicked.connect(self.options_changed)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.primitive)

    def _preview_pane(self) -> QWidget:
        """The warnings above the preview, where they are read before "Salvar" (R3)."""
        pane = QWidget()
        column = QVBoxLayout(pane)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        column.addWidget(self.notes)
        column.addWidget(self.code, 1)
        return pane

    def _ask_file(self) -> Path | None:
        return choose_cif(self, self.start)

    def _show_source(self, source: CifSource) -> None:
        self.primitive.setChecked(False)

    def conversion(self) -> Callable[..., Preview]:
        return partial(
            preview_cif, primitive_cell=self.primitive.isChecked(), pseudo_dir=self.pseudo_dir()
        )
