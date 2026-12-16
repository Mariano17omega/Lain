"""What a click in the "Gráficos" tab opens (spec 135 R4): the folder's tab on that figure, loading
it (without exporting) when it is not there.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from ...core.calculations import figure_parent
from ...core.plotting.gallery import FolderFigures
from ...core.plotting.session import tab_key
from ...core.plotting.thumbs import FigureState

if TYPE_CHECKING:
    from .plot_workflow import PlotWorkflow

log = logging.getLogger(__name__)


def open_figure(workflow: PlotWorkflow, data: FolderFigures, kind: str) -> None:
    result = data.results.get(kind)
    if result is None:
        return
    log.info("action: open figure %s of %s", kind, data.folder)
    workflow.panel_requested.emit("workspace")
    workspace = workflow.workspace
    if figure_parent(kind) is not None:
        view = workflow.figure_tabs.view_for(data.folder, result.kind)
        if view is None:
            workflow.figure_set.open_figure(result, kind)
            return
        workspace.set_current(view)
        workflow.figure_tabs.go(view, kind)
        return
    widget = workspace.widget_for(tab_key(result))
    if widget is not None:
        workspace.set_current(widget)
        return
    workflow.load(result, auto_export=False)


def open_folder(workflow: PlotWorkflow, data: FolderFigures) -> None:
    """ "Abrir no workspace": the figure last seen in the folder, else its first that can open."""
    available = [e.kind for e in data.figures() if e.thumb.state is not FigureState.UNAVAILABLE]
    if not available:
        return
    last = workflow.memory.last_figure(data.folder)
    open_figure(workflow, data, last if last in available else available[0])
