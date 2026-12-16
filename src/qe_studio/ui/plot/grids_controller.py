"""The "Grids" button and window (spec 23 R3, spec 136): the figures it offers, the pictures of its
cells, "Montar grade" and the grid's tab.

The grid's tab is an ordinary plot tab (``PlotWorkflow.show_session``); its cells are gathered by
``GridLoader``. The saved grids (``GridStore``) are the workflow's ``Stores.grids``: the grid module
saves the grid's settings there too. What the window shows from disk is read here, in workers.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject

from ...core.calculations import REGISTRY
from ...core.plotting.gallery import FolderFigures
from ...core.plotting.grid import GridSpec, PlotRef
from ...core.plotting.grid_draft import GridDraft, default_name
from ...core.plotting.grid_figures import CellInfo, cell_infos, project_figures
from ...core.plotting.session import PlotSession
from ...core.project.grid_store import GridStore
from ...core.remote.scratch import is_scratch
from ...core.tasks import TaskGroup
from ..dialogs.grid_dialog import GridDialog
from ..widgets.plot.plot_view import PlotView
from ..widgets.shell.workspace import Workspace
from .grid_loader import GridLoader

if TYPE_CHECKING:
    from ..main_window import MainWindow

log = logging.getLogger(__name__)


class GridsController(QObject):
    def __init__(self, window: MainWindow, store: GridStore, loader: GridLoader):
        super().__init__(window)
        self.window, self.store, self.loader = window, store, loader
        self.dialog: GridDialog | None = None
        self._tasks = TaskGroup()  # "figures" and "cells", in the global pool

    @classmethod
    def for_window(cls, window: MainWindow) -> GridsController:
        """The controller of a ``MainWindow``: its workspace tabs, plot workflow and top bar."""
        workflow = window.plot_workflow
        store = workflow.stores.grids
        assert store is not None
        loader = GridLoader(
            sniff=lambda: window.service.sniff_cache.sniff,
            settings=window.plot_settings,
            open_sessions=lambda: open_sessions(window.workspace),
            previews=lambda: workflow.tabs.previews,
            config=lambda: window.config,
            root=lambda: window.root,  # the project can change: read it every time
            memory=window.memory,
            stores=workflow.stores,
            busy=workflow.busy,
            parent=window,
        )
        controller = cls(window, store, loader)
        loader.ready.connect(workflow.show_session)
        window.activity.grids_requested.connect(controller.open)
        return controller

    # -- the window ----------------------------------------------------------------------------
    def open(self) -> None:
        """One non-modal window: asking again brings the open one to the front."""
        self.store.set_root(self.window.root)
        if self.dialog is not None:
            self.dialog.raise_()
            self.dialog.activateWindow()
            return
        dialog = GridDialog(self.window.theme, self.store, self.label_of, self.window)
        dialog.generate_requested.connect(self.generate)
        dialog.cells_needed.connect(self._read_cells)
        dialog.activated.connect(self.refresh)
        dialog.finished.connect(self._on_dialog_closed)  # closed: a new click opens a new one
        dialog.destroyed.connect(self._on_dialog_closed)
        self.dialog = dialog
        self.refresh()
        dialog.show()

    def compose(self, refs: Sequence[PlotRef]) -> None:
        """ "Montar grade" (spec 136 R5): the window with a new grid holding ``refs``."""
        if not refs:
            return
        self.open()
        dialog = self.dialog
        if dialog is None or not dialog.may_discard():
            return
        draft, left_out = GridDraft.composed(default_name(self.store.names()), refs)
        dialog.show_draft(draft, left_out)

    def refresh(self) -> None:
        """Read again what the window offers and shows."""
        dialog = self.dialog
        if dialog is None:
            return
        dialog.set_open_plots(self.unpictured())
        self._tasks.submit(
            "figures",
            project_figures,
            self.window.project.view_root,
            list(self.window.config.ui.hidden_dirs),
            self.window.service.sniff_cache.sniff,
            self.window.memory,
            on_done=self._on_figures,
            on_error=self._on_read_failed,
        )
        if refs := dialog.refs():
            self._read_cells(refs)

    def _read_cells(self, refs: list[PlotRef]) -> None:
        self._tasks.submit(
            "cells", cell_infos, refs, on_done=self._on_cells, on_error=self._on_read_failed
        )

    def _on_figures(self, _key: str, folders: list[FolderFigures]) -> None:
        if self.dialog is not None:
            self.dialog.set_figures(folders, self.window.project.view_root)

    def _on_cells(self, _key: str, infos: dict[PlotRef, CellInfo]) -> None:
        if self.dialog is not None:
            self.dialog.set_cell_infos(infos)

    def _on_read_failed(self, key: str, error: Exception) -> None:
        log.warning("folder: cannot read the grid's %s: %s", key, error)

    def _on_dialog_closed(self, *_args) -> None:
        self.dialog = None
        self._tasks.cancel_all()

    def close_dialog(self) -> bool:
        """The main window is closing. Nothing to protect here ("Gerar" saves, "Fechar" drops
        the draft by design), so it always closes (spec 27-5 R2.3)."""
        dialog = self.dialog
        return dialog is None or dialog.close()

    def cancel(self) -> None:
        """Window close: nothing goes on loading."""
        self._tasks.cancel_all()
        self.loader.cancel_all()

    # -- what a cell shows ---------------------------------------------------------------------
    def unpictured(self) -> list[tuple[str, PlotRef]]:
        """The open plots a grid can show that the thumbnails do not offer: figures of two folders,
        copies of the cluster, previews of one output and folders outside the project."""
        project = self.window.project.view_root
        previews = self.window.plot_workflow.tabs.previews
        return [
            (s.title + self._where(s.paths[0]), s.ref)
            for s in open_sessions(self.window.workspace)
            if s.module.grid_cell
            and (
                s.composite
                or s.key in previews
                or is_scratch(s.folder)
                or not s.folder.is_relative_to(project)
            )
        ]

    def label_of(self, ref: PlotRef) -> str:
        """A cell's plot in words: its kind and where it is."""
        module = next((m for m in REGISTRY if m.kind == ref.kind), None)
        name = module.display_name if module is not None else ref.kind
        return f"{name} · {ref.path.name}{self._where(ref.path)}"

    def _where(self, path: Path) -> str:
        """`` — <folder>``: where ``path`` is, relative to the project (nothing at its top)."""
        root, parent = self.window.root, path.parent
        if parent == root:
            return ""
        try:
            where = os.path.relpath(parent, root) if parent.is_relative_to(root) else str(parent)
        except ValueError:
            where = str(parent)
        return f" — {where}"

    # -- grids ---------------------------------------------------------------------------------
    def generate(self, spec: GridSpec) -> None:
        """The grid's tab, once its cells are loaded (the window saved it already)."""
        self.loader.load(spec)

    def rename(self, old: Path, new: Path) -> None:
        """A folder or file was renamed: the saved grids follow it."""
        self.store.set_root(self.window.root)
        self.store.rename(old, new)


def open_sessions(workspace: Workspace) -> list[PlotSession]:
    """Every plot the tabs hold, the figures not on show included."""
    views = (w for _key, w in workspace.items() if isinstance(w, PlotView))
    return [session for view in views for session in view.sessions]
