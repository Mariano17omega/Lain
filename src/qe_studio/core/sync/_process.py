"""One rsync run driven through QProcess, shared by the pull (``controller.SyncController``) and the
push (``push.PushController``, spec 27).

Stages: rsync version → dry run → plan (local stats in a worker) → ``plan_ready`` and
``confirm_plan()`` → transfer → report. The run never blocks the GUI thread and never opens
dialogs; subclasses say which commands run, how a plan is built and used, and what the report says.
"""

from __future__ import annotations

import logging
import shlex
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar

from PyQt6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, pyqtSignal

from ...i18n import _, ngettext
from ..config import AppConfig
from ..tasks import TaskHandle, run_task
from .command import tail
from .report import DETAILS_MAX_FILES, SyncReport, SyncStatus
from .rsync import (
    Endpoint,
    child_env,
    parse_delivered,
    parse_progress,
    parse_version,
    version_command,
)
from .rsync_errors import (
    PARTIAL,
    cause_line,
    dry_run_gaps,
    explain_failure,
    is_auth_failure,
    is_connection_failure,
    only_vanished,
)

log = logging.getLogger(__name__)

KILL_GRACE_MS = 3000
RSYNC_MISSING = _("rsync não encontrado (sync.rsync_binary).")


class RsyncRun(QObject):
    stage_changed = pyqtSignal(str)
    progress_changed = pyqtSignal(int, str)  # percent (-1 = indeterminate), detail
    plan_ready = pyqtSignal(object)  # the plan, with something to transfer: confirm_plan() answers
    transfer_started = pyqtSignal(int)  # files to transfer, before its stage and progress
    finished = pyqtSignal(object)  # SyncReport (or a subclass)

    LISTING: ClassVar[str] = _("Listando arquivos no cluster…")
    PLANNING: ClassVar[str] = _("Comparando datas de modificação…")

    def __init__(
        self,
        config: AppConfig,
        parent: QObject | None = None,
        extra_args: list[str] | None = None,
        password: str | None = None,
    ):
        super().__init__(parent)
        self.config = config
        self.extra_args = extra_args or []
        self.password = password  # typed by the user for this session; never persisted
        self._process: QProcess | None = None
        self._cancelled = False
        self._local_dir = Path()
        self._remote = Endpoint("")
        self._transfer: list[str] = []
        self._transfer_began = 0.0  # epoch seconds
        self._delivered: list[str] = []  # the files of ``_transfer`` that arrived
        # Files of ``_transfer`` it skipped on purpose (``--ignore-existing``): not left out.
        self._kept: tuple[str, ...] = ()
        self._not_read: tuple[str, ...] = ()  # what could not be read: left out of the sync
        self._env: dict[str, str] = {}  # of every child of this run (``_prepare_env``)
        self._stderr = ""
        self._version: tuple[int, ...] | None = None
        self._running = False
        self._awaiting_plan = False  # plan_ready emitted, confirm_plan() not called yet
        self._plan_task: TaskHandle | None = None  # cancelled with the run: its plan is dropped
        self._reset()

    @property
    def running(self) -> bool:
        return self._running

    # -- public API -------------------------------------------------------------------------------
    def start(self, local_dir: Path, remote: Endpoint) -> None:
        if self._running:
            raise RuntimeError("sync already running")
        log.info("sync: start %s local=%s remote=%s", type(self).__name__, local_dir, remote.spec())
        self._running = True
        self._cancelled = False
        self._local_dir = Path(local_dir)
        self._remote = remote
        self._transfer = []
        self._delivered = []
        self._kept = ()
        self._not_read = ()
        self._env = {}
        self._version = None
        self._awaiting_plan = False
        self._reset()
        self.stage_changed.emit(self.LISTING)
        self.progress_changed.emit(-1, remote.spec())
        self._step(self._prepare_env)

    def confirm_plan(self, accepted: bool) -> None:
        """Answer to ``plan_ready``: go on with the plan, or end the run as CANCELLED."""
        if not self._running or not self._awaiting_plan:
            return
        self._awaiting_plan = False
        log.info("sync: plan accepted=%s", accepted)
        if accepted:
            self._step(self._accepted)
        else:
            self._finish(SyncStatus.CANCELLED)

    def cancel(self) -> None:
        if not self._running:
            return
        self._cancelled = True
        if self._plan_task is not None:
            self._plan_task.cancel()
        process = self._process
        if process is not None and process.state() != QProcess.ProcessState.NotRunning:
            self.stage_changed.emit(_("Cancelando…"))
            process.terminate()
            QTimer.singleShot(KILL_GRACE_MS, self._kill_if_running)
        else:
            self._finish(SyncStatus.CANCELLED)

    def shutdown(self, timeout_ms: int = 5000) -> bool:
        """Cancel and wait for rsync to exit (window close); False when it had to be killed."""
        process = self._process
        self.cancel()
        if process is None or process.state() == QProcess.ProcessState.NotRunning:
            return True
        if process.waitForFinished(timeout_ms):
            return True
        process.kill()
        process.waitForFinished(1000)
        return False

    # -- what a subclass says ---------------------------------------------------------------------
    def _reset(self) -> None:
        """Set the subclass's own state, fresh (``__init__`` and every ``start``)."""

    def _dry_run_command(self) -> list[str]:
        raise NotImplementedError

    # Runs in a worker: (dry-run stdout, local folder) → plan. A plain function (staticmethod).
    _build_plan: Callable[[str, Path], Any]

    def _use_plan(self, plan: Any) -> None:
        """Keep the plan, then finish, emit ``plan_ready`` (``_awaiting_plan``) or go on."""
        raise NotImplementedError

    def _accepted(self) -> None:
        """The plan was confirmed."""
        raise NotImplementedError

    def _arrived(self, code: int, stdout: str) -> list[str]:
        """The files of ``_transfer`` that arrived: all of them when rsync ended well, else the ones
        its stdout names. A subclass that may skip files on purpose sets ``_kept`` here."""
        return self._transfer if code == 0 else parse_delivered(stdout, self._transfer)

    def _discard_partial(self) -> None:
        """A transfer failed or was cancelled: clean what it may have left behind."""

    def _report(
        self, status: SyncStatus, error: str | None, connection_failed: bool, auth_failed: bool
    ) -> SyncReport:
        raise NotImplementedError

    # -- stages -----------------------------------------------------------------------------------
    def _step(self, stage, *args) -> None:
        """Run a stage; an unexpected error (e.g. the local folder cannot be created) ends the
        sync as FAILED instead of leaving it, and its dialog, running forever."""
        try:
            stage(*args)
        except Exception as exc:
            self._unexpected(exc)

    def _unexpected(self, exc: BaseException) -> None:
        log.error("sync stage failed", exc_info=exc)
        self._kill_if_running()
        self._finish(
            SyncStatus.FAILED,
            error=_("erro inesperado ({name}: {exc})").format(name=type(exc).__name__, exc=exc),
        )

    def _planning_stage(self) -> str:
        return self.PLANNING

    def _prepare_env(self) -> None:
        """The children's environment, in a worker: with a password it reads the askpass wrapper
        from the disk, and writes it the first time."""
        self._plan_task = run_task(
            child_env,
            self.config.cluster,
            None,
            self.password,
            on_done=self._on_env_ready,
            on_error=self._on_plan_failed,
        )

    def _on_env_ready(self, env: dict[str, str]) -> None:
        if self._running:  # a cancelled run's environment never arrives: cancel() dropped it
            self._env = env
            self._step(self._check_version)

    def _check_version(self) -> None:
        argv = version_command(self.config.sync.rsync_binary)
        self._launch(argv, self._on_version, start_error=RSYNC_MISSING)

    def _on_version(self, _code: int, stdout: str) -> None:
        if self._cancelled:
            self._finish(SyncStatus.CANCELLED)
            return
        self._version = parse_version(stdout)
        if self._version is None:
            self._finish(SyncStatus.FAILED, error=RSYNC_MISSING)
            return
        self._launch(self._dry_run_command(), self._on_dry_run_finished)

    def _on_dry_run_finished(self, code: int, stdout: str) -> None:
        if self._cancelled:
            self._finish(SyncStatus.CANCELLED)
            return
        if code != 0:
            gaps = dry_run_gaps(code, self._stderr)
            if gaps is None:
                self._fail(code)
                return
            log.warning("sync: the listing left some out (code %d): %s", code, tail(self._stderr))
            self._not_read = gaps
        self.stage_changed.emit(self._planning_stage())
        self._plan_task = run_task(
            self._build_plan,
            stdout,
            self._local_dir,
            on_done=self._on_plan,
            on_error=self._on_plan_failed,
        )

    def _on_plan(self, plan: Any) -> None:
        if self._running:  # a cancelled run's plan never arrives: cancel() dropped it
            if plan.not_read:
                log.warning("sync: %d local file(s) could not be compared", len(plan.not_read))
            self._not_read += tuple(plan.not_read)
            self._step(self._use_plan, plan)

    def _on_plan_failed(self, error: Exception) -> None:
        if self._running:  # reported as a failed sync, never lost in the worker
            self._unexpected(error)

    def _ask_plan(self, plan: Any) -> None:
        self._awaiting_plan = True
        self.stage_changed.emit(_("Aguardando confirmação…"))
        self.plan_ready.emit(plan)

    @staticmethod
    def _files_done(done: int, total: int) -> str:
        return ngettext("{done}/{total} arquivo", "{done}/{total} arquivos", total).format(
            done=done, total=total
        )

    @staticmethod
    def _sending(count: int) -> str:
        return ngettext(
            "Transferindo {count} arquivo…", "Transferindo {count} arquivos…", count
        ).format(count=count)

    def _send(self, files: list[str], argv: list[str]) -> None:
        """Transfer ``files`` (relative to the synced folder, on rsync's stdin) with ``argv``."""
        self._transfer = files
        self._transfer_began = time.time()
        self.transfer_started.emit(len(files))
        self.stage_changed.emit(self._sending(len(files)))
        self.progress_changed.emit(0, self._files_done(0, len(files)))
        stdin = ("\0".join(files) + "\0").encode("utf-8", "surrogateescape")
        self._launch(argv, self._on_transfer_finished, stdin=stdin, progress=True)

    def _on_transfer_finished(self, code: int, stdout: str) -> None:
        self._delivered = self._arrived(code, stdout)
        if self._cancelled:
            self._discard_partial()
            self._finish(SyncStatus.CANCELLED)
        elif code == 0 or (self._delivered and only_vanished(code, self._stderr)):
            arrived = set(self._delivered) | set(self._kept)
            self._not_read += tuple(path for path in self._transfer if path not in arrived)
            total = len(self._delivered)
            self.progress_changed.emit(100, self._files_done(total, total))
            self._finish(SyncStatus.DONE)
        else:
            self._discard_partial()
            self._fail(code)

    # -- helpers ----------------------------------------------------------------------------------
    def _launch(
        self,
        argv,
        on_finished,
        stdin: bytes | None = None,
        progress: bool = False,
        start_error: str | None = None,
    ):
        process = QProcess(self)
        env = QProcessEnvironment()
        for key, value in self._env.items():
            env.insert(key, value)
        process.setProcessEnvironment(env)
        chunks: list[bytes] = []
        self._stderr = ""
        begun = time.monotonic()

        def read_stdout() -> None:
            data = process.readAllStandardOutput().data()
            chunks.append(data)
            if progress:
                self._report_progress(data.decode("utf-8", "replace"))

        def read_stderr() -> None:
            self._stderr += process.readAllStandardError().data().decode("utf-8", "replace")

        def done(code: int, _status) -> None:
            read_stdout()
            read_stderr()
            ms = (time.monotonic() - begun) * 1000
            log.info("sync: exit %d in %d ms: %s", code, ms, tail(self._stderr))
            if self._process is process:
                self._process = None
            process.deleteLater()
            self._step(on_finished, code, b"".join(chunks).decode("utf-8", "surrogateescape"))

        def failed(error) -> None:
            if error == QProcess.ProcessError.FailedToStart:
                if self._process is process:
                    self._process = None
                self._finish(
                    SyncStatus.FAILED,
                    error=start_error or _("não foi possível executar {argv}").format(argv=argv[0]),
                )

        process.readyReadStandardOutput.connect(read_stdout)
        process.readyReadStandardError.connect(read_stderr)
        process.finished.connect(done)
        process.errorOccurred.connect(failed)
        self._process = process
        log.info("sync: run %s", shlex.join(argv))
        process.start(argv[0], argv[1:])
        if stdin is not None:
            process.write(stdin)
            process.closeWriteChannel()

    def _report_progress(self, chunk: str) -> None:
        update = parse_progress(chunk)
        if update is None:
            return
        total = update.files_total or len(self._transfer)
        done = update.files_done if update.files_done is not None else 0
        self.progress_changed.emit(update.percent, self._files_done(min(done, total), total))

    def _kill_if_running(self) -> None:
        process = self._process
        if process is not None and process.state() != QProcess.ProcessState.NotRunning:
            process.kill()

    def _fail(self, code: int) -> None:
        connection = is_connection_failure(code, self._stderr)
        auth = is_auth_failure(code, self._stderr)
        self._finish(SyncStatus.FAILED, self._failure_text(code), connection, auth)

    def _failure_text(self, code: int) -> str:
        """Why the run failed; a transfer that went on after a file it could not read says how many
        did not arrive."""
        if code != PARTIAL or not self._delivered:
            return explain_failure(code, self._stderr)
        missing = len(self._transfer) - len(self._delivered)
        return ngettext(
            "{missing} de {total} arquivos não foi transferido: {cause}",
            "{missing} de {total} arquivos não foram transferidos: {cause}",
            missing,
        ).format(missing=missing, total=len(self._transfer), cause=cause_line(self._stderr))

    def _finish(
        self,
        status: SyncStatus,
        error: str | None = None,
        connection_failed: bool = False,
        auth_failed: bool = False,
    ) -> None:
        if not self._running:
            return
        self._running = False
        self._awaiting_plan = False
        report = self._report(status, error, connection_failed, auth_failed)
        log.info(
            "sync: end status=%s transferred=%d skipped=%d local_newer=%d error=%s",
            report.status,
            len(report.transferred),
            len(report.skipped),
            len(report.local_newer),
            report.error,
        )
        if report.transferred:
            log.debug("sync: transferred %s", ", ".join(report.transferred[:DETAILS_MAX_FILES]))
        self.finished.emit(report)
