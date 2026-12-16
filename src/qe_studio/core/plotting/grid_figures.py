"""What the "Grids" window reads from disk (spec 136 R5): the generated figures of the project, and the
picture of each cell. No Qt; for workers.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from .. import cancel
from ..calculations.base import SniffFn
from ..project.folder_memory import FolderMemory
from .gallery import FolderFigures, container_order, project_folders, scan_folders
from .grid import PlotRef
from .thumbs import FigureState, read_thumbnail

WITH_PICTURE = (FigureState.GENERATED, FigureState.STALE)


@dataclass(frozen=True)
class CellInfo:
    png: bytes | None = None  # None: no thumbnail, the cell shows the figure's name
    missing: bool = False  # its folder (or file) is not there: drawn as "Plot indisponível"


def project_figures(
    root: Path, hidden_dirs: list[str], sniff: SniffFn, memory: FolderMemory | None
) -> list[FolderFigures]:
    """The folders of the project that have a generated figure, with those figures only, in the
    order of the "Gráficos" tab."""
    found = scan_folders(project_folders(root, hidden_dirs, cancel.is_cancelled), sniff, memory)
    kept = [data for data in map(_generated, found.values()) if data.groups]
    return sorted(kept, key=lambda data: container_order(data.folder, Path(root)))


def _generated(data: FolderFigures) -> FolderFigures:
    groups = (
        replace(group, figures=tuple(e for e in group.figures if e.thumb.state in WITH_PICTURE))
        for group in data.groups
    )
    return replace(data, groups=tuple(group for group in groups if group.figures))


def cell_info(ref: PlotRef) -> CellInfo:
    if not all(path.exists() for path in ref.paths):
        return CellInfo(missing=True)
    if ref.partner is not None:  # a figure of two folders has no thumbnail
        return CellInfo()
    folder = ref.path if ref.path.is_dir() else ref.path.parent  # SCF and relax: the output file
    return CellInfo(read_thumbnail(folder, ref.kind).png)


def cell_infos(refs: Sequence[PlotRef]) -> dict[PlotRef, CellInfo]:
    found: dict[PlotRef, CellInfo] = {}
    for ref in refs:
        cancel.check()
        found[ref] = cell_info(ref)
    return found
