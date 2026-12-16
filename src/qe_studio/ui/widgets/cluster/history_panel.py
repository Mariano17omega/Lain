"""The "Histórico" page of the left panel (spec 119 R1.3, spec 137): the runs Lain submitted, the newest
first.

A header like the plot settings' (``PanelHeader`` with "Limpar histórico" and "Voltar à árvore"), the
chips that filter by state (``history_filters.py``) and the rows (``history_rows.py``), or the empty
state when there is no run, or none in the chosen state. The rest of a row is in its tooltip and in
"Detalhes…". The widget shows what it is given: the controller (``ui/cluster/run_history.py``) reads
the history, remembers the chip and decides what a click, the link or the menu does.
"""

from __future__ import annotations

from collections import Counter

from PyQt6.QtCore import QItemSelectionModel, QPoint, Qt, pyqtSignal
from PyQt6.QtWidgets import QListWidgetItem, QStackedWidget, QVBoxLayout, QWidget

from ....core.remote.history.store import Run
from ....i18n import _
from ...theme.manager import ThemeManager
from ..common import IconButton, PanelHeader
from ..empty_state import EmptyState
from .history_filters import ALL, HistoryFilters
from .history_rows import ID_ROLE, ROW_ROLE, HistoryList, RowView

NO_UPDATE = QItemSelectionModel.SelectionFlag.NoUpdate  # current, the selection as it is
EMPTY = _("Nenhuma simulação submetida pelo Lain ainda.")
NO_MATCH = _("Nenhuma execução com este estado.")


def _row_tip(row: RowView) -> str:
    run, missing = row.run, "—"
    lines = [
        run.remote_dir,
        _("ID do job: {job_id}").format(job_id=run.job_id),
        _("Núcleos: {cores}").format(cores=missing if run.cores is None else run.cores),
        _("Envio: {date}").format(date=run.submitted_at),
        _("Início: {date}").format(date=run.started_at or missing),
        _("Fim: {date}").format(date=run.ended_at or missing),
    ]
    if row.reason:
        lines.append(_("Motivo: {reason}").format(reason=row.reason))
    return "\n".join(lines)


