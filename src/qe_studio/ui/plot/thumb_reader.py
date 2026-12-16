"""Reads the thumbnails of the "Gráficos" tab again in a worker: of a figure whose thumbnail was just
made, of every figure when the tab is shown, and of the figures of a folder an export wrote into
(the thumbnail is the exported image, ``core/plotting/exported.py``)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, pyqtSignal

from ...core.calculations import module_for
from ...core.plotting.exported import figure_thumbnail
from ...core.plotting.gallery import FolderFigures
from ...core.plotting.names import PLOTS_DIR
from ...core.plotting.thumbs import FigureState, Thumb
from ...core.tasks import TaskGroup

if TYPE_CHECKING:
    from .plot_workflow import PlotWorkflow


class ThumbReader(QObject):
    read = pyqtSignal(Path, str, object)  # folder, kind, Thumb

    def __init__(
        self,
        workflow: PlotWorkflow,
        figures: Callable[[Path], FolderFigures | None],
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self._figures = figures
        self._tasks = TaskGroup()
        workflow.export_finished.connect(self._on_exported)

    @property
    def busy(self) -> bool:
        return bool(self._tasks.active_keys())

    def request(self, folder: Path, kind: str) -> None:
        data = self._figures(folder)  # None while the tab has not scanned the folder yet
        result = data.results.get(kind) if data else None
        files = [path for paths in result.files.values() for path in paths] if result else []
        self._tasks.submit(
            (folder, kind),
            figure_thumbnail,
            folder,
            module_for(kind),
            files,
            on_done=self._on_done,
        )

    def request_all(self, figures: Iterable[FolderFigures]) -> None:
        for data in figures:
            for entry in data.figures():
                if entry.thumb.state is not FigureState.UNAVAILABLE:
                    self.request(data.folder, entry.kind)

    def cancel(self) -> None:
        self._tasks.cancel_all()

    def _on_exported(self, paths: list[Path]) -> None:
        """A figure was exported: its folder's thumbnails come from ``plots/`` now."""
        folders = {p.parent.parent for p in paths if p.parent.name == PLOTS_DIR}
        for folder in folders:
            if data := self._figures(folder):
                self.request_all([data])

    def _on_done(self, key: tuple[Path, str], thumb: Thumb) -> None:
        self.read.emit(*key, thumb)
