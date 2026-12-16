"""The "Padrão / Avançado" switch of step 2 (spec 28 R5.1), a segmented control (spec 139 R4).

The modes are the core's (``types.MODES``); what each one shows is ``visible_fields``, never decided
here.
"""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget

from ....core.calc_create.types import DEFAULT_MODE, MODES, Mode
from ....i18n import _
from ...widgets.segmented import SegmentedControl

LABELS: dict[Mode, str] = {"padrao": _("Padrão"), "avancado": _("Avançado")}
TIPS: dict[Mode, str] = {
    "padrao": _("Só os campos do padrão do tipo; o resto segue o SCF e o config.yaml"),
    "avancado": _("Todos os campos, os nomes dos arquivos e a prévia editável"),
}


class ModeSwitch(SegmentedControl):
    mode_changed = pyqtSignal(str)  # Mode, when the user picks the other one

    def __init__(self, mode: Mode = DEFAULT_MODE, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAccessibleName(_("Modo dos campos"))
        for value in MODES:
            self.add(value, LABELS[value], TIPS[value]).clicked.connect(self._clicked)
        self.set_mode(mode)

    @property
    def mode(self) -> Mode:
        for value in MODES:
            if self.buttons[value].isChecked():
                return value
        return DEFAULT_MODE

    def set_mode(self, mode: Mode) -> None:
        """Check ``mode``'s button without emitting ``mode_changed``."""
        self.set_checked(mode)

    def _clicked(self) -> None:
        self.mode_changed.emit(self.mode)
