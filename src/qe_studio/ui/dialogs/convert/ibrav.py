""" "Converter ibrav = 0" (spec 144 R3): the ``ibrav`` of the lattice, on its primitive cell."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QFormLayout, QLabel, QLineEdit, QWidget

from ....core.calc_create.convert import DEFAULT_SYMPREC, Preview, Source, preview_ibrav
from ....core.qe.pw_input import fortran_float
from ....i18n import _
from .base import ConvertDialog

TYPING_MS = 300  # spglib runs once the tolerance is typed, not at every digit


class IbravDialog(ConvertDialog):
    kind = "ibrav"
    title = _("Converter ibrav = 0")

    def _build_options(self, box: QWidget) -> None:
        self.symprec = QLineEdit(f"{DEFAULT_SYMPREC:g}")
        self.symprec.setToolTip(
            _("Quanto um átomo pode estar fora da posição simétrica: acima de 0 e até 0.1 Å")
        )
        label = QLabel(_("Tolerância de simetria (symprec, Å)"))
        label.setBuddy(self.symprec)
        form = QFormLayout(box)
        form.setContentsMargins(0, 0, 0, 0)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.addRow(label, self.symprec)
        self._typing = QTimer(self)
        self._typing.setSingleShot(True)
        self._typing.setInterval(TYPING_MS)
        self._typing.timeout.connect(self.options_changed)
        self.symprec.textEdited.connect(self._on_typed)

    def _on_typed(self) -> None:
        self.invalidate()
        self._typing.start()

    def conversion(self) -> Callable[[Source], Preview]:
        self._typing.stop()
        # A text that is no number is refused as any value out of the range is.
        value = fortran_float(self.symprec.text().replace(",", "."))
        return partial(preview_ibrav, symprec=float("nan") if value is None else value)
