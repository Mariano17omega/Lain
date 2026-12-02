"""The panel's "Tipo de gráfico" (spec 121): shown while the folder selected in the tree is a
calculation with several figures (a Wannier90 run), with the figure "Gerar Plot" makes there, or all
of them, kept in ``.lain/`` (``FolderMemory.figure_choice``).

The figures and whether each can open come from the folder's sources (``figure_rows``), which read
the disk, so from a worker. It only shows and keeps the choice: ``FigureSetController`` reads it when
the figures open.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject

from ...core.calculations import module_for
from ...core.calculations.wannier90.figure_sources import figure_rows
from ...core.detection import Chosen, plot_choice
from ...core.project.folder_memory import FolderMemory
from ...core.tasks import TaskGroup
from ..files.detection_service import DetectionService
from ..widgets.plot.plot_params import ParamsPanel

if TYPE_CHECKING:
    from ..main_window import MainWindow

log = logging.getLogger(__name__)


class FigureChoiceController(QObject):
    def __init__(
        self,
        service: DetectionService,
        memory: FolderMemory,
        panel: ParamsPanel,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.service, self.memory, self.panel = service, memory, panel
        self._folder: Path | None = None
        self._tasks = TaskGroup()  # by folder: its figures and which can open
        panel.figure_chosen.connect(self._on_chosen)
        service.detected.connect(self._on_detected)

    @classmethod
    def for_window(cls, window: MainWindow) -> FigureChoiceController:
        controller = cls(window.service, window.memory, window.params, window)
        window.explorer.folder_selected.connect(controller.show_folder)
        window.plot_workflow.figure_set.sources_changed.connect(controller.refresh)
        controller.show_folder(window.current_folder())
        return controller

    def show_folder(self, folder: Path) -> None:
        """The folder selected in the tree: the section when it has several figures."""
        self._folder = Path(folder)
        self._tasks.cancel_all()
        if self.service.results(self._folder) is None:
            self.panel.hide_figure_choice()
            self.service.request(self._folder)  # ``_on_detected`` goes on
            return
        self._update()

    def refresh(self) -> None:
        """Again for the same folder (its sources changed: "Pastas do Wannier90…")."""
        if self._folder is not None:
            self.show_folder(self._folder)

    def cancel(self) -> None:
        """Window close: the answer still pending is not wanted any more."""
        self._tasks.cancel_all()

    # -- steps ------------------------------------------------------------------------------------
    def _on_detected(self, key: str) -> None:
        if self._folder is not None and key == str(self._folder):
            self._update()

    def _update(self) -> None:
        folder = self._folder
        results = self.service.results(folder) if folder is not None else None
        if folder is None or results is None:
            return
        choice = plot_choice(results)
        result = choice.result if isinstance(choice, Chosen) else None
        if result is None or not result.module.figures:
            self._tasks.cancel_all()
            self.panel.hide_figure_choice()
            return
        self._tasks.submit(
            str(folder),
            figure_rows,
            result,
            self.memory,
            on_done=self._on_rows,
            on_error=self._on_failed,
        )

    def _on_rows(self, key: str, rows: list[tuple[str, str]]) -> None:
        if self._folder is None or key != str(self._folder):
            return
        shown = [(kind, module_for(kind).display_name, reason) for kind, reason in rows]
        self.panel.show_figure_choice(shown, self.memory.figure_choice(self._folder))

    def _on_failed(self, key: str, error: Exception) -> None:
        log.warning("plot: the figures of %s: %s", key, error)
        if self._folder is not None and key == str(self._folder):
            self.panel.hide_figure_choice()

    def _on_chosen(self, kind: str) -> None:
        if self._folder is None:
            return
        self.memory.set_figure_choice(self._folder, kind or None)
        log.info("action: figure of %s for Gerar Plot: %s", self._folder, kind or "all")