class HistoryPanel(QWidget):
    open_requested = pyqtSignal(object)  # Run: a click (or Enter) on a row
    menu_requested = pyqtSignal(list, QPoint)  # the selected runs, the global position
    clear_requested = pyqtSignal()
    back_requested = pyqtSignal()
    filter_changed = pyqtSignal(str)  # the chip the user turned on (spec 137 R2)
    file_requested = pyqtSignal(object)  # the Path of a failure's link (spec 137 R3)

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("historyPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.theme = theme
        self._rows: list[RowView] = []  # every run, whatever the filter
        self._filter = ALL  # the chip chosen; shown as "Todos" while it is not offered
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = PanelHeader(theme, _("Histórico"), "history")
        self.header = header
        self.clear_button = header.add_button(IconButton(theme, "remove", _("Limpar histórico")))
        self.back_button = header.add_button(
            IconButton(theme, "account_tree", _("Voltar à árvore"))
        )
        self.clear_button.clicked.connect(self.clear_requested)
        self.back_button.clicked.connect(self.back_requested)
        layout.addWidget(header)
        self.filters = HistoryFilters()
        self.filters.changed.connect(self._on_filter)
        self.filters.hide()
        layout.addWidget(self.filters)
        self.stack = QStackedWidget()
        self.empty = EmptyState()
        self.empty.set_content("", EMPTY, [])
        self.list = HistoryList(theme)
        self.list.itemClicked.connect(self._on_item)
        self.list.itemActivated.connect(self._on_item)
        self.list.customContextMenuRequested.connect(self._on_menu)
        self.list.link_activated.connect(self._on_link)
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.list)
        layout.addWidget(self.stack, 1)
        theme.theme_changed.connect(self._repaint)
        theme.scale_changed.connect(self._relayout)

    # -- content ----------------------------------------------------------------------------------
    def set_runs(self, rows: list[RowView]) -> None:
        """Every run, the newest first. The chips count them; the list shows those of the chosen
        state, keeping the selection, the current row and the scroll position."""
        self._rows = list(rows)
        counts = Counter(row.run.status for row in rows)
        counts[ALL] = len(rows)
        self.filters.set_counts(dict(counts))
        self.filters.setVisible(bool(rows))
        self._show_rows()

    def set_filter(self, key: str) -> None:
        """The chip chosen before (the controller remembers it); no ``filter_changed``."""
        self._filter = key
        self._show_rows()

    def current_filter(self) -> str:
        """The chip in effect: the one chosen, or "Todos" while it is not offered."""
        return self._filter if self.filters.visible(self._filter) else ALL

    def _on_filter(self, key: str) -> None:
        self._filter = key
        self._show_rows()
        self.filter_changed.emit(key)

    def _show_rows(self) -> None:
        shown_filter = self.current_filter()
        self.filters.set_current(shown_filter)
        rows = [row for row in self._rows if shown_filter in (ALL, row.run.status)]
        listing = self.list
        selected = {run.id for run in self.selected_runs()}
        current = listing.currentItem()
        current_id = current.data(ID_ROLE) if current is not None else None
        scroll = listing.verticalScrollBar()
        position = scroll.value() if scroll is not None else 0
        listing.clear()
        for row in rows:
            item = QListWidgetItem()
            item.setData(ID_ROLE, row.run.id)
            item.setData(ROW_ROLE, row)
            item.setToolTip(_row_tip(row))
            listing.addItem(item)
            if row.run.id in selected:
                item.setSelected(True)
            if row.run.id == current_id:
                listing.setCurrentItem(item, NO_UPDATE)
        if rows:
            self.stack.setCurrentWidget(listing)
        else:
            self.empty.set_content("", NO_MATCH if self._rows else EMPTY, [])
            self.stack.setCurrentWidget(self.empty)
        if scroll is not None:
            scroll.setValue(position)

    def _repaint(self, *_args) -> None:
        viewport = self.list.viewport()
        if viewport is not None:
            viewport.update()

    def _relayout(self, *_args) -> None:
        self._show_rows()  # built again: the rows' heights follow the font scale

    def set_clear_state(self, enabled: bool, tooltip: str) -> None:
        self.clear_button.setEnabled(enabled)
        self.clear_button.setToolTip(tooltip)

    def rows(self) -> list[RowView]:
        """Every run given, whatever the filter."""
        return list(self._rows)

    def runs(self) -> list[Run]:
        """Every run given, whatever the filter: what "Limpar histórico" counts."""
        return [row.run for row in self._rows]

    def shown_rows(self) -> list[RowView]:
        """The rows in the list, in their order."""
        found = (self.list.row_of(self.list.item(i)) for i in range(self.list.count()))
        return [row for row in found if row is not None]

    def shown_runs(self) -> list[Run]:
        return [row.run for row in self.shown_rows()]

    def selected_runs(self) -> list[Run]:
        """The selected rows, in the list's order."""
        selected = []
        for index in range(self.list.count()):
            item = self.list.item(index)
            row = self.list.row_of(item)
            if item is not None and row is not None and item.isSelected():
                selected.append(row.run)
        return selected

    def item_of(self, run_id: int) -> QListWidgetItem:
        for index in range(self.list.count()):
            item = self.list.item(index)
            if item is not None and item.data(ID_ROLE) == run_id:
                return item
        raise KeyError(run_id)

    # -- the user ---------------------------------------------------------------------------------
    def _on_item(self, item: QListWidgetItem) -> None:
        row = self.list.row_of(item)
        if row is not None:
            self.open_requested.emit(row.run)

    def _on_link(self, row: RowView) -> None:
        if row.log is not None:
            self.file_requested.emit(row.log)

    def _on_menu(self, pos: QPoint) -> None:
        item = self.list.itemAt(pos)
        if item is None:
            return
        if not item.isSelected():  # a right click on another row: that row alone
            self.list.setCurrentItem(item)
        viewport = self.list.viewport()
        where = viewport.mapToGlobal(pos) if viewport is not None else pos
        self.menu_requested.emit(self.selected_runs(), where)
