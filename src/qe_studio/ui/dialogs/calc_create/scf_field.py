"""A field of "Criar cálculo" that picks another SCF input (spec 40 R1.3): the molecule of a surface.

The file is chosen with step 1's dialog (``setup_page.choose_scf``, called through its module so tests
replace it) and read in a worker (``read_other_scf``: its head is checked there too, so nothing touches
the disk on the GUI thread). The rest (the reading line, "Limpar", ``shutdown``) is ``ReadField``'s.
"""

from __future__ import annotations

import logging
from pathlib import Path

from ....core.calc_create.scf_info import ScfInfo, ScfInputError, read_other_scf
from ....i18n import _
from . import setup_page
from .labels import READING
from .read_field import ReadField

log = logging.getLogger(__name__)

__all__ = ["READING", "ScfFileField"]


class ScfFileField(ReadField):
    _expected = (ScfInputError,)

    def value(self) -> ScfInfo | None:
        return self._value

    def _choose(self, start: Path) -> Path | None:
        return setup_page.choose_scf(self, start)

    def _read(self, path: Path) -> ScfInfo:
        return read_other_scf(path)

    def _failure(self, exc: BaseException) -> str:
        log.error("file: reading a second SCF for a new calculation failed", exc_info=exc)
        return _("Não foi possível ler o SCF: {error}").format(error=exc)
