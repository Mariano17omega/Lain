"""Which workspace tab shows which plot session: showing one, what an open tab holds and what closing
it ends.

Most tabs hold one session. The figures of a calculation with several share the one tab of their
folder (spec 134, ``FigureTabs``), so a view answers ``sessions`` (what it holds) and ``load_keys``
(the plots whose loads end with it).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject

from ...core.calculations import (
    CLOSE_DROP_MIN_BYTES,
    DetectionResult,
    drop_cached,
    figure_parent,
)
from ...core.plotting.session import PlotSession, tab_key, target_key
from ...i18n import _
from ..widgets.plot.plot_view import PlotView

if TYPE_CHECKING:
    from .plot_workflow import PlotWorkflow


class PlotTabs(QObject):
    def __init__(self, workflow: PlotWorkflow):
        super().__init__(workflow)
        self.workflow = workflow
        self.workspace = workflow.workspace
        self.previews: set[str] = set()  # keys of the open tabs that ``plot_file`` showed
        self._replacing: str | None = None  # key of the tab a new session is about to replace
        self.workspace.current_changed.connect(self._on_changed)
        self.workspace.tab_closing.connect(self._on_closing)

    # -- queries --------------------------------------------------------------------------------
    def current(self) -> PlotView | None:
        widget = self.workspace.current()
        return widget if isinstance(widget, PlotView) else None

    def views(self) -> Iterator[PlotView]:
        return (w for _key, w in self.workspace.items() if isinstance(w, PlotView))

    def view_of(self, plot) -> PlotView | None:
        """The tab that shows ``plot`` (a session or a load target), if open."""
        widget = self.workspace.widget_for(tab_key(plot))
        return widget if isinstance(widget, PlotView) else None

    def open_session(self, result: DetectionResult) -> PlotSession | None:
        """The session of the plot of ``result`` an open tab holds, shown or not."""
        view = self.view_of(result)
        key = target_key(result)
        sessions = view.sessions if view is not None else ()
        return next((s for s in sessions if s.key == key), None)

    def plot_of(self, folder: Path) -> PlotView | None:
        """The open plot of ``folder``: the current tab first. A figure of several folders (bands
        + DOS) is not the plot of its first one, nor is the preview of one of its outputs
        (``plot_file``: the SCF of a bands folder)."""

        def shows(view: PlotView) -> bool:
            session = view.session
            return (
                session.folder == folder
                and not session.composite
                and session.key not in self.previews
            )

        view = self.current()
        if view is not None and shows(view):
            return view
        return next((w for w in self.views() if shows(w)), None)

    # -- showing ----------------------------------------------------------------------------------
    def show(
        self, session: PlotSession, warnings: list[str] | None = None, auto_export: bool = False
    ) -> PlotSession:
        """The tab of ``session`` (a loaded plot, a grid), replacing an open one with its key. A
        figure of a calculation with several goes into its folder's tab instead, which may keep
        showing another one."""
        workflow = self.workflow
        warnings = list(warnings or []) + workflow.stores.pop_warnings()
        if figure_parent(session.kind) is not None:
            shown = workflow.figure_tabs.put(session)
        else:
            self._open(session)
            shown = True
        if shown:
            workflow.panel_requested.emit("workspace")  # the tab is current: bound
            workflow.panel_requested.emit("params")
            name = f"{session.module.display_name}: {session.plot_target.name}"
            workflow.message.emit(name, "info", 4000)
        if warnings:
            workflow.message.emit(warnings[0], "warning", 8000)
        if auto_export:
            workflow.exporter.export(session)
        workflow.plot_ready.emit(session)
        return session

    def _open(self, session: PlotSession) -> None:
        if self.workspace.widget_for(session.key) is not None:
            self._replacing = session.key  # the new tab shows this dataset: it stays cached
            try:
                self.workspace.close_key(session.key)
            finally:
                self._replacing = None
        view = PlotView(self.workflow.theme, session)
        self.connect_view(view)
        self.workspace.add(
            session.key, view, session.title, ("bubble_chart", "accent"), str(session.plot_target)
        )
        if view.drawing:  # started in the constructor, before anything was connected
            self._on_drawing(session.key, True)

    def connect_view(self, view: PlotView) -> None:
        view.rendered.connect(self._on_rendered)
        view.drawing_changed.connect(self._on_drawing)
        view.limits_changed.connect(self._on_limits_changed)
        view.export_requested.connect(self.workflow.export)

    # -- what the tabs say ------------------------------------------------------------------------
    def _on_changed(self, widget) -> None:
        if isinstance(widget, PlotView):
            self.workflow.params.bind(widget.session)
        elif widget is None:
            self.workflow.params.bind(None)
        self.workflow.update_plot_file_button()

    def _on_closing(self, widget) -> None:
        if not isinstance(widget, PlotView):
            return
        workflow = self.workflow
        widget.cancel_load()  # a figure still being drawn
        for session in widget.sessions:
            workflow.busy.end(f"draw:{session.key}")
            workflow.settings.flush(session.key)
            workflow.params.discard(session.key)
            self.previews.discard(session.key)
        if figure_parent(widget.session.kind) is not None:
            workflow.figure_set.forget(widget.session.folder)
        # Closing the tab ends the loads of it still pending (a regenerate, a figure just asked
        # for): nothing opens later.
        for key in widget.load_keys:
            workflow.drop_load(key)
        # Big datasets go with their tab (spec 27-4 R2.4), unless a new tab is about to show it.
        if widget.session.key != self._replacing:
            for path in widget.session.paths:
                drop_cached(path, min_bytes=CLOSE_DROP_MIN_BYTES)

    def _on_drawing(self, key: str, drawing: bool) -> None:
        """A worker draws (or has drawn) the figure of the plot ``key``: busy toast and tab
        spinner."""
        if drawing:
            self.workflow.busy.begin(f"draw:{key}", _("Desenhando…"))
        else:
            self.workflow.busy.end(f"draw:{key}")
        tabs = (
            tab
            for tab, view in self.workspace.items()
            if isinstance(view, PlotView) and any(s.key == key for s in view.sessions)
        )
        self.workspace.set_busy(next(tabs, key), drawing)

    def _on_rendered(self, _info) -> None:
        # Any open plot re-renders on a theme change: show what the current one says.
        view = self.current()
        params = self.workflow.params
        if view is not None and view.session is params.session and view.session.info:
            params.update_readout()
        self._drawn_by(self.sender())

    def _drawn_by(self, view: object) -> None:
        if isinstance(view, PlotView):
            self.workflow.figure_drawn.emit(view.session)

    def _on_limits_changed(self) -> None:
        # Pan/zoom or Reset in the plot toolbar (always the visible, current plot).
        self.workflow.params.refresh_values()
        view = self.current()
        if view is not None:
            self.workflow.settings.mark(view.session)
        self._drawn_by(self.sender())
