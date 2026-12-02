"""A field of "Criar cálculo" that picks a folder and reads it in a worker (spec 112 R0.3).

The folder is chosen with ``choose_folder`` (called through this module, so tests replace it) and read
by the field's own reader (``FormField.data``, a ``Callable[[Path], FolderInfo]`` from ``core``), in a
worker. A folder the reader refuses (``FolderInputError``) leaves the field empty with its sentence in
red. It opens first next to the SCF's folder: the bands and PDOS runs are usually its siblings.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from PyQt6.QtWidgets import QFileDialog, QWidget

from ....core.calc_create.folders import FolderInfo, FolderInputError
from ....i18n import _
from .read_field import ReadField

log = logging.getLogger(__name__)

READING_FOLDER = _("Lendo a pasta…")
NO_FOLDER = _("Nenhuma pasta escolhida")


def choose_folder(parent: QWidget, start: Path) -> Path | None:
    path = QFileDialog.getExistingDirectory(parent, _("Escolher a pasta"), str(start))
    return Path(path) if path else None


class FolderField(ReadField):
    reading_text = READING_FOLDER
    empty_text = NO_FOLDER
    _expected = (FolderInputError,)

    def __init__(
        self,
        start: Path,
        reader: Callable[[Path], FolderInfo],
        label: str = "",
        hint: str = "",
        parent: QWidget | None = None,
    ):
        super().__init__(start, True, label, hint, parent)
        self._reader = reader

    def value(self) -> FolderInfo | None:
        return self._value

    def _choose(self, start: Path) -> Path | None:
        return choose_folder(self, start)

    def _read(self, path: Path) -> FolderInfo:
        return self._reader(path)

    def _failure(self, exc: BaseException) -> str:
        log.error("folder: reading a folder for a new calculation failed", exc_info=exc)
        return _("Não foi possível ler a pasta: {error}").format(error=exc)
