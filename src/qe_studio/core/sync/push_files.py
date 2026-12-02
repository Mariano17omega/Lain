"""Push of some files of one folder (spec 117): "Enviar ao cluster" of a file or of a selection of
files. The push of the folder (``push.PushController``), narrowed to the files by rsync filter
rules (``only_files_rules``), with one difference: a file the cluster has that differs is
"replace" (``build_push_plan(replace=True)``).

Order, after the preview the user accepted: the cluster versions of the "replace" files go to
``<remote_root>/trash/`` first (``plan_trash`` then ``run_trash``, spec 84: the folder listed again,
the queue asked, a job of the user in the folder blocks), in a worker; only when every one moved
does the transfer run, with ``--ignore-existing`` as always (``push_transfer_command``). The
transfer never overwrites: a file someone created on the cluster after the move is left as it is
and reported as "already exists". A move refused or failed ends the push with nothing sent; the
report says which versions are already in the trash, and where. Without ``cluster.jobs_command``
(the queue the trash's checks need) a plan with "replace" never runs.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

from ...i18n import _, ngettext
from ..config import AppConfig
from ..remote.download import only_files_rules
from ..remote.failure import RemoteFailure
from ..remote.trash import (
    Item,
    TrashBlocked,
    TrashDone,
    TrashPlan,
    plan_trash,
    run_trash,
    trash_blocked,
)
from ..remote.trash_dir import trash_of
from ..tasks import TaskHandle, run_task
from .push import PushController
from .push_plan import PushPlan, build_push_plan
from .report import PushReport, SyncStatus
from .rsync import parse_delivered, parse_dry_run, push_transfer_command

log = logging.getLogger(__name__)

NO_JOBS_COMMAND = _(
    "Substituir arquivos precisa de cluster.jobs_command: é o qstatus que diz se um job usa a "
    "pasta."
)


def _file_push_plan(stdout: str, local_dir: Path) -> PushPlan:
    return build_push_plan(parse_dry_run(stdout), local_dir, replace=True)


def move_to_trash(
    config: AppConfig, items: Sequence[Item], password: str | None, done: threading.Event
) -> TrashDone | TrashBlocked | RemoteFailure:
    """In a worker: plan the move of ``items`` (checked against the queue) and run it (checked
    again right before ``mv``); ``done`` is set at the end, whatever happened (the shutdown
    waits on it)."""
    try:
        plan = plan_trash(config, items, password)
        if not isinstance(plan, TrashPlan):
            return plan
        return run_trash(config, plan, password)
    finally:
        done.set()


class FilePushController(PushController):
    _replaced: list[tuple[str, str]]  # (file, target in the trash) of what moved
    _nothing_sent: bool
    _trash_task: TaskHandle | None
    _trash_done: threading.Event

    def __init__(
        self,
        config: AppConfig,
        names: Sequence[str],
        parent=None,  # a QObject: core/ imports Qt only in the modules test_architecture lists
        password: str | None = None,
    ):
        self.names = tuple(names)
        super().__init__(config, parent, extra_args=only_files_rules(self.names), password=password)

    def _reset(self) -> None:
        super()._reset()
        self._replaced = []
        self._nothing_sent = False
        self._trash_task = None
        self._trash_done = threading.Event()
        self._trash_done.set()

    _build_plan = staticmethod(_file_push_plan)

    def _use_plan(self, plan: PushPlan) -> None:
        plan.trash = trash_of(self.config.paths.remote_root)
        self._plan = plan
        log.info(
            "sync: file push of %d file(s) from %s, %d replaced",
            len(self.names),
            self._local_dir,
            len(plan.replaced),
        )
        if not plan.sent:
            self._finish(SyncStatus.UP_TO_DATE)
        elif reason := self._cannot_replace(plan):
            self._nothing_sent = True
            self._finish(SyncStatus.FAILED, error=reason)
        else:
            self._ask_plan(plan)

    def _items(self, plan: PushPlan) -> list[Item]:
        """The cluster paths of the "replace" files, as the trash takes them."""
        remote = PurePosixPath(self._remote.path)
        return [(str(remote / item.path), False) for item in plan.replaced]

    def _cannot_replace(self, plan: PushPlan) -> str:
        """Why the plan's "replace" files cannot go to the trash, known before the preview (no
        queue to ask, a name the trash's command refuses); "" when they can or there are none."""
        if not plan.replaced:
            return ""
        if not self.config.cluster.jobs_command.strip():
            return NO_JOBS_COMMAND
        return trash_blocked(self.config, self._items(plan))

    # -- the move, then the transfer ----------------------------------------------------------------
    def _accepted(self) -> None:
        items = self._items(self._plan)
        if not items:
            self._transfer_files()
            return
        done = self._trash_done = threading.Event()
        # The task first: a cancel from a slot of the signals below must find it and wait for it.
        self._trash_task = run_task(
            move_to_trash,
            self.config,
            items,
            self.password,
            done,
            on_done=self._on_trashed,
            on_error=self._on_trash_failed,
        )
        self.stage_changed.emit(
            ngettext(
                "Movendo {count} versão do cluster para a lixeira…",
                "Movendo {count} versões do cluster para a lixeira…",
                len(items),
            ).format(count=len(items))
        )
        self.progress_changed.emit(-1, trash_of(self.config.paths.remote_root))

    def _on_trashed(self, result: TrashDone | TrashBlocked | RemoteFailure) -> None:
        self._trash_task = None
        if not self._running:
            return
        failure: TrashBlocked | RemoteFailure | None = None
        if isinstance(result, TrashDone):
            self._replaced = [(PurePosixPath(item).name, target) for item, target in result.moved]
            failure = result.failure
        else:
            failure = result
        if self._cancelled:
            self._finish(SyncStatus.CANCELLED)
        elif failure is None:
            self._step(self._transfer_files)
        else:
            self._nothing_sent = True
            if isinstance(failure, TrashBlocked):
                self._finish(SyncStatus.FAILED, error=failure.message)
            else:
                self._finish(SyncStatus.FAILED, failure.message, failure.connection, failure.auth)

    def _on_trash_failed(self, error: Exception) -> None:
        self._trash_task = None
        if self._running:
            self._unexpected(error)

    def _transfer_files(self) -> None:
        """The new and the replaced files, never over anything (``--ignore-existing``)."""
        argv = push_transfer_command(
            self.config, self._remote, self._local_dir, self._version, self.extra_args
        )
        self._send([item.path for item in self._plan.sent], argv)

    def _arrived(self, code: int, stdout: str) -> list[str]:
        """What rsync names on stdout, even when it ended well: a file it skipped there
        (``--ignore-existing``: created on the cluster after the move) is kept, not sent."""
        arrived = parse_delivered(stdout, self._transfer)
        if code == 0:
            got = set(arrived)
            self._kept = tuple(path for path in self._transfer if path not in got)
        return arrived

    # -- cancel and close ---------------------------------------------------------------------------
    def cancel(self) -> None:
        """While the move runs, its answer is awaited, never dropped: the report must say what
        went to the trash. Nothing is sent after it."""
        if self._running and self._trash_task is not None:
            self._cancelled = True
            self.stage_changed.emit(_("Cancelando…"))
            return
        super().cancel()

    def shutdown(self, timeout_ms: int = 5000) -> bool:
        """Window close: like a push's, and waits for a move in progress up to ``timeout_ms``;
        False when it had not ended."""
        done = self._trash_done
        finished = super().shutdown(timeout_ms)
        return done.wait(timeout_ms / 1000) and finished

    def _report(
        self, status: SyncStatus, error: str | None, connection_failed: bool, auth_failed: bool
    ) -> PushReport:
        report = super()._report(status, error, connection_failed, auth_failed)
        report.existing = [*report.existing, *self._kept]
        report.replaced = list(self._replaced)
        report.nothing_sent = self._nothing_sent
        return report
