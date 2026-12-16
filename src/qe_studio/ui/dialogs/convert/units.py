""" "Converter unidades do input" (spec 144 R2): the units of the cell and of the positions."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PyQt6.QtWidgets import QComboBox, QFormLayout, QWidget

from ....core.calc_create.convert import (
    CELL_UNITS,
    POSITION_UNITS,
    Preview,
    Source,
    preview_units,
)
from ....i18n import _
from ...widgets.no_wheel import NoWheelComboBox
from ..calc_create.labels import message_label, show_message
from .base import ConvertDialog

NO_CELL = _("A célula vem do ibrav e do celldm: não há CELL_PARAMETERS para converter.")


class UnitsDialog(ConvertDialog):
    kind = "units"
    title = _("Converter unidades do input")

    def _build_options(self, box: QWidget) -> None:
        self.cell = self._combo(CELL_UNITS)
        self.positions = self._combo(POSITION_UNITS)
        self.cell_note = message_label()
        form = QFormLayout(box)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow(_("Célula em"), self.cell)
        form.addRow(self.cell_note)
        form.addRow(_("Posições em"), self.positions)

    def _combo(self, units: tuple[str, ...]) -> QComboBox:
        combo = NoWheelComboBox()
        combo.addItems(units)
        combo.setCurrentIndex(-1)
        combo.activated.connect(self.options_changed)  # the user's choice, not ``_show_source``'s
        return combo

    def _show_source(self, source: Source) -> None:
        self.cell.setCurrentIndex(self.cell.findText(source.cell_unit))
        self.positions.setCurrentIndex(self.positions.findText(source.position_unit))
        from_ibrav = source.crystal is not None and source.ibrav != 0
        self.cell.setEnabled(not from_ibrav)
        self.cell.setToolTip(NO_CELL if from_ibrav else "")
        show_message(self.cell_note, NO_CELL if from_ibrav else "")

    def conversion(self) -> Callable[[Source], Preview]:
        return partial(
            preview_units,
            cell_unit=self.cell.currentText(),
            position_unit=self.positions.currentText(),
        )
