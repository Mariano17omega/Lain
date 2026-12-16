"""The figures selected in the "Gráficos" tab (spec 135 R4): which ones, their order for "Montar
grade" (spec 136) and their export. The tab drops what leaves its view (spec 143 R3)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from ...core.plotting.gallery import FolderFigures, container_order
from ...core.plotting.grid import PlotRef
from .selection_export import SelectionExport


class GallerySelection:
    def __init__(
        self,
        folders: Callable[[], dict[Path, FolderFigures]],
        root: Callable[[], Path],
        exports: SelectionExport,
        marked: Callable[[], None],
        composed: Callable[[list[PlotRef]], None],
    ):
        self._folders, self._root, self._exports = folders, root, exports
        self._marked, self._composed = marked, composed
        self.picked: set[tuple[Path, str]] = set()

    def toggle(self, folder: Path, kind: str) -> None:
        self.picked ^= {(folder, kind)}
        self._marked()

    def clear(self) -> None:
        self.picked.clear()
        self._marked()

    def keep_in(self, visible: set[tuple[Path, str]]) -> None:
        """Only the figures in view stay selected, so an export never takes one that is hidden."""
        self.picked &= visible

    def compose(self) -> None:
        """The selected figures, in the order the tab shows them."""
        folders, root = self._folders(), self._root()
        self._composed(
            [
                PlotRef(folder, entry.kind)
                for folder in sorted(folders, key=lambda f: container_order(f, root))
                for entry in folders[folder].figures()
                if (folder, entry.kind) in self.picked
            ]
        )

    def export(self) -> None:
        folders = self._folders()
        self._exports.start(
            [
                (data, entry.kind)
                for folder, data in sorted(folders.items())
                for entry in data.figures()
                if (folder, entry.kind) in self.picked
            ]
        )
