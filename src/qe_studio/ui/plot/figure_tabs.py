"""The one tab of each folder whose calculation has several figures (spec 134): the sessions
``PlotWorkflow`` loads go into it, ‹ › and the keys walk it, and "Exportar todas" saves it.

A figure not generated yet is loaded when it is asked for, without exporting, and shown when it
arrives. The figure seen is kept per folder (``FolderMemory.last_figure``). It only decides: the
order is ``core/plotting/figure_list.py``, the widgets ``ui/widgets/plot``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject
from PyQt6.QtGui import QAction

from ...core.calculations import figure_parent
from ...core.detection import FigureTarget
from ...core.plotting.session import PlotSession, plot_key, tab_key
from ...core.qe.wannier90.sources import Sources
from ..widgets.plot.figure_view import FigureSetView

if TYPE_CHECKING:
    from .plot_workflow import PlotWorkflow

log = logging.getLogger(__name__)


@dataclass
class _Setup:
    """What "Gerar gráfico" knows of a folder's figures before the first one is loaded."""

    sources: Sources
    reasons: dict[str, str]  # kind → why it cannot open
    wanted: str | None  # the figure the tab is to show


class FigureTabs(QObject):
    def __init__(self, workflow: PlotWorkflow):
        super().__init__(workflow)
        self.workflow = workflow
        self.workspace = workflow.workspace
        self._setups: dict[str, _Setup] = {}  # by tab key
        self._action: QAction | None = None  # the menu's "Exportar todas do contêiner"
        workflow.params.figure_step_requested.connect(self._step_from_panel)
        workflow.plot_dropped.connect(self._on_dropped)
        self.workspace.current_changed.connect(self._update_action)

    def bind_actions(self, actions: dict[str, QAction]) -> None:
        self._action = actions["plot.export_all"]
        self._update_action()

    # -- the tabs ---------------------------------------------------------------------------------
    def view_for(self, folder: Path, calculation_kind: str) -> FigureSetView | None:
        widget = self.workspace.widget_for(plot_key(str(folder), calculation_kind))
        return widget if isinstance(widget, FigureSetView) else None

    def expect(
        self,
        folder: Path,
        calculation_kind: str,
        sources: Sources,
        reasons: dict[str, str],
        wanted: str | None,
    ) -> None:
        """Figures of ``folder`` are about to be loaded with ``sources``; its tab, open or not yet,
        is to show ``wanted`` (None: what it shows)."""
        self._setups[plot_key(str(folder), calculation_kind)] = _Setup(sources, reasons, wanted)
        view = self.view_for(folder, calculation_kind)
        if view is not None:
            view.set_sources(sources, reasons)
            view.wanted = wanted or view.wanted

    def put(self, session: PlotSession) -> bool:
        """A figure just loaded goes into its folder's tab (made for the first one); whether the
        tab now shows it because it was asked for."""
        key = tab_key(session)
        widget = self.workspace.widget_for(key)
        if not isinstance(widget, FigureSetView):
            self._open(key, session)
            return True
        widget.put(session)
        if session.kind != widget.wanted:
            if session is widget.session:
                self._bind(widget)
            return False
        widget.show_figure(session.kind)
        self.workspace.set_current(widget)
        self._bind(widget)
        return True

    def _open(self, key: str, session: PlotSession) -> None:
        calculation = figure_parent(session.kind)
        assert calculation is not None
        view = FigureSetView(self.workflow.theme, session, calculation)
        setup = self._setups.get(key)
        if setup is not None:
            view.set_sources(setup.sources, setup.reasons)
            view.wanted = setup.wanted or session.kind
        self.workflow.tabs.connect_view(view)
        view.step_requested.connect(self._step)
        view.end_requested.connect(self._to_end)
        view.figure_requested.connect(self._pick)
        view.export_all_requested.connect(self.export_all)
        title = f"{calculation.display_name} · {session.folder.name}"
        self.workspace.add(key, view, title, ("dashboard", "accent"), str(session.folder))

    # -- walking ----------------------------------------------------------------------------------
    def go(self, view: FigureSetView, kind: str) -> None:
        """Show the figure ``kind`` in ``view``, generating it first (without exporting) when it is
        not there yet."""
        if kind in view.figures.unavailable:
            return
        view.wanted = kind
        self.workflow.memory.set_last_figure(view.folder, kind)
        log.info("action: figure of %s: %s", view.folder, kind)
        if kind in view.generated:
            view.show_figure(kind)
            self._bind(view)
            return
        sniff = self.workflow.service.sniff_cache.sniff
        target = FigureTarget(view.folder, kind, view.sources, sniff, self.workflow.memory)
        self.workflow.load(target, auto_export=False)

    def _current(self) -> FigureSetView | None:
        widget = self.workspace.current()
        return widget if isinstance(widget, FigureSetView) else None

    def _step(self, delta: int) -> None:
        view = self._current()  # the keys and the bar are the visible tab's
        if view is not None:
            self.go(view, view.figures.step(view.wanted, delta))

    def _to_end(self, which: int) -> None:
        view = self._current()
        if view is None:
            return
        kind = view.figures.first() if which < 0 else view.figures.last()
        if kind is not None:
            self.go(view, kind)

    def _pick(self, kind: str) -> None:
        view = self._current()
        if view is not None:
            self.go(view, kind)

    def _step_from_panel(self, delta: int) -> None:
        """The panel's ‹ ›: of the plot it shows, whose tab may be behind a text one."""
        session = self.workflow.params.session
        if session is None:
            return
        view = self.workflow.tabs.view_of(session)
        if isinstance(view, FigureSetView):
            self.workspace.set_current(view)
            self.go(view, view.figures.step(view.wanted, delta))

    def _bind(self, view: FigureSetView) -> None:
        """The panel follows the figure on show, if it is this tab's it shows."""
        params = self.workflow.params
        shown = params.session
        if view is self._current() or (
            shown is not None and tab_key(shown) == tab_key(view.session)
        ):
            params.bind(view.session)

    def _on_dropped(self, key: str) -> None:
        """A figure asked for will not come: the tab stays on the one it shows."""
        for view in self.workflow.tabs.views():
            if not isinstance(view, FigureSetView) or view.wanted in view.generated:
                continue
            if key == plot_key(str(view.folder), view.wanted):
                view.wanted = view.session.kind

    # -- exporting ----------------------------------------------------------------------------------
    def export_all(self) -> None:
        """Every figure generated in the current tab, to its folder's plots/ (spec 134 R5)."""
        view = self._current()
        if view is None:
            return
        left = [k for k in view.figures.available() if k not in view.generated]
        log.info("action: export all figures of %s: %d", view.folder, len(view.sessions))
        self.workflow.exporter.export_many(view.sessions, missing=len(left))

    def _update_action(self, _widget: object = None) -> None:
        if self._action is not None:
            self._action.setEnabled(self._current() is not None)
