"""The state filters of the run history (spec 137 R2): "Todos", "Executando", "Na fila", "Concluídas",
"Falhas" and, only when some run has it, "Indefinido", each with its count.

One chip is on at a time; the widget only says which (``changed``). The panel filters the rows and
the controller remembers the choice.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QButtonGroup, QToolButton, QWidget

from ....core.remote.history.store import DONE, FAILED, RUNNING, UNDEFINED, WAITING
from ....i18n import N_, _
from ..common import set_variant
from ..flow_layout import FlowLayout

ALL = "all"
# (key, label): the key is a state of the history, or ALL.
CHIPS = (
    (ALL, N_("Todos")),
    (RUNNING, N_("Executando")),
    (WAITING, N_("Na fila")),
    (DONE, N_("Concluídas")),
    (FAILED, N_("Falhas")),
    (UNDEFINED, N_("Indefinido")),
)
KEYS = tuple(key for key, _label in CHIPS)
OPTIONAL = frozenset({UNDEFINED})  # shown only with a count


class HistoryFilters(QWidget):
    changed = pyqtSignal(str)  # the key of the chip the user turned on

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("historyFilters")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row = FlowLayout(self, spacing=5)  # a narrow panel wraps them, as the model does
        row.setContentsMargins(8, 6, 8, 8)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self.chips: dict[str, QToolButton] = {}
        self._labels = dict(CHIPS)
        for key in KEYS:
            chip = set_variant(QToolButton(), "historyChip")
            chip.setCheckable(True)
            chip.setProperty("key", key)
            chip.clicked.connect(self._on_clicked)
            self._group.addButton(chip)
            row.addWidget(chip)
            self.chips[key] = chip
        self.chips[ALL].setChecked(True)
        self.counts: dict[str, int] = dict.fromkeys(KEYS, 0)
        self.set_counts({})

    def set_counts(self, counts: dict[str, int]) -> None:
        """How many runs each chip has (``ALL``: every run); a missing key counts 0."""
        self.counts = {key: counts.get(key, 0) for key in KEYS}
        for key, chip in self.chips.items():
            count = self.counts[key]
            chip.setText(f"{_(self._labels[key])}  {count}")
            chip.setVisible(key not in OPTIONAL or count > 0)

    def visible(self, key: str) -> bool:
        """Whether the chip of ``key`` is offered now (``isVisible`` needs a shown window)."""
        return key in self.chips and (key not in OPTIONAL or self.counts.get(key, 0) > 0)

    def set_current(self, key: str) -> None:
        """Turn the chip of ``key`` on (unknown: "Todos"), without ``changed``."""
        self.chips.get(key, self.chips[ALL]).setChecked(True)

    def current(self) -> str:
        chip = self._group.checkedButton()
        return str(chip.property("key")) if chip is not None else ALL

    def _on_clicked(self) -> None:
        self.changed.emit(self.current())
