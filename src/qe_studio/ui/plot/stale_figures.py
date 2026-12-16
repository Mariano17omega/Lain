"""The warning on an open figure whose files changed after it was read, and its "Regenerar" (spec
135 R2): checked in a worker when the figure is shown and on a refresh. "Regenerar" loads it again
from the disk, without exporting; the edits are kept as in any regenerate.
"""

from __future__ import annotations

import logging
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject

from ...core.calculations import drop_cached, figure_parent
from ...core.calculations.stamps import changed
from ...core.detection import FigureTarget
from ...core.plotting.session import PlotSession
from ...core.remote.scratch import is_scratch
from ...core.tasks import TaskGroup
from ..widgets.plot.plot_view import PlotView
from ..widgets.plot.stale_notice import StaleNotice

if TYPE_CHECKING:
    from .plot_workflow import PlotWorkflow

log = logging.getLogger(__name__)
NOTICE = "staleNotice"


class StaleFigures(QObject):
    def __init__(self, workflow: PlotWorkflow, parent: QObject | None = None):
        super().__init__(parent)
        self.workflow = workflow
        self._tasks = TaskGroup()  # by plot key
        self._asked: dict[str, PlotSession] = {}
        workflow.workspace.current_changed.connect(self._on_current)
        workflow.plot_ready.connect(self.check)
        workflow.figure_drawn.connect(self.check)

    def check_all(self) -> None:
        """After a refresh: every open figure on view."""
        for view in self.workflow.tabs.views():
            self.check(view.session)

    def check(self, session: PlotSession) -> None:
        view = self._view_showing(session)
        if view is None:
            return
        if session.composite or is_scratch(session.folder) or not session.result.stamps:
            self._set(view, False)
            return
        self._asked[session.key] = session
        self._tasks.submit(session.key, changed, dict(session.result.stamps), on_done=self._on_done)

    def cancel(self) -> None:
        self._tasks.cancel_all()

    def notice_of(self, view: PlotView) -> StaleNotice | None:
        return view.box.findChild(StaleNotice, NOTICE)

    def regenerate(self, key: str) -> None:
        view = next((v for v in self.workflow.tabs.views() if v.session.key == key), None)
        if view is None:
            return
        session = view.session
        log.info("action: regenerate %s %s", session.kind, session.folder)
        # The cache of a run with other folders is not keyed on their files: forget it.
        for path in (session.folder, *(session.result.sources or {}).values()):
            drop_cached(Path(path))
        workflow = self.workflow
        if figure_parent(session.kind) is None:
            workflow.load(session.result, auto_export=False)  # a manual mapping stays
            return
        sources = getattr(view, "sources", None)
        sniff = workflow.service.sniff_cache.sniff
        target = FigureTarget(session.folder, session.kind, sources, sniff, workflow.memory)
        workflow.load(target, auto_export=False)

    def _view_showing(self, session: PlotSession) -> PlotView | None:
        return next((v for v in self.workflow.tabs.views() if v.session is session), None)

    def _on_current(self, widget: object) -> None:
        if isinstance(widget, PlotView):
            self.check(widget.session)

    def _on_done(self, key: str, stale: bool) -> None:
        session = self._asked.pop(key, None)
        view = self._view_showing(session) if session is not None else None
        if view is not None:
            self._set(view, stale)

    def _set(self, view: PlotView, stale: bool) -> None:
        notice = self.notice_of(view)
        if not stale:
            if notice is not None:
                notice.hide()
            return
        if notice is None:
            notice = StaleNotice(self.workflow.theme, view.box)
        if notice.property("plot") != view.session.key:
            if notice.property("plot") is not None:
                notice.action.disconnect()
            notice.setProperty("plot", view.session.key)
            notice.action.connect(partial(self.regenerate, view.session.key))
        notice.show_over()
