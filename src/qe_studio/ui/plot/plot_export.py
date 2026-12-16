"""Saving a plot into ``<simulation>/plots/`` (PRD §4.4) without blocking the window (spec 15 R3).

``core`` plans (``plan_export``) and writes (``export_files``: the figures and the CSV of the data, in a
worker with its own figure, serialized with the screen by ``MPL_LOCK``); this asks before overwriting, on
the GUI thread, and reports. Several plots at once (``export_many``, the figures of one tab) are one
question and one message.
"""

from __future__ import annotations

import copy
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QMessageBox, QWidget

from ...core.plotting.export import ExportPlan, export_files, plan_export
from ...core.plotting.names import plots_folder
from ...core.plotting.session import PlotSession
from ...core.tasks import TaskGroup
from ...i18n import _, ngettext
from ..dialogs.overwrite import OverwriteChoice, ask_overwrite
from ..shell.busy import BusyTracker

log = logging.getLogger(__name__)
EXPORT_WAIT_MS = 10_000  # window close waits this long for exports (no half-written files)


@dataclass
class _Batch:
    """The exports of one ``export_many``, still being written."""

    where: str  # "<folder>/plots", for the message at the end
    missing: int  # figures of the tab never generated, so not exported
    note: str  # a warning to say after that message
    folders: int = 1  # more than one: a selection of the "Gráficos" tab (spec 135 R4)
    keys: set[str] = field(default_factory=set)
    written: int = 0
    errors: list[str] = field(default_factory=list)


