""" "Cancelar simulação…" in the cluster mode and the cancel buttons of the queue popup (spec 70 R4–R5,
spec 120 R3).

The method is never chosen, it follows where the user clicked: a folder (or a ``.qsub``, its folder)
stops the user's job running there with ``<prefix>.EXIT``, one per prefix of its SCF, relax and
vc-relax inputs (spec 71 R2); a button of the popup deletes a job still waiting with ``qdel``. That
button is disabled only when ``cluster.delete_command`` is empty: an action in progress is checked
when it is clicked, with a toast (spec 71 R6). The button of a running job that Lain submitted
(its folder from the run history, spec 120) starts the same stop as the folder's item, with every
check: the history's folder is only where it looks. ``core/remote/job_cancel.py`` checks a fresh queue
before the dialog and again right before acting; the dialog shows the job, the method and the exact
command, "Voltar" by default. The pool, the password, the LED and the listing again are
``ui/cluster/job_actions.py``'s: one action on the cluster at a time, submitting included.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import PurePosixPath

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QMenu, QWidget

from ...core.config import AppConfig
from ...core.remote.actions import checked_dir
from ...core.remote.cluster_jobs import Job
from ...core.remote.failure import RemoteFailure
from ...core.remote.history.store import Run
from ...core.remote.job_cancel import (
    Done,
    NotRunning,
    Refused,
    StopPlan,
    delete_line,
    delete_waiting,
    plan_stop,
    stop,
)
from ...i18n import _
from ..dialogs.cluster_action import ask_cancel
from ..widgets.cluster.remote_model import RemotePath
from ..widgets.shell.workspace_tabs import add_action
from ..widgets.toast import Toast
from .job_actions import SCRIPT_SUFFIX, WAIT, JobActionsController
from .jobs_controller import JobsController
from .remote_controller import RemoteController

log = logging.getLogger(__name__)

CANCEL = _("Cancelar simulação…")
CHECKING = _("Conferindo o job no cluster…")
STOPPING = _("Criando o arquivo de parada…")
DELETING = _("Cancelando o job na fila…")
NO_QUEUE = _(
    "Cancelar precisa de cluster.jobs_command: é o qstatus que diz se a simulação está rodando."
)
NO_DELETE = _("Cancelamento da fila desligado: cluster.delete_command está vazio no config.yaml.")
NOTE_EXIT = _(
    "Um arquivo por prefix dos inputs de scf, relax e vc-relax da pasta. O pw.x procura o seu "
    'durante a execução, para de forma limpa ("Program stopped by user request") e o apaga. Num '
    "script do Lain, que confere cada passo (check_step), o job termina aí e o e-mail avisa a "
    "falha. Num script antigo ou escrito à mão, um pw.x seguinte com o mesmo prefix (nscf, bands) "
    "ainda roda, a partir do cálculo interrompido, e os demais programas (bands.x, projwfc.x…) "
    "também; com outro prefix desta lista, para logo na primeira verificação. Se nenhum pw.x "
    "estiver rodando agora, o arquivo fica na pasta e a próxima submissão avisa."
)
NOTE_QDEL = _("Antes do qdel o Lain consulta a fila de novo: se o job já começou, nada é feito.")

Rows = list[list[tuple[str, str]]]


class JobCancelController(QObject):
    done = pyqtSignal(object)  # the end of a cancellation: its answer, or None (declined)

    def __init__(
        self,
        actions: JobActionsController,
        jobs: JobsController,
        remote: RemoteController,
        toast: Toast,
        config: Callable[[], AppConfig],
        dialog_parent: QWidget,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.actions, self.jobs, self.remote, self.toast = actions, jobs, remote, toast
        self._config, self._dialog_parent = config, dialog_parent
        self._pending: tuple[AppConfig, str | None] | None = None  # the action's config, password
        self._folder: str | None = None  # the folder whose stop file is being created

    @classmethod
    def for_window(cls, window) -> JobCancelController:
        controller = cls(
            window.job_actions,
            window.jobs,
            window.remote,
            window.toast,
            lambda: window.config,
            window,
            parent=window,
        )
        window.remote.menu_hooks.append(controller.add_to_menu)
        popup = window.jobs.popup
        popup.cancel_requested.connect(controller.cancel_waiting)
        popup.cancel_reason = controller.waiting_blocked
        popup.stop_requested.connect(controller.stop_from_queue)
        popup.stop_reason = controller.running_blocked
        return controller

    # -- a running job: the menu of a folder -----------------------------------------------------
    def add_to_menu(self, menu: QMenu, items: list[RemotePath]) -> None:
        """ "Cancelar simulação…" for one folder or one ``.qsub`` (its folder)."""
        if len(items) != 1:
            return
        item = items[0]
        if item.is_dir:
            folder = item.path
        elif item.path.endswith(SCRIPT_SUFFIX):
            folder = str(PurePosixPath(item.path).parent)
        else:
            return
        reason = self.stop_blocked(folder)
        add_action(
            menu, CANCEL, lambda: self.start_stop(folder), enabled=not reason, tooltip=reason
        )

    def stop_blocked(self, folder: str) -> str:
        """Why a job running in ``folder`` cannot be cancelled now; "" when it can."""
        config = self._config()
        if not config.cluster.jobs_command:
            return NO_QUEUE
        try:
            checked_dir(config, folder)
        except ValueError as exc:
            return str(exc)
        return WAIT if self.actions.busy_now else ""

    def start_stop(self, folder: str) -> None:
        """Check on the cluster that a job of the user runs in ``folder``; the dialog follows."""
        if self.stop_blocked(folder):
            return
        config = self._config()
        go_on, password = self.actions.password(config)
        if not go_on:
            return
        self._pending = (config, password)
        self.actions.run(
            CHECKING, plan_stop, config, folder, password, on_done=self._on_stop_planned
        )

    # -- a running job: the button of the queue popup (spec 120 R3) ---------------------------------
    def running_blocked(self, run: Run) -> str:
        """Why the stop button of ``run``'s job is disabled; "" when it is not. An action in
        progress is not a reason here, as for a waiting job."""
        reason = self.stop_blocked(run.remote_dir)
        return "" if reason == WAIT else reason

    def stop_from_queue(self, run: Run) -> None:
        """The popup closes; then the stop of the folder the history gave, as its menu item does
        (the queue and its ``.o<id>`` decide). What keeps it from starting is a toast."""
        self.jobs.popup.hide()
        reason = self.stop_blocked(run.remote_dir)
        if reason:
            self.toast.show_message(reason, "warning")
            return
        log.info("action: stop job %s from the queue popup", run.job_id)
        self.start_stop(run.remote_dir)

    def _on_stop_planned(self, result: StopPlan | NotRunning | RemoteFailure) -> None:
        pending, self._pending = self._pending, None
        if pending is None:
            return
        if not isinstance(result, StopPlan):
            self._tell(result)
            self.done.emit(result)
            return
        self.actions.report(None)
        config, password = pending
        account, folder = config.cluster.account, result.remote_dir
        rows: Rows = [
            [
                (_("Job"), job.name),
                (_("ID"), job.job_id),
                (_("Dono"), job.owner or ""),
                (_("Início"), job.date),
                (_("Núcleos"), str(job.slots)),
                (_("Pasta"), f"{account}:{folder}"),
            ]
            for job in result.jobs
        ]
        files = ", ".join(
            f"{source.prefix}.EXIT ({', '.join(source.inputs)})" for source in result.sources
        )
        method = _("arquivo de parada do pw.x: {files}").format(files=files)
        if not ask_cancel(self._dialog_parent, rows, method, NOTE_EXIT, result.line):
            self.done.emit(None)
            return
        self._folder = folder
        self.actions.run(STOPPING, stop, config, result, password, on_done=self._on_answer)

    # -- a waiting job: the button of the queue popup --------------------------------------------
    def waiting_blocked(self, _job: Job) -> str:
        """Why the button of a waiting job is disabled; "" when it is not (the popup asks per row).
        An action in progress is not a reason here: it may end while the popup is open."""
        return "" if self._config().cluster.delete_command else NO_DELETE

    def cancel_waiting(self, job: Job) -> None:
        """The popup closes first; then the dialog, and ``qdel`` once confirmed and checked. What
        keeps it from running now is a toast, never silence."""
        self.jobs.popup.hide()
        reason = self.waiting_blocked(job) or (WAIT if self.actions.busy_now else "")
        if reason:
            self.toast.show_message(reason, "warning")
            return
        config = self._config()
        try:
            line = delete_line(config, job)
        except ValueError as exc:
            failure = RemoteFailure(str(exc), local=True)
            self._tell(failure)
            self.done.emit(failure)
            return
        go_on, password = self.actions.password(config)
        if not go_on:
            return
        rows: Rows = [
            [
                (_("Job"), job.name),
                (_("ID"), job.job_id),
                (_("Dono"), job.owner or ""),
                (_("Envio"), job.date),
                (_("Núcleos"), str(job.slots)),
                (_("Pasta"), _("não informada pelo qstatus")),
            ]
        ]
        method = _("qdel {job_id} (o job sai da fila antes de começar)").format(job_id=job.job_id)
        if not ask_cancel(self._dialog_parent, rows, method, NOTE_QDEL, line):
            self.done.emit(None)
            return
        self._folder = None
        self.actions.run(DELETING, delete_waiting, config, job, password, on_done=self._on_answer)

    # -- the answer ------------------------------------------------------------------------------
    def _on_answer(self, result: Done | Refused | RemoteFailure) -> None:
        folder, self._folder = self._folder, None
        self._tell(result)
        if not isinstance(result, RemoteFailure) or result.answered:
            self.jobs.refresh()  # the job leaves the queue, now or at pw.x's next check
            if folder is not None:
                self.actions.list_again(folder)  # the new <prefix>.EXIT
        self.done.emit(result)

    def _tell(self, result: Done | Refused | NotRunning | RemoteFailure) -> None:
        """The toast, and what the answer tells the LED."""
        if isinstance(result, RemoteFailure):
            text = _("O cancelamento falhou: {message}").format(message=result.message)
            self.toast.show_message(text, "error")
            self.actions.report(result)
            return
        self.actions.report(None)
        level = "warning" if isinstance(result, Refused) else "info"
        self.toast.show_message(result.message, level)
