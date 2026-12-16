"""The run history: kept up to date with the queue (spec 118 R4.2, R7) and shown in the "Histórico"
page of the left panel (spec 119).

Every answer of the queue the jobs indicator receives (``JobsController.fetched``), the first one
after Lain opens included, updates the history in a pool of its own (one thread, no Qt parent): one
update at a time; an answer that arrives while one runs waits, and only the latest one is kept. A
queue that could not be read changes nothing. The config is read at each update, so a reloaded one
moves the history to its ``paths.local_root``. A history that cannot be used is reported once per
root and left alone for the rest of the session. "Atualizar status" of the panel runs in that pool
too, one row at a time.

The panel (``ui/widgets/cluster/history_panel.py``) is read again when the sidebar or the menu shows
it and after every ``changed``; its reading, "Remover do histórico" and "Limpar histórico" touch only the database,
in the global pool, so they never wait behind an evaluation over ssh. A click on a row
opens its folder (``run_folder.py``); the link of a failure, its file in the viewer (spec 137 R3). The
chip of the panel is remembered in QSettings (``history/filter``, spec 137 R2), and the queue popup's
"Histórico" shows the panel.

The runs still waiting or running stay in memory, read again after every update and every reading
of the panel, for the queue popup (spec 120): ``run_of`` gives a job's run, whose name opens its
folder there as here.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Hashable
from pathlib import Path

from PyQt6.QtCore import QObject, QPoint, QSettings, QThreadPool, pyqtSignal

from ...core.config import AppConfig
from ...core.remote.cluster_jobs import Job, JobsSnapshot
from ...core.remote.failure import RemoteFailure
from ...core.remote.history.folders import relative_folder
from ...core.remote.history.lifecycle import run_for
from ...core.remote.history.store import ACTIVE, FINISHED, Run
from ...core.remote.history.update import (
    HistoryOff,
    Updated,
    active_runs,
    clear_finished,
    read_panel,
    refresh_run,
    remove_runs,
    update_history,
)
from ...core.tasks import TaskGroup
from ...i18n import _, ngettext
from ..dialogs.run_details import RunDetailsDialog, ask_clear_history
from ..shell.layout_controller import LayoutController
from ..widgets.cluster.history_filters import ALL
from ..widgets.cluster.history_panel import HistoryPanel
from ..widgets.cluster.history_rows import RowView
from ..widgets.cluster.jobs_popup import JobsPopup
from ..widgets.cluster.run_texts import reason_text, status_text
from .run_folder import RunFolderOpener
from .run_history_menu import history_menu

log = logging.getLogger(__name__)

KEY = "run_history"
REFRESH_KEY = "refresh"
PAGE = "history"
FILTER_KEY = "history/filter"
TIMEOUT_MS = 5000
NO_QUEUE = _(
    "Atualizar precisa de cluster.jobs_command: é o qstatus que diz se o job ainda está na fila."
)
REFRESHING = _("Aguarde: o status do histórico está sendo atualizado.")
NOTHING_TO_CLEAR = _("Nada a limpar: só há execuções na fila ou em execução.")
OFF = _("O histórico de execuções está desligado: {reason}")
CLEAR_TIP = _("Limpar histórico: apaga as execuções terminadas")


def _shown(runs: tuple[Run, ...]) -> list[tuple[int, str, str, str, str]]:
    """What the queue popup shows of ``runs``: a change of status alone does not build it again."""
    return [(run.id, run.account, run.job_id, run.job_name, run.remote_dir) for run in runs]


class RunHistoryController(QObject):
    changed = pyqtSignal()  # rows of the history changed
    loaded = pyqtSignal()  # the panel shows a new reading (tests wait on it)
    refreshed = pyqtSignal(object)  # each answer of "Atualizar status" (tests wait on it)

    def __init__(
        self,
        config: Callable[[], AppConfig],
        password: Callable[[AppConfig], str | None],
        warn: Callable[[str], None],
        panel: HistoryPanel,
        layout: LayoutController,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self._config, self._password, self._warn = config, password, warn
        self.panel, self.layout = panel, layout
        self._pool = QThreadPool()  # no Qt parent (CLAUDE.md, Threading)
        self._pool.setMaxThreadCount(1)
        self._tasks = TaskGroup(self._pool)
        # The database only (reading, removing, clearing, the local folder of a row): quick, in the
        # global pool. The list is read again only from the callbacks of a change, so the order of
        # the pool does not matter.
        self.local_tasks = TaskGroup()
        self._pending: JobsSnapshot | None = None
        self._busy = False
        self._stopped = False
        self._off: set[Path] = set()  # the roots whose history cannot be used (told once)
        self._refresh_queue: list[int] = []
        self._refresh_with: tuple[AppConfig, str | None] | None = None
        self._dialog: RunDetailsDialog | None = None
        self._active: tuple[Run, ...] = ()  # the runs still in the queue (spec 120 R1)
        self.popup: JobsPopup | None = None  # the queue popup, built again when they change
        # Set by ``for_window``: the password asked as "Submeter…" does, the notices, the LED and
        # the opening of a row's folder.
        self.ask_password: Callable[[AppConfig], tuple[bool, str | None]] = lambda config: (
            True,
            password(config),
        )
        self.tell: Callable[[str, str, int], None] = lambda _text, _level, _ms: None
        self.report: Callable[[RemoteFailure | None], None] = lambda _failure: None
        self.opener: RunFolderOpener | None = None
        self.open_file: Callable[[Path], None] = lambda _path: None
        self.settings: QSettings | None = None  # where the chosen chip is kept
        layout.add_left_page(PAGE, panel)
        panel.back_requested.connect(layout.show_tree)
        panel.open_requested.connect(self.open_run_folder)
        panel.menu_requested.connect(self.show_menu)
        panel.clear_requested.connect(self.ask_clear)
        panel.filter_changed.connect(self._remember_filter)
        panel.file_requested.connect(self.open_log)
        self.changed.connect(self.reload)
        panel.set_clear_state(False, NOTHING_TO_CLEAR)

    @classmethod
    def for_window(cls, window) -> RunHistoryController:
        """Its page in the window's left panel, the sidebar's "Histórico" and the queue's answers.
        ``window.job_actions`` exists already (``cluster_controllers``): its password dialog."""
        controller = cls(
            lambda: window.config,
            lambda config: window.sync.typed_password(config.cluster),
            lambda text: window.toast.show_message(text, "warning"),
            HistoryPanel(window.theme),
            window.panel_layout,
            parent=window,
        )
        controller.ask_password = window.job_actions.password
        controller.tell = window.toast.tell
        controller.report = window.sync.report_remote
        controller.open_file = window.open_file
        controller.use_settings(window.settings)
        project = window.project
        controller.opener = RunFolderOpener(
            lambda: window.config,
            window.remote,
            window.navigation.go_to,
            lambda: (project.view_root, project.project),
            window.toast.tell,
            controller.local_tasks,
            parent=controller,
        )
        popup = controller.popup = window.jobs.popup
        popup.run_of = controller.run_of
        popup.folder_label = controller.folder_label
        popup.open_requested.connect(controller.open_run_folder)
        popup.history_requested.connect(controller.show_panel)
        popup.history_button.setVisible(True)
        window.jobs.fetched.connect(controller.on_fetched)
        window.activity.history_requested.connect(controller.toggle_panel)
        window.sync.cluster_changed.connect(controller.on_cluster_changed)
        return controller

    @property
    def busy(self) -> bool:
        """An update of the queue or an "Atualizar status" under way."""
        return self._busy or self._refresh_with is not None

    def on_fetched(self, result: JobsSnapshot | RemoteFailure) -> None:
        """An answer of the queue: update the history now, or after the update that runs."""
        if self._stopped or not isinstance(result, JobsSnapshot):
            return
        if self._busy:
            self._pending = result
            return
        self._start(result)

    def _start(self, snapshot: JobsSnapshot) -> None:
        config = self._config()
        if Path(config.paths.local_root) in self._off:
            return
        self._busy = True
        self._tasks.submit(
            KEY,
            update_history,
            config,
            snapshot,
            self._password(config),
            on_done=self._on_done,
            on_error=self._on_error,
        )

    def _on_done(self, _key: Hashable, result: Updated | HistoryOff) -> None:
        self._busy = False
        if isinstance(result, HistoryOff):
            self._set_active([])
            root = Path(self._config().paths.local_root)
            if root not in self._off:
                self._off.add(root)
                text = OFF
                self._warn(text.format(reason=result.reason))
        else:
            self._read_active()
            if result.changed:
                self.changed.emit()
        self._next()

    def _on_error(self, _key: Hashable, error: Exception) -> None:
        self._busy = False
        log.error("cluster: run history update failed", exc_info=error)
        self._next()

    def _next(self) -> None:
        pending, self._pending = self._pending, None
        if pending is not None and not self._stopped:
            self._start(pending)

    # -- the runs in the queue (spec 120 R1) --------------------------------------------------------
    def run_of(self, job: Job) -> Run | None:
        """The run of ``job`` (the queue popup asks per row of the user); None when the history
        does not know it, or is off."""
        account = self._config().cluster.account
        return run_for(job, (run for run in self._active if run.account == account))

    def folder_label(self, remote_dir: str) -> str:
        """A run's folder as the popup shows it: below ``paths.remote_root``."""
        return relative_folder(self._config(), remote_dir)

    def _read_active(self) -> None:
        if not self._stopped:
            self.local_tasks.submit(
                "active",
                active_runs,
                self._config(),
                on_done=self._on_active,
                on_error=self._on_error_local,
            )

    def _on_active(self, _key: Hashable, result: list[Run] | HistoryOff) -> None:
        self._set_active([] if isinstance(result, HistoryOff) else result)

    def _set_active(self, runs: list[Run]) -> None:
        """Keep ``runs``; the popup is built again only when what it shows of them changed."""
        active = tuple(runs)
        changed = _shown(active) != _shown(self._active)
        self._active = active
        if changed and self.popup is not None:
            self.popup.refresh_rows()

    def cancel(self) -> None:
        """Window close (the "cancelar" step): no more updates; a running one is cancelled and its
        ssh killed like the listings'."""
        self._stopped = True
        self._pending = None
        self._refresh_queue.clear()
        self._tasks.shutdown(0)
        self.local_tasks.shutdown(0)
        self._busy = False
        self._refresh_with = None

    # -- the panel (spec 119) ----------------------------------------------------------------------
    def toggle_panel(self) -> None:
        """The sidebar's "Histórico": its page, or the panel hidden when it is in view."""
        self.layout.toggle_left(PAGE)
        self.reload()

    def show_panel(self) -> None:
        """ "Histórico de execuções" of the "Cluster" menu."""
        self.layout.set_left_mode(PAGE)
        self.reload()

    def on_cluster_changed(self, _label: str, state: str) -> None:
        """A config without a cluster (reloaded): its page goes with the button, the queue popup's
        "Histórico" included."""
        if self.popup is not None:
            self.popup.history_button.setVisible(state != "disabled")
        if state == "disabled" and self.layout.left_shown(PAGE):
            self.layout.show_tree()

    def use_settings(self, settings: QSettings) -> None:
        """The chip chosen in an earlier session, shown from now on."""
        self.settings = settings
        self.panel.set_filter(str(settings.value(FILTER_KEY, ALL)))

    def _remember_filter(self, key: str) -> None:
        log.debug("action: history filter %s", key)
        if self.settings is not None:
            self.settings.setValue(FILTER_KEY, key)

    def open_log(self, path: Path) -> None:
        """The link of a failure: the local copy of the file that judged it, in the viewer."""
        log.info("action: history opens %s", path)
        self.open_file(path)

    def reload(self) -> None:
        """Read the history again, when its page is the left panel's (shown or hidden: the top bar
        shows the panel back without asking here). Never on a page change of the stack itself: a
        window freed without closing switches pages while its widgets go."""
        if self._stopped or self.layout.left_mode() != PAGE:
            return
        self.local_tasks.submit(
            "load",
            read_panel,
            self._config(),
            on_done=self._on_loaded,
            on_error=self._on_error_local,
        )

    def _on_loaded(
        self, _key: Hashable, result: tuple[list[Run], dict[int, Path]] | HistoryOff
    ) -> None:
        if isinstance(result, HistoryOff):
            text = OFF
            self.tell(text.format(reason=result.reason), "warning", TIMEOUT_MS)
            result = ([], {})
        runs, logs = result
        config = self._config()
        self._set_active([run for run in runs if run.status in ACTIVE])
        self.panel.set_runs(
            [
                RowView(
                    run, relative_folder(config, run.remote_dir), reason_text(run), logs.get(run.id)
                )
                for run in runs
            ]
        )
        finished = sum(run.status in FINISHED for run in runs)
        self.panel.set_clear_state(finished > 0, CLEAR_TIP if finished else NOTHING_TO_CLEAR)
        self.loaded.emit()

    def _on_error_local(self, key: Hashable, error: Exception) -> None:
        log.error("file: run history %s failed", key, exc_info=error)

    def open_run_folder(self, run: Run) -> None:
        """The folder of ``run`` in the current mode, or the nearest one above it (spec 119 R2)."""
        if self.opener is not None:
            self.opener.open(run)

    # -- the menu (R3) ------------------------------------------------------------------------------
    def show_menu(self, runs: list[Run], pos: QPoint) -> None:
        if not runs:
            return
        menu = history_menu(self, runs)
        menu.exec(pos)
        menu.deleteLater()

    def remove(self, run_ids: list[int]) -> None:
        """ "Remover do histórico": the rows only, never a folder; no question."""
        log.info("action: remove %d row(s) from the run history", len(run_ids))
        self.local_tasks.submit(
            "remove",
            remove_runs,
            self._config(),
            run_ids,
            on_done=self._on_removed,
            on_error=self._on_error_local,
        )

    def _on_removed(self, _key: Hashable, result: int | HistoryOff) -> None:
        if isinstance(result, HistoryOff):
            self._warn(OFF.format(reason=result.reason))
            return
        text = ngettext(
            "{n} registro removido do histórico.", "{n} registros removidos do histórico.", result
        )
        self.tell(text.format(n=result), "info", TIMEOUT_MS)
        self.changed.emit()

    def refresh_blocked(self) -> str:
        """Why "Atualizar status" is off; "" when it is on."""
        if not self._config().cluster.jobs_command:
            return NO_QUEUE
        return REFRESHING if self._refresh_with is not None else ""

    def refresh(self, run_ids: list[int]) -> None:
        """ "Atualizar status": each row decided again (spec 118 R6), one at a time."""
        if self.refresh_blocked():
            return
        config = self._config()
        go_on, password = self.ask_password(config)
        if not go_on:
            return
        log.info("action: refresh the status of %d history row(s)", len(run_ids))
        self._refresh_queue = list(run_ids)
        self._refresh_with = (config, password)
        self._next_refresh()

    def _next_refresh(self) -> None:
        with_ = self._refresh_with
        if self._stopped or with_ is None or not self._refresh_queue:
            self._refresh_with = None
            self._refresh_queue.clear()
            return
        config, password = with_
        self._tasks.submit(
            REFRESH_KEY,
            refresh_run,
            config,
            self._refresh_queue.pop(0),
            password,
            on_done=self._on_refreshed,
            on_error=self._on_refresh_error,
        )

    def _on_refreshed(
        self, _key: Hashable, result: Run | RemoteFailure | HistoryOff | None
    ) -> None:
        if isinstance(result, Run):
            self.report(None)
            text = _("Estado de {job}: {state}.").format(
                job=result.job_name, state=status_text(result.status)
            )
            self.tell(text, "info", TIMEOUT_MS)
            self.changed.emit()
        elif isinstance(result, RemoteFailure):
            self.report(result)
            self._warn(result.message)
            if not result.answered:  # the cluster was not reached: the rest would fail too
                self._refresh_queue.clear()
        elif isinstance(result, HistoryOff):
            self._warn(OFF.format(reason=result.reason))
            self._refresh_queue.clear()
        else:  # the row is gone
            self.changed.emit()
        self.refreshed.emit(result)
        self._next_refresh()

    def _on_refresh_error(self, _key: Hashable, error: Exception) -> None:
        log.error("cluster: run history refresh failed", exc_info=error)
        self.refreshed.emit(None)
        self._next_refresh()

    def show_details(self, run: Run) -> None:
        """ "Detalhes…": every field of the row, in a dialog of its own."""
        self.close_dialog()
        dialog = RunDetailsDialog(run, self.panel.window())
        dialog.finished.connect(self._on_dialog_finished)
        self._dialog = dialog
        dialog.open()

    def _on_dialog_finished(self, _result: int) -> None:
        self._dialog = None

    def close_dialog(self) -> bool:
        """Window close: the details dialog goes; it never refuses."""
        dialog, self._dialog = self._dialog, None
        if dialog is not None:
            dialog.close()
        return True

    # -- "Limpar histórico" (R4) ------------------------------------------------------------------
    def ask_clear(self) -> None:
        runs = self.panel.runs()
        finished = sum(run.status in FINISHED for run in runs)
        if not finished:
            return
        if not ask_clear_history(self.panel.window(), finished, len(runs) - finished):
            return
        log.info("action: clear the run history")
        self.local_tasks.submit(
            "clear",
            clear_finished,
            self._config(),
            on_done=self._on_removed,
            on_error=self._on_error_local,
        )
