"""A ``choice`` field drawn as radio buttons (``FormField.radio``, spec 142): one per choice, stacked.

The value is the Portuguese token, the text its message, as in the combo of the other ``choice`` fields.
A choice the type turns off (``CalcType.field_data``: choice → why) is a disabled button with the reason
as its tooltip; a checked one stays checked, while the plan's error on the field says why, so nothing
changes behind the user's back. The arrow keys move between the buttons, as in any group of radios.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QAbstractButton, QButtonGroup, QRadioButton, QVBoxLayout, QWidget

from ....i18n import _

CHOICE = "choice"  # the property of a button that holds its token


class RadioChoice(QWidget):
    activated = pyqtSignal()  # the user chose (never a change made by code)

    def __init__(
        self,
        choices: Sequence[str],
        default: str | None,
        tooltip: str = "",
        label: str = "",
        tips: Mapping[str, str] | None = None,
    ):
        """``tips``: the tooltip of a choice that has its own (``FormField.choice_tips``)."""
        super().__init__()
        self.setAccessibleName(label)
        self._tooltips = {token: (tips or {}).get(token, tooltip) for token in choices}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self.buttons: dict[str, QRadioButton] = {}
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        for token in choices:
            button = QRadioButton(_(token))
            button.setProperty(CHOICE, token)
            button.setToolTip(self._tooltips[token])
            self._group.addButton(button)
            column.addWidget(button)
            self.buttons[token] = button
        self.set_value(default)
        self._group.buttonClicked.connect(self._clicked)

    def _clicked(self, _button: QAbstractButton) -> None:
        self.activated.emit()

    def value(self) -> str | None:
        checked = self._group.checkedButton()
        return checked.property(CHOICE) if checked is not None else None

    def set_value(self, token: str | None) -> None:
        button = self.buttons.get(token or "")
        if button is not None:
            button.setChecked(True)

    def set_disabled(self, reasons: Mapping[str, str] | None) -> None:
        """Turn off the choices of ``reasons`` (choice → why, shown as the tooltip) and on the rest."""
        found = reasons if isinstance(reasons, Mapping) else {}
        for token, button in self.buttons.items():
            reason = found.get(token, "")
            button.setEnabled(not reason)
            button.setToolTip(reason or self._tooltips[token])

    def reason(self, token: str) -> str:
        """Why ``token`` is off ("" when it is on)."""
        button = self.buttons[token]
        return "" if button.isEnabled() else button.toolTip()
