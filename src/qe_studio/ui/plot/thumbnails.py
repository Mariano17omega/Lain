"""The thumbnail of every figure drawn (spec 135 R1): of each plot that reaches a tab (a figure of a
folder with several is loaded without being drawn) and of each drawn again by tuning or pan.

One at a time in a private pool, after the tuning rests, with a pause between them so that the screen
gets ``MPL_LOCK`` too. A figure of several folders, one of a scratch copy (``tmp_remote/``) and the
preview of one output file have none.
"""

from __future__ import annotations

import copy
import logging
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QThreadPool, QTimer, pyqtSignal

from ...core.plotting import thumbs
from ...core.plotting.session import PlotSession
from ...core.remote.scratch import is_scratch
from ...core.tasks import TaskGroup

if TYPE_CHECKING:
    from .plot_workflow import PlotWorkflow

log = logging.getLogger(__name__)
DEBOUNCE_MS = 500
GAP_MS = 60  # longer than the screen's retry for ``MPL_LOCK`` (``plot_view.RETRY_MS``)


class ThumbnailMaker(QObject):
    made = pyqtSignal(Path, str)  # folder, kind: its thumbnail is new

    def __init__(self, workflow: PlotWorkflow, parent: QObject | None = None):
        super().__init__(parent)
        self.workflow = workflow
        self._pool = QThreadPool()  # no Qt parent: see core/tasks.py, "private pools"
        self._pool.setMaxThreadCount(1)
        self._tasks = TaskGroup(self._pool)
        self._pending: dict[str, PlotSession] = {}  # waiting for the tuning to rest
        self._queue: dict[str, PlotSession] = {}  # to be drawn, by plot key
        self._running: PlotSession | None = None
        self._wrote = False
        self._debounce = self._timer(DEBOUNCE_MS, self._enqueue)
        self._gap = self._timer(GAP_MS, self._next)
        workflow.plot_ready.connect(self.request)
        workflow.figure_drawn.connect(self.request)

    def _timer(self, ms: int, slot) -> QTimer:
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(ms)
        timer.timeout.connect(slot)
        return timer

    @property
    def busy(self) -> bool:
        return bool(self._pending or self._queue or self._running)

    def request(self, session: PlotSession) -> None:
        if session.composite or is_scratch(session.folder):
            return
        self._pending[session.key] = session
        self._debounce.start()

    def flush_now(self) -> None:
        """Do not wait for the tuning to rest (tests, screenshots)."""
        self._debounce.stop()
        self._enqueue()

    def cancel(self) -> None:
        """Window close: the ones not drawn yet are left out."""
        self._debounce.stop()
        self._gap.stop()
        self._pending.clear()
        self._queue.clear()

    def shutdown(self, msecs: int) -> bool:
        self.cancel()
        return self._tasks.shutdown(msecs)

    def _enqueue(self) -> None:
        # Only now is it known whether a loaded plot was a preview of one output.
        previews = self.workflow.tabs.previews
        self._queue.update({k: s for k, s in self._pending.items() if k not in previews})
        self._pending.clear()
        self._next()

    def _next(self) -> None:
        if self._running is not None or self._gap.isActive():
            return
        if not self._queue:
            if self._wrote:
                self._wrote = False
                self._tasks.submit("trim", thumbs.trim)
            return
        key = next(iter(self._queue))
        session = self._running = self._queue.pop(key)
        self._tasks.submit(
            "thumb",
            thumbs.write_thumbnail,
            session.module,
            session.dataset,
            copy.deepcopy(session.params),  # edits made meanwhile are the next one's
            session.folder,
            session.kind,
            dict(session.result.stamps),
            on_done=self._on_done,
            on_error=self._on_failed,
        )

    def _on_done(self, _key: str, written: bool) -> None:
        session, self._running = self._running, None
        if written and session is not None:
            self._wrote = True
            self.made.emit(session.folder, session.kind)
        self._gap.start()

    def _on_failed(self, _key: str, error: Exception) -> None:
        session, self._running = self._running, None
        if session is not None:
            log.warning("plot: no thumbnail of %s %s: %s", session.kind, session.folder, error)
        self._gap.start()