class PlotExporter(QObject):
    finished = pyqtSignal(object)  # list[Path] written into plots/
    message = pyqtSignal(str, str, int)  # text, level, timeout (ms)

    def __init__(
        self,
        busy: BusyTracker,
        dialog_parent: QWidget,
        parent: QObject | None = None,
        *,
        root: Callable[[], Path | None] | None = None,
    ):
        """``root``: the project root now (read at each export, so a reloaded config or a session
        root counts); the names of the files start from it (spec 32 R3)."""
        super().__init__(parent)
        self.busy = busy
        self._dialog_parent = dialog_parent
        self._root = root or (lambda: None)
        self._tasks = TaskGroup()  # by plot key, in the global pool
        self._overwrite_always = False  # "Sempre" in the overwrite dialog, for this run
        self._batches: dict[str, _Batch] = {}  # by plot key

    def export(self, session: PlotSession) -> bool:
        """Save ``session`` in the configured formats; returns whether an export started.

        Existing files are never overwritten without asking (PRD §7 data integrity): the question
        comes first, then the worker writes.
        """
        plan = self._plan(session)
        if plan is None:
            return False
        stem = plan.stem
        if plan.existing:
            choice = self._ask(plan.existing, plan.new_stem)
            if choice is OverwriteChoice.CANCEL:
                return False
            if choice is OverwriteChoice.NEW_VERSION:
                assert plan.new_stem is not None
                stem = plan.new_stem
        self._write(session, plan, stem)
        return True

    def export_many(
        self, sessions: Sequence[PlotSession], *, missing: int = 0, note: str = ""
    ) -> bool:
        """``export`` each of ``sessions``, with one overwrite question for all of them and one
        message when the last is written (spec 134 R5). ``missing``: how many figures were not
        there to export, said in that message; ``note``: a warning said after it. One session with
        nothing to add is a plain ``export``."""
        if len(sessions) == 1 and not missing:
            started = self.export(sessions[0])
            if note:
                self.message.emit(note, "warning", 8000)
            return started
        found = [(session, self._plan(session)) for session in sessions]
        plans = [(session, plan) for session, plan in found if plan is not None]
        if not plans:
            return False
        existing = [path for _session, plan in plans for path in plan.existing]
        choice = self._ask(existing, None) if existing else OverwriteChoice.OVERWRITE
        if choice is OverwriteChoice.CANCEL:
            return False
        folder = plots_folder(plans[0][1].folder)
        folders = len({plan.folder for _session, plan in plans})
        batch = _Batch(f"{folder.parent.name}/{folder.name}", missing, note, folders)
        for session, plan in plans:
            stem = plan.stem
            if choice is OverwriteChoice.NEW_VERSION and plan.new_stem is not None:
                stem = plan.new_stem
            batch.keys.add(session.key)
            self._batches[session.key] = batch
            self._write(session, plan, stem)
        return True

    def _plan(self, session: PlotSession) -> ExportPlan | None:
        """What to write, or None (and the reason said) when it cannot be exported now."""
        if self._tasks.active(session.key) is not None:
            # Superseding it would leave its worker writing, uncounted by running/wait/shutdown, and
            # this plan was made before its files exist: no overwrite question could be right.
            self.message.emit(
                _("Já há uma exportação deste gráfico em andamento."), "warning", 4000
            )
            return None
        plan = plan_export(
            session, self._root()
        )  # stats the targets on this thread: see its docstring
        if plan.error is not None:
            self.message.emit(plan.error, "warning", 4000)
            return None
        return plan

    def _ask(self, existing: list[Path], new_stem: str | None) -> OverwriteChoice:
        if self._overwrite_always:
            return OverwriteChoice.OVERWRITE
        choice, remember = ask_overwrite(self._dialog_parent, existing, new_stem)
        if choice is OverwriteChoice.CANCEL:
            self.message.emit(_("Exportação cancelada."), "info", 3000)
        self._overwrite_always = remember
        return choice

    def _write(self, session: PlotSession, plan: ExportPlan, stem: str) -> None:
        params = copy.deepcopy(session.params)  # edits made meanwhile are not this export's
        self.busy.begin(f"export:{session.key}", _("Exportando…"))
        self._tasks.submit(
            session.key,
            export_files,
            session.module,
            session.dataset,
            params,
            session.style,
            session.folder,
            stem,
            plan.formats,
            on_done=self._on_done,
            on_error=self._on_failed,
        )

    @property
    def running(self) -> bool:
        """Is a figure being written? (A rename waits for none: it is refused meanwhile.)"""
        return len(self._tasks) > 0

    def wait(self) -> bool:
        """Block until the running exports are written (before a rename moves their folder)."""
        return self._tasks.wait(EXPORT_WAIT_MS)

    def shutdown(self, timeout_ms: int = EXPORT_WAIT_MS) -> bool:
        """Window close: every export asked for is written first (up to ``timeout_ms``), so
        no file is left half written; whatever is left after that is dropped."""
        written = self._tasks.wait(timeout_ms)
        self._tasks.shutdown(0)
        return written

    def _on_done(self, key: str, written: list[Path]) -> None:
        self.busy.end(f"export:{key}")
        log.info("export: %s", ", ".join(str(p) for p in written))
        batch = self._batches.pop(key, None)
        if batch is None:
            names = ", ".join(p.name for p in written)
            self.message.emit(_("Salvo em plots/: {names}").format(names=names), "info", 8000)
        self.finished.emit(written)
        if batch is not None:
            batch.written += 1
            self._end_of(batch, key)

    def _on_failed(self, key: str, error: Exception) -> None:
        self.busy.end(f"export:{key}")
        if not isinstance(error, OSError | ValueError):
            log.error("export: failed", exc_info=error)
        batch = self._batches.pop(key, None)
        if batch is None:
            QMessageBox.warning(self._dialog_parent, _("Falha ao exportar"), str(error))
            return
        log.warning("export: %s: %s", key, error)
        batch.errors.append(str(error))
        self._end_of(batch, key)

    def _end_of(self, batch: _Batch, key: str) -> None:
        batch.keys.discard(key)
        if batch.keys:
            return
        if batch.written or not batch.errors:  # all failed: the box below says it, no "0 figuras"
            self._say_written(batch)
        if batch.note:
            self.message.emit(batch.note, "warning", 8000)
        if batch.errors:  # one box for all of them, the same reason said once
            reasons = "\n".join(dict.fromkeys(batch.errors))
            QMessageBox.warning(self._dialog_parent, _("Falha ao exportar"), reasons)

    def _say_written(self, batch: _Batch) -> None:
        count = batch.written
        if batch.folders > 1:
            text = ngettext(
                "Exportada {n} figura, em plots/ da sua pasta.",
                "Exportadas {n} figuras, cada uma em plots/ da sua pasta.",
                count,
            ).format(n=count)
        else:
            text = ngettext(
                "Exportada {n} figura em {where}/.", "Exportadas {n} figuras em {where}/.", count
            ).format(n=count, where=batch.where)
        if batch.missing:
            left = ngettext("{m} ainda não gerada.", "{m} ainda não geradas.", batch.missing)
            text = f"{text} {left.format(m=batch.missing)}"
        self.message.emit(text, "info", 8000)
