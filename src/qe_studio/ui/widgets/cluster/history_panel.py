"""The "Histórico" page of the left panel (spec 119 R1.3): the runs Lain submitted, the newest first.

A header like the plot settings' (``PanelHeader`` with "Limpar histórico" and "Voltar à árvore") over
a list of four columns (Estado, Job, Pasta, Data), or the empty state when there is no run. The rest
of a row is in its tooltip and in "Detalhes…". The widget shows what it is given: the controller
(``ui/cluster/run_history.py``) reads the history and decides what a click or the menu does.
"""

from __future__ import annotations

from PyQt6.QtCore import QItemSelectionModel, QPoint, Qt, pyqtSignal
from PyQt6.QtGui import QBrush
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ....core.remote.history import dates
from ....core.remote.history.store import DONE, FAILED, RUNNING, UNDEFINED, WAITING, Run
from ....i18n import N_, _
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ..common import IconButton, PanelHeader
from ..empty_state import EmptyState

STATE, JOB, FOLDER, DATE = range(4)
ID_ROLE = Qt.ItemDataRole.UserRole
MIN_COLUMN_PX = 76  # the narrowest Job or Pasta, at scale 1
NO_UPDATE = QItemSelectionModel.SelectionFlag.NoUpdate  # current, the selection as it is

# The stored states are tokens (spec 118 R2.2): translated here, when shown.
STATUS_TEXT = {
    WAITING: N_("Esperando na fila"),
    RUNNING: N_("Executando"),
    DONE: N_("Concluída"),
    FAILED: N_("Falha"),
    UNDEFINED: N_("Indefinido"),
}
STATUS_TOKEN = {
    WAITING: "job_queued_fg",
    RUNNING: "job_running_fg",
    DONE: "success",
    FAILED: "error",
    UNDEFINED: "text_muted",
}
EMPTY = _("Nenhuma simulação submetida pelo Lain ainda.")


def status_text(status: str) -> str:
    """The state of a row, in the language of the window."""
    return _(STATUS_TEXT[status]) if status in STATUS_TEXT else status


def _row_tip(run: Run) -> str:
    missing = "—"
    lines = [
        _("ID do job: {job_id}").format(job_id=run.job_id),
        _("Núcleos: {cores}").format(cores=missing if run.cores is None else run.cores),
        _("Envio: {date}").format(date=run.submitted_at),
        _("Início: {date}").format(date=run.started_at or missing),
        _("Fim: {date}").format(date=run.ended_at or missing),
    ]
    return "\n".join(lines)


class HistoryPanel(QWidget):
    open_requested = pyqtSignal(object)  # Run: a click (or Enter) on a row
    menu_requested = pyqtSignal(list, QPoint)  # the selected runs, the global position
    clear_requested = pyqtSignal()
    back_requested = pyqtSignal()

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("historyPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.theme = theme
        self._runs: dict[int, Run] = {}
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
        self.stack = QStackedWidget()
        self.empty = EmptyState()
        self.empty.set_content("", EMPTY, [])
        self.tree = self._tree()
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.tree)
        layout.addWidget(self.stack, 1)
        theme.theme_changed.connect(self._paint_states)

    def _tree(self) -> QTreeWidget:
        tree = QTreeWidget()
        tree.setObjectName("historyList")
        tree.setColumnCount(4)
        tree.setHeaderLabels([_("Estado"), _("Job"), _("Pasta"), _("Data")])
        tree.setRootIsDecorated(False)
        tree.setUniformRowHeights(True)
        tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        # The panel is narrow: the state and the date keep their width, the job and the folder share
        # the rest, elided in the middle (the whole folder is in its tooltip), never below a width
        # that still reads: a narrower panel scrolls.
        tree.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        header = tree.header()
        assert header is not None
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(scaled(MIN_COLUMN_PX))
        for column in (STATE, DATE):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        for column in (JOB, FOLDER):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        tree.itemClicked.connect(self._on_item)
        tree.itemActivated.connect(self._on_item)
        tree.customContextMenuRequested.connect(self._on_menu)
        return tree

    # -- content ----------------------------------------------------------------------------------
    def set_runs(self, rows: list[tuple[Run, str]]) -> None:
        """The rows, the newest first, each with its folder relative to ``paths.remote_root``. The
        selection (by row) and the scroll position stay."""
        selected = {run.id for run in self.selected_runs()}
        current = self.tree.currentItem()
        current_id = current.data(STATE, ID_ROLE) if current is not None else None
        scroll = self.tree.verticalScrollBar()
        position = scroll.value() if scroll is not None else 0
        self.tree.clear()
        self._runs = {run.id: run for run, _folder in rows}
        for run, folder in rows:
            item = QTreeWidgetItem(
                [
                    status_text(run.status),
                    run.job_name,
                    folder,
                    dates.short(dates.latest(run.ended_at, run.started_at, run.submitted_at)),
                ]
            )
            item.setData(STATE, ID_ROLE, run.id)
            tip = _row_tip(run)
            for column in (STATE, JOB, DATE):
                item.setToolTip(column, tip)
            item.setToolTip(FOLDER, f"{run.remote_dir}\n{tip}")
            self.tree.addTopLevelItem(item)
            if run.id in selected:
                item.setSelected(True)
            if run.id == current_id:
                self.tree.setCurrentItem(item, STATE, NO_UPDATE)
        self._paint_states()
        self.stack.setCurrentWidget(self.tree if rows else self.empty)
        if scroll is not None:
            scroll.setValue(position)

    def _paint_states(self, *_args) -> None:
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            run = self._run_of(item)
            if item is not None and run is not None:
                token = STATUS_TOKEN.get(run.status, "text_muted")
                item.setForeground(STATE, QBrush(self.theme.color(token)))

    def set_clear_state(self, enabled: bool, tooltip: str) -> None:
        self.clear_button.setEnabled(enabled)
        self.clear_button.setToolTip(tooltip)

    def runs(self) -> list[Run]:
        """The rows shown, in their order."""
        found = (
            self._run_of(self.tree.topLevelItem(i)) for i in range(self.tree.topLevelItemCount())
        )
        return [run for run in found if run is not None]

    def selected_runs(self) -> list[Run]:
        """The selected rows, in the list's order."""
        return [run for run in self.runs() if self._item_of(run.id).isSelected()]

    def _item_of(self, run_id: int) -> QTreeWidgetItem:
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            if item is not None and item.data(STATE, ID_ROLE) == run_id:
                return item
        raise KeyError(run_id)

    def _run_of(self, item: QTreeWidgetItem | None) -> Run | None:
        return None if item is None else self._runs.get(item.data(STATE, ID_ROLE))

    # -- the user ---------------------------------------------------------------------------------
    def _on_item(self, item: QTreeWidgetItem, _column: int) -> None:
        run = self._run_of(item)
        if run is not None:
            self.open_requested.emit(run)

    def _on_menu(self, pos: QPoint) -> None:
        item = self.tree.itemAt(pos)
        if item is None:
            return
        if not item.isSelected():  # a right click on another row: that row alone
            self.tree.setCurrentItem(item)
        viewport = self.tree.viewport()
        where = viewport.mapToGlobal(pos) if viewport is not None else pos
        self.menu_requested.emit(self.selected_runs(), where)
