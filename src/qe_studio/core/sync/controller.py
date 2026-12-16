"""Pull synchronization state machine driving rsync through QProcess (PRD §5).

Stages: rsync version → dry run → plan → plan preview → conflict prompts → recheck of the local
files → transfer. The controller never blocks the GUI thread (processes run in ``QProcess``, the
plan's local stats and the recheck in a worker) and never opens dialogs: it emits ``plan_ready`` and
waits for ``confirm_plan()`` (spec 17 R2), then ``conflict_needed`` and waits for ``resolve()``, so
the UI (or a test) decides how to ask. The recheck (spec 27-3 R3) drops the files that changed
locally while the user was deciding.
With ``scratch`` (the copy of a remote plot into ``tmp_remote/``, spec 66 R3.2) every listed file is
transferred, whatever its action, with no question and no recheck: the preview opens only when a
file is large. The local folder is the copy, never a folder of the user.
The process handling it shares with the push is ``_process.RsyncRun``.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from ...i18n import _
from ..config import AppConfig
from ..tasks import run_task
from ._process import RsyncRun
from .partial import remove_temp_files
from .planner import (
    ConflictResolver,
    Decision,
    PlanItem,
    PlanStatus,
    Recheck,
    SyncPlan,
    build_plan,
    recheck_local,
)
from .report import SyncReport, SyncStatus
from .rsync import dry_run_command, parse_dry_run, transfer_command

log = logging.getLogger(__name__)


def _pull_plan(stdout: str, local_dir: Path) -> SyncPlan:
    """Compares the dry-run listing with the local files: one stat per file, network homes."""
    return build_plan(parse_dry_run(stdout), local_dir)


def _make_folder(local_dir: Path, files: list[str]) -> list[str]:
    """``files``, once the folder the transfer writes into exists (maybe a network home)."""
    local_dir.mkdir(parents=True, exist_ok=True)
    return files


class SyncController(RsyncRun):
    conflict_needed = pyqtSignal(object)  # PlanItem
    conflicts_resolved = pyqtSignal()  # the last conflict was decided: on to the recheck

    CHECKING = _("Conferindo arquivos locais…")
    COMPARING_CONTENT = _("Comparando o conteúdo dos arquivos…")

    _plan: SyncPlan
    _resolver: ConflictResolver | None
    _changed: list[str]  # left out of the transfer: edited locally since the preview

    def __init__(
        self,
        config: AppConfig,
        parent: QObject | None = None,
        extra_args: list[str] | None = None,
        password: str | None = None,
        scratch: bool = False,
    ):
        super().__init__(config, parent, extra_args, password)
        self.scratch = scratch

    @property
    def plan(self) -> SyncPlan:
        return self._plan

    def resolve(self, decision: Decision) -> None:
        if self._resolver is None or not self._running:
            return
        log.info("sync: conflict decision=%s", decision)
        self._resolver.resolve(Decision(decision))
        if self._resolver.cancelled:
            self._finish(SyncStatus.CANCELLED)
        else:
            # Next loop turn, not a worker: the conflict dialog that called us closes first.
            QTimer.singleShot(0, self._next_conflict)

    # -- stages -----------------------------------------------------------------------------------
    def _reset(self) -> None:
        self._plan = SyncPlan()
        self._resolver = None
        self._changed = []

    def _planning_stage(self) -> str:
        return self.COMPARING_CONTENT if self.config.sync.checksum else self.PLANNING

    def _dry_run_command(self) -> list[str]:
        return dry_run_command(
            self.config, self._remote, self._local_dir, self._version, self.extra_args
        )

    _build_plan = staticmethod(_pull_plan)

    def _use_plan(self, plan: SyncPlan) -> None:
        log.info(
            "sync: plan new=%d updates=%d local_newer=%d",
            len(plan.new),
            len(plan.conflicts),
            len(plan.local_newer),
        )
        if self.scratch:
            self._use_scratch_plan(plan)
            return
        self._plan = plan
        if self._plan.status is PlanStatus.UP_TO_DATE:
            self._finish(SyncStatus.UP_TO_DATE)
        elif self._plan.status is PlanStatus.LOCAL_NEWER:
            self._finish(SyncStatus.LOCAL_NEWER)
        elif self.config.sync.confirm_plan:
            self._ask_plan(self._plan)
        else:
            self._begin_conflicts()

    def _use_scratch_plan(self, plan: SyncPlan) -> None:
        """Spec 66 R3.2: a newer copy, an edited one, all go back to the cluster's version; only a
        file above ``LARGE_FILE_BYTES`` shows the preview (``sync.confirm_plan`` does not count)."""
        self._plan = SyncPlan(plan.items, overwrite=True)
        if not plan.items:
            self._finish(SyncStatus.UP_TO_DATE)
        elif self._plan.large:
            self._ask_plan(self._plan)
        else:
            self._start_transfer([item.path for item in plan.items])

    def _accepted(self) -> None:
        if self.scratch:
            self._start_transfer([item.path for item in self._plan.items])
        else:
            self._begin_conflicts()

    def _begin_conflicts(self) -> None:
        self._resolver = ConflictResolver(self._plan.conflicts)
        self._next_conflict()

    def _next_conflict(self) -> None:
        if not self._running or self._resolver is None:
            return
        item = self._resolver.next_conflict()
        if item is not None:
            log.info("sync: conflict %s", item.path)
            self.stage_changed.emit(_("Aguardando sua decisão…"))
            self.conflict_needed.emit(item)
            return
        self.conflicts_resolved.emit()
        self._step(self._recheck)

    def _recheck(self) -> None:
        """What the transfer would write, against the local files now: the preview and the
        conflict prompts can take minutes. In a worker, like the plan's stats."""
        approved = self._resolver.approved if self._resolver else []
        items = self._plan.new + approved
        if not items:
            self._finish(SyncStatus.DONE)
            return
        self._plan_task = run_task(
            recheck_local,
            items,
            self._local_dir,
            on_done=self._on_rechecked,
            on_error=self._on_plan_failed,
        )
        self.stage_changed.emit(self.CHECKING)  # after the task: a cancel from here stops it

    def _on_rechecked(self, result: Recheck) -> None:
        if self._running:  # cancel() dropped the check of a cancelled run
            self._changed = [item.path for item in result.changed]
            self._step(self._start_transfer, [item.path for item in result.keep])

    def _start_transfer(self, files: list[str]) -> None:
        if not files:
            self._finish(SyncStatus.DONE)
            return
        self._plan_task = run_task(
            _make_folder,
            self._local_dir,
            files,
            on_done=self._on_folder_ready,
            on_error=self._on_plan_failed,
        )

    def _on_folder_ready(self, files: list[str]) -> None:
        if self._running:  # cancel() dropped the mkdir of a cancelled run
            self._step(self._send_files, files)

    def _send_files(self, files: list[str]) -> None:
        argv = transfer_command(
            self.config, self._remote, self._local_dir, self._version, self.extra_args
        )
        self._send(files, argv)

    # -- helpers ----------------------------------------------------------------------------------
    def _discard_partial(self) -> None:
        """rsync removes its temporary when it exits; a SIGKILL leaves it. In a worker, and the
        report does not wait: one listing per folder, maybe on a network home."""
        run_task(remove_temp_files, list(self._transfer), self._local_dir, self._transfer_began)

    def _report(
        self, status: SyncStatus, error: str | None, connection_failed: bool, auth_failed: bool
    ) -> SyncReport:
        resolver = self._resolver
        local_newer = [] if self.scratch else self._plan.local_newer  # a copy transfers them
        return SyncReport(
            status,
            self._local_dir,
            self._remote,
            transferred=list(self._delivered),
            skipped=[item.path for item in resolver.skipped] if resolver else [],
            local_newer=[item.path for item in local_newer],
            local_newer_folders=[] if self.scratch else self._plan.local_newer_folders,
            changed_locally=tuple(self._changed),
            not_read=self._not_read,
            error=error,
            connection_failed=connection_failed,
            auth_failed=auth_failed,
        )


__all__ = ["Decision", "PlanItem", "SyncController", "SyncReport", "SyncStatus"]
