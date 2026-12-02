"""The panel's "Tipo de gráfico" (spec 121): which figure of a calculation with several (a Wannier90
run) "Gerar Plot" makes, or all of them. Shown under the button while the selected folder is such a
calculation; ``FigureChoiceController`` fills it and keeps the choice."""

from __future__ import annotations

from PyQt6.QtCore import QSettings, Qt, pyqtSignal
from PyQt6.QtGui import QStandardItemModel
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from ....i18n import _
from ...theme.manager import ThemeManager
from ..no_wheel import NoWheelComboBox
from .param_widgets import Section

SECTIONS_KEY = "params/sections/figures/figure_choice"  # QSettings: whether it is open
ALL = ""  # the combo's data for "all of them"


class FigureChoiceSection(QWidget):
    figure_chosen = pyqtSignal(str)  # a figure's kind, or ``ALL``

    def __init__(
        self, theme: ThemeManager, settings: QSettings | None = None, parent: QWidget | None = None
    ):
        super().__init__(parent)
        self.setObjectName("figureChoice")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        # Lives as long as the window: its state is saved by a bound method, not the lambda of
        # ``remembered_section`` (a lambda freed inside the window's destructor crashes, spec 121).
        self._settings = settings
        opened = settings.value(SECTIONS_KEY, True, type=bool) if settings is not None else True
        self.section = Section(
            theme, _("Tipo de gráfico"), bool(opened), section_id="figure_choice"
        )
        self.section.opened_changed.connect(self._remember_opened)
        self.combo = NoWheelComboBox()
        self.combo.setObjectName("figureChoiceCombo")
        self.combo.setAccessibleName(_("Tipo de gráfico"))
        self.section.add_row(
            _("Gráfico"),
            self.combo,
            _("O que “Gerar Plot” gera nesta pasta: todos os gráficos ou só o escolhido"),
        )
        layout.addWidget(self.section)
        # ``activated``: only the user's choice. ``currentIndexChanged`` also fires while the combo
        # is filled and while it is destroyed with the window, when reading it would crash.
        self.combo.activated.connect(self._on_activated)
        self.hide()

    def show_figures(self, rows: list[tuple[str, str, str]], chosen: str | None) -> None:
        """``rows``: ``(kind, name, reason)`` of each figure, a reason (why it cannot open) disabling
        it; ``chosen``: the kind kept for the folder, None for all of them."""
        self.combo.clear()
        self.combo.addItem(_("Todos os gráficos"), ALL)
        model = self.combo.model()
        for kind, name, reason in rows:
            self.combo.addItem(name, kind)
            if reason and isinstance(model, QStandardItemModel):
                row = self.combo.count() - 1
                item = model.item(row)
                if item is not None:
                    item.setEnabled(False)
                self.combo.setItemData(row, reason, Qt.ItemDataRole.ToolTipRole)
        self.combo.setCurrentIndex(max(self.combo.findData(chosen or ALL), 0))
        self.show()

    def _remember_opened(self, opened: bool) -> None:
        if self._settings is not None:
            self._settings.setValue(SECTIONS_KEY, opened)

    @property
    def chosen(self) -> str:
        return str(self.combo.currentData() or ALL)

    def choose(self, index: int) -> None:
        """Pick the row ``index`` as the user does (tests, the keyboard)."""
        self.combo.setCurrentIndex(index)
        self._on_activated(index)

    def _on_activated(self, _index: int) -> None:
        self.figure_chosen.emit(self.chosen)
