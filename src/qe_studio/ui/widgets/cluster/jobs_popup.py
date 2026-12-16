"""The cluster's queue under the jobs indicator (spec 64 R5): a popup, not a ``QMenu``.

It shows what ``ui/cluster/jobs_controller.py`` gives it, one of four pages: querying (before the
first answer), the failure and "Tentar de novo", an empty queue, or the jobs in two sections, "Em
execução" and "Na fila", each under a coloured bar, with the user's own jobs in bold and the accent
colour. The header has the cluster's host, "Atualizar" and ×; the footer, when the listing was
fetched, how often it is asked again and "Histórico" (spec 137 R1), shown by
``ui/cluster/run_history.py`` when there is a history.

A job of the user still waiting has a "Cancelar" button in the last column (spec 70 R5): the popup
only says which job was asked for (``cancel_requested``); ``ui/cluster/job_cancel.py`` does the rest.
A job of the user whose run the history knows (``run_of``, set by ``ui/cluster/run_history.py``,
spec 120) opens its folder when its row is clicked (``open_requested``) and, while it runs, has a
"Parar" button (``stop_requested``): both carry the run, whose folder is only where
``job_cancel.py``'s usual checks start. The buttons say the action (spec 137 R1); their tooltips say
how. A click outside or Esc closes it.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from PyQt6.QtCore import QPoint, QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ....core.remote.cluster_jobs import Job, JobsSnapshot
from ....core.remote.history.store import Run
from ....i18n import _
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ..common import IconButton, set_variant
from ..spinner import CircularProgress

WIDTH = 630  # px at scale 1
INDENT = 14  # px at scale 1: the jobs sit inside their bar
MAX_ROWS = 14  # rows shown before the table scrolls
CORES = 3  # the column of the "#" of the qstatus listing
CANCEL = 4  # the column of the "Parar" and "Cancelar" buttons
CANCEL_PX = 26  # px at scale 1: that column's narrowest width (no button in it)
BUTTON_MARGIN = 8  # px at scale 1: around a button in its column
HISTORY_ICON_PX = 14
ROW_ROOM = 2  # px at scale 1: above and below a button, together
LOADING, FAILURE, EMPTY, TABLE = range(4)
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
RUN_ROLE = Qt.ItemDataRole.UserRole  # the Run of a row of the user that the history knows
UNKNOWN = _("Pasta desconhecida: este job não foi submetido pelo Lain (ou saiu do histórico).")
STOP_BY_FOLDER = _(
    "Para parar este job, abra a pasta dele no modo cluster e use Cancelar simulação…"
)


def clock(epoch: float) -> str:
    """``14:05``: when a listing was fetched, in local time."""
    return time.strftime("%H:%M", time.localtime(epoch))


class CancelButton(QPushButton):
    """The "Parar" or "Cancelar" button of one row, in the danger style: it says which job it belongs
    to, and sends ``payload`` (the Job of a waiting job, the Run of a running one)."""

    requested = pyqtSignal(object)

    def __init__(self, job: Job, text: str, payload: object = None, parent: QWidget | None = None):
        super().__init__(text, parent)
        self.job = job
        self.payload = job if payload is None else payload
        set_variant(self, "danger")
        self.setProperty("compact", True)
        self.clicked.connect(self._emit)

    def _emit(self) -> None:
        self.requested.emit(self.payload)


class JobsPopup(QFrame):
    refresh_requested = pyqtSignal()  # "Atualizar" or "Tentar de novo"
    history_requested = pyqtSignal()  # "Histórico" of the footer (spec 137 R1)
    cancel_requested = pyqtSignal(object)  # the Job of a cancel button (spec 70 R5)
    open_requested = pyqtSignal(object)  # the Run of a clicked row (spec 120 R2)
    stop_requested = pyqtSignal(object)  # the Run of a running job's stop button (spec 120 R3)

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme = theme
        self.setObjectName("jobsPopup")
        self.setWindowFlags(Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        # A click on the indicator while open only closes it (no replayed click to reopen it).
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay, True)
        self._shown: tuple[JobsSnapshot, str] | None = None
        # Why a waiting job of the user cannot be cancelled now ("" when it can); asked per row.
        self.cancel_reason: Callable[[Job], str] | None = None
        self.cancel_buttons: list[CancelButton] = []
        # The run of a job of the user, from the history (None: the job is unknown); not set, rows
        # are as before spec 120. The folder as shown, and why a stop button is disabled ("": on).
        self.run_of: Callable[[Job], Run | None] | None = None
        self.folder_label: Callable[[str], str] = str
        self.stop_reason: Callable[[Run], str] | None = None
        self.stop_buttons: list[CancelButton] = []
        self.poll_seconds = 0  # ``cluster.jobs_poll_seconds``, said in the footer
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 10)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        self.title = QLabel(_("Fila do cluster"))
        self.title.setObjectName("jobsTitle")
        self.host = QLabel()
        self.host.setObjectName("jobsHost")
        self.refresh_button = IconButton(theme, "refresh", _("Atualizar"))
        self.refresh_button.clicked.connect(self.refresh_requested)
        self.close_button = IconButton(theme, "close", _("Fechar"))
        self.close_button.clicked.connect(self.hide)
        header.addWidget(self.title)
        header.addWidget(self.host)
        header.addStretch(1)
        header.addWidget(self.refresh_button)
        header.addWidget(self.close_button)
        layout.addLayout(header)

        # One page shown at a time; a hidden one takes no room, so the popup is as tall as it.
        self.empty = QLabel(_("Nenhum job no cluster."))
        self.empty.setObjectName("jobsNote")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tree = self._table()
        self._pages = [self._loading_page(), self._failure_page(), self.empty, self.tree]
        for page in self._pages:
            layout.addWidget(page)
        layout.addLayout(self._footer())
        self._page = LOADING
        self._set_page(LOADING)
        self.setFixedWidth(scaled(WIDTH))
        theme.theme_changed.connect(self._on_theme_changed)
        theme.scale_changed.connect(self._on_scale_changed)

    def _footer(self) -> QHBoxLayout:
        """When the listing was fetched and how often, and "Histórico" (hidden until a history
        controller shows it)."""
        footer = QHBoxLayout()
        self.updated = QLabel()
        self.updated.setObjectName("jobsNote")
        self.history_button = set_variant(QPushButton(_("Histórico")), "ghost")
        self.history_button.setProperty("compact", True)
        self._history_icon()
        self.history_button.setToolTip(_("Histórico das simulações submetidas pelo Lain"))
        self.history_button.clicked.connect(self._on_history)
        self.history_button.hide()
        footer.addWidget(self.updated)
        footer.addStretch(1)
        footer.addWidget(self.history_button)
        return footer

    def _history_icon(self) -> None:
        self.history_button.setIcon(self.theme.icon("history", "text_muted", size=HISTORY_ICON_PX))

    def set_host(self, host: str) -> None:
        """The cluster's host, beside the title."""
        self.host.setText(host)

    def _on_history(self) -> None:
        self.hide()
        self.history_requested.emit()

    def _updated_text(self, fetched_at: float) -> str:
        if self.poll_seconds <= 0:
            return _("Atualizado às {time}").format(time=clock(fetched_at))
        return _("Atualizado às {time} · a cada {n} s").format(
            time=clock(fetched_at), n=self.poll_seconds
        )

    def _loading_page(self) -> QWidget:
        page = QWidget()
        row = QHBoxLayout(page)
        row.addStretch(1)
        self.spinner = CircularProgress(self.theme, 16)
        row.addWidget(self.spinner)
        loading = QLabel(_("Consultando o cluster…"))
        loading.setObjectName("jobsNote")
        row.addWidget(loading)
        row.addStretch(1)
        return page

    def _failure_page(self) -> QWidget:
        page = QWidget()
        column = QVBoxLayout(page)
        self.failure = QLabel()
        self.failure.setObjectName("jobsFailure")
        self.failure.setWordWrap(True)
        self.failure.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.retry_button = QPushButton(_("Tentar de novo"))
        self.retry_button.clicked.connect(self.refresh_requested)
        column.addWidget(self.failure)
        column.addWidget(self.retry_button, 0, Qt.AlignmentFlag.AlignLeft)
        return page

    def _table(self) -> QTreeWidget:
        tree = QTreeWidget()
        tree.setObjectName("jobsTable")
        tree.setColumnCount(5)
        tree.setHeaderLabels([_("Nome"), _("Dono"), _("Envio / início"), _("Núcleos"), ""])
        header_item = tree.headerItem()
        assert header_item is not None
        header_item.setTextAlignment(CORES, RIGHT)
        tree.setRootIsDecorated(False)
        tree.setIndentation(scaled(INDENT))
        tree.setUniformRowHeights(True)
        tree.setSelectionMode(QTreeWidget.SelectionMode.NoSelection)
        tree.setEditTriggers(QTreeWidget.EditTrigger.NoEditTriggers)
        header = tree.header()
        assert header is not None
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2, 3):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(CANCEL, QHeaderView.ResizeMode.Fixed)
        header.setMinimumSectionSize(scaled(CANCEL_PX))  # the style's would widen the column
        header.resizeSection(CANCEL, scaled(CANCEL_PX))
        tree.itemClicked.connect(self._on_item_clicked)
        return tree

    # -- content -----------------------------------------------------------------------------
    def page(self) -> int:
        """``LOADING``, ``FAILURE``, ``EMPTY`` or ``TABLE``."""
        return self._page

    def show_loading(self) -> None:
        self._shown = None
        self.updated.setText("")
        self._set_page(LOADING)

    def show_failure(self, message: str) -> None:
        self._shown = None
        self.updated.setText("")
        self.failure.setText(message)
        self._set_page(FAILURE)

    def show_snapshot(self, snapshot: JobsSnapshot, user: str) -> None:
        """The jobs of ``snapshot``; those of ``user`` stand out."""
        self._shown = (snapshot, user)
        self.updated.setText(self._updated_text(snapshot.fetched_at))
        self.tree.clear()
        self.cancel_buttons = []
        self.stop_buttons = []
        if not snapshot.running and not snapshot.waiting:
            self._set_page(EMPTY)
            return
        for title, jobs, bar in (
            (_("Em execução ({n})"), snapshot.running, "job_running"),
            (_("Na fila ({n})"), snapshot.waiting, "job_queued"),
        ):
            self._section(title.format(n=len(jobs)), jobs, user, bar)
        self.tree.expandAll()
        self._size_button_column()
        self._set_page(TABLE)

    def refresh_rows(self) -> None:
        """The listing shown, built again: what the history knows changed (spec 120)."""
        if self._shown is not None:
            self.show_snapshot(*self._shown)

    def set_busy(self, busy: bool) -> None:
        """A query is running: "Atualizar" waits for it (the listing shown stays)."""
        self.refresh_button.setEnabled(not busy)
        self.retry_button.setEnabled(not busy)
        if busy and self._shown is not None:
            self.updated.setText(_("Atualizando…"))
        elif self._shown is not None:
            self.updated.setText(self._updated_text(self._shown[0].fetched_at))

    def _section(self, title: str, jobs: tuple[Job, ...], user: str, bar: str) -> None:
        """A bar painted with the ``<bar>_bg`` and ``<bar>_fg`` tokens, and its jobs under it."""
        section = QTreeWidgetItem([title])
        section.setFlags(Qt.ItemFlag.ItemIsEnabled)
        font = section.font(0)
        font.setBold(True)
        section.setFont(0, font)
        section.setBackground(0, self.theme.color(f"{bar}_bg"))
        section.setForeground(0, self.theme.color(f"{bar}_fg"))
        self.tree.addTopLevelItem(section)
        section.setFirstColumnSpanned(True)
        accent = self.theme.color("accent_text")
        height = self._row_height()
        section.setSizeHint(0, QSize(0, height))  # the first row: every row's height (uniform)
        for job in jobs:
            row = QTreeWidgetItem([job.name, job.owner or "", job.short_date, str(job.slots)])
            row.setFlags(Qt.ItemFlag.ItemIsEnabled)
            row.setTextAlignment(CORES, RIGHT)
            # What the columns leave out: the queue ("running in") and the date as written.
            parts = [_("job-ID {job_id}").format(job_id=job.job_id), job.queue, job.date]
            tip = " · ".join(part for part in parts if part)
            run = None
            if job.owner == user and self.run_of is not None:
                run = self.run_of(job)
                tip = "\n".join([tip, *self._run_lines(job, run)])
                if run is not None:
                    row.setData(0, RUN_ROLE, run)
            for column in range(4):
                row.setToolTip(column, tip)
                if job.owner == user:
                    bold = row.font(column)
                    bold.setBold(True)
                    row.setFont(column, bold)
                    row.setForeground(column, accent)
            row.setSizeHint(0, QSize(0, height))
            section.addChild(row)
            if not job.running and job.owner == user:
                self.tree.setItemWidget(row, CANCEL, self._cancel_button(job))
            elif job.running and run is not None:
                self.tree.setItemWidget(row, CANCEL, self._stop_button(job, run))

    def _row_height(self) -> int:
        """A row as tall as a "Parar" button and a little room, so the buttons fit their rows."""
        probe = set_variant(QPushButton(_("Parar")), "danger")
        probe.setProperty("compact", True)
        height = probe.sizeHint().height()
        probe.deleteLater()
        return max(height + scaled(ROW_ROOM), self.tree.fontMetrics().height() + scaled(ROW_ROOM))

    def _run_lines(self, job: Job, run: Run | None) -> list[str]:
        """What the tooltip of a row of the user adds: where a click goes, or why nowhere."""
        if run is None:
            return [UNKNOWN, STOP_BY_FOLDER] if job.running else [UNKNOWN]
        folder = self.folder_label(run.remote_dir)
        return [_("Clique para abrir a pasta: {folder}").format(folder=folder)]

    def _cancel_button(self, job: Job) -> CancelButton:
        """The button of a job of the user that waits: disabled, with the reason, when it cannot
        be cancelled now."""
        button = CancelButton(job, _("Cancelar"))
        reason = self.cancel_reason(job) if self.cancel_reason is not None else ""
        tip = _("Cancelar o job {job_id} (qdel)").format(job_id=job.job_id)
        button.setToolTip(reason or tip)
        button.setEnabled(not reason)
        button.requested.connect(self.cancel_requested)
        self.cancel_buttons.append(button)
        return button

    def _stop_button(self, job: Job, run: Run) -> CancelButton:
        """The button of a running job of the user whose folder the history knows: disabled, with
        the reason, when it cannot be stopped now (an action in progress is a toast on the click)."""
        button = CancelButton(job, _("Parar"), run)
        reason = self.stop_reason(run) if self.stop_reason is not None else ""
        tip = _("Parar o job {job_id}: arquivo de parada do pw.x na pasta {folder}")
        button.setToolTip(
            reason or tip.format(job_id=job.job_id, folder=self.folder_label(run.remote_dir))
        )
        button.setEnabled(not reason)
        button.requested.connect(self.stop_requested)
        self.stop_buttons.append(button)
        return button

    def _size_button_column(self) -> None:
        """The buttons' column as wide as its widest button ("Parar", "Cancelar", in the language
        of the window and the font scale), or narrow without any."""
        buttons = [*self.cancel_buttons, *self.stop_buttons]
        widths = [button.sizeHint().width() + scaled(BUTTON_MARGIN) for button in buttons]
        header = self.tree.header()
        if header is not None:
            header.resizeSection(CANCEL, max([scaled(CANCEL_PX), *widths]))

    def _on_item_clicked(self, item: QTreeWidgetItem, column: int) -> None:
        """A row whose run the history knows, anywhere but its button's column: its folder."""
        run = item.data(0, RUN_ROLE)
        if column == CANCEL or not isinstance(run, Run):
            return
        self.hide()
        self.open_requested.emit(run)

    def _set_page(self, page: int) -> None:
        self._page = page
        for index, widget in enumerate(self._pages):
            widget.setVisible(index == page)
        self._fit()

    def _fit(self) -> None:
        """The table as tall as its rows, up to ``MAX_ROWS``; the popup follows."""
        if self._page == TABLE:
            sections = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
            rows = sum(1 + item.childCount() for item in sections if item is not None)
            height = max(self.tree.sizeHintForRow(0), scaled(20))
            header = self.tree.header()
            top = header.sizeHint().height() if header is not None else 0
            self.tree.setFixedHeight(top + min(rows, MAX_ROWS) * height + 4)
        self.adjustSize()

    def _on_theme_changed(self, _name: str) -> None:
        self._history_icon()
        if self._shown is not None:
            self.show_snapshot(*self._shown)

    def _on_scale_changed(self, _scale: float) -> None:
        self.setFixedWidth(scaled(WIDTH))
        self.tree.setIndentation(scaled(INDENT))
        header = self.tree.header()
        if header is not None:
            header.setMinimumSectionSize(scaled(CANCEL_PX))
            header.resizeSection(CANCEL, scaled(CANCEL_PX))
        if self._shown is not None:
            self.show_snapshot(*self._shown)  # the buttons take the new size
        self._fit()

    # -- showing -----------------------------------------------------------------------------
    def popup_below(self, anchor: QWidget) -> None:
        """Open under ``anchor``, its right edge on the anchor's, inside the screen."""
        self._fit()
        corner = anchor.mapToGlobal(QPoint(anchor.width(), anchor.height() + 4))
        x, y = corner.x() - self.width(), corner.y()
        screen = anchor.screen()
        if screen is not None:
            area = screen.availableGeometry()
            x = max(area.left(), min(x, area.right() - self.width()))
            y = max(area.top(), min(y, area.bottom() - self.height()))
        self.move(x, y)
        self.show()
        self.setFocus()
