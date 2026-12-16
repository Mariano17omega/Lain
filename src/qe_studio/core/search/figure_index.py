"""The figures the command palette can open (spec 140): those of the "Gráficos" tab (spec 135) that
can open, one hit each. No Qt, no disk.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from ..plotting.gallery import FolderFigures
from ..plotting.thumbs import FigureState, Thumb


@dataclass(frozen=True)
class FigureHit:
    folder: Path
    kind: str
    name: str  # whole name of the figure
    thumb: Thumb

    @property
    def folder_name(self) -> str:
        return self.folder.name or str(self.folder)

    @property
    def text(self) -> str:
        """What the query is matched against: the figure's name, then its folder's."""
        return f"{self.name} {self.folder_name}"


def figure_hits(folders: Iterable[FolderFigures]) -> list[FigureHit]:
    """Every figure that can open, folder by folder in the order given (unavailable ones left out)."""
    return [
        FigureHit(data.folder, entry.kind, entry.name, entry.thumb)
        for data in folders
        for entry in data.figures()
        if entry.thumb.state is not FigureState.UNAVAILABLE
    ]
