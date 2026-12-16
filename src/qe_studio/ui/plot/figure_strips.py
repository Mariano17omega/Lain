"""Fills the strip of each open tab of a folder with several figures (spec 135 R5): the folder is
scanned in a worker when its tab is shown, after a refresh and when its other folders change; a new
thumbnail replaces just its own. Open or collapsed is one choice for every tab, remembered.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QSettings

from ...core.plotting.gallery import FolderFigures, scan_folder
from ...core.plotting.session import PlotSession
from ...core.plotting.thumbs import Thumb
from ...core.tasks import TaskGroup
from ..widgets.plot.figure_view import FigureSetView

if TYPE_CHECKING:
    from .plot_workflow import PlotWorkflow

OPEN_KEY = "gallery/strip_open"


class FigureStrips(QObject):
    def __init__(self, workflow: PlotWorkflow, settings: QSettings, parent: QObject | None = None):
        super().__init__(parent)
        self.workflow, self.settings = workflow, settings
        self.is_open = settings.value(OPEN_KEY, True, type=bool)
        self._tasks = TaskGroup()  # by folder
        workflow.workspace.current_changed.connect(self._on_current)
        workflow.plot_ready.connect(self._on_plot)
        workflow.figure_drawn.connect(self._on_drawn)
        workflow.figure_set.sources_changed.connect(self.rescan)

    def _views(self, folder: Path | None = None) -> list[FigureSetView]:
        return [
            view
            for view in self.workflow.tabs.views()
            if isinstance(view, FigureSetView) and folder in (None, view.folder)
        ]

    def rescan(self, folder: Path | None = None) -> None:
        for view in self._views(folder):
            self._scan(view.folder)

    def set_thumb(self, folder: Path, kind: str, thumb: Thumb) -> None:
        for view in self._views(folder):
            view.strip.set_thumb(kind, thumb)

    def cancel(self) -> None:
        self._tasks.cancel_all()

    def _wire(self, view: FigureSetView) -> None:
        if not view.property("stripWired"):
            view.setProperty("stripWired", True)
            view.strip.set_open(self.is_open)
            view.strip.open_toggled.connect(self._remember)

    def _remember(self, open_: bool) -> None:
        self.is_open = open_
        self.settings.setValue(OPEN_KEY, open_)
        for view in self._views():
            view.strip.set_open(open_)

    def _scan(self, folder: Path) -> None:
        sniff = self.workflow.service.sniff_cache.sniff
        self._tasks.submit(
            str(folder), scan_folder, folder, sniff, self.workflow.memory, on_done=self._on_scanned
        )

    def _on_scanned(self, key: str, data: FolderFigures | None) -> None:
        for view in self._views(Path(key)):
            if data is not None:
                view.strip.set_data(data)
                view.strip.set_current(view.session.kind)

    def _on_current(self, widget: object) -> None:
        if isinstance(widget, FigureSetView):
            self._wire(widget)
            self._scan(widget.folder)

    def _on_plot(self, session: PlotSession) -> None:
        view = self.workflow.tabs.view_of(session)
        if isinstance(view, FigureSetView):
            self._wire(view)
            if view.strip.data is None:
                self._scan(view.folder)

    def _on_drawn(self, session: PlotSession) -> None:
        view = self.workflow.tabs.view_of(session)
        if isinstance(view, FigureSetView):
            view.strip.set_current(view.session.kind)
