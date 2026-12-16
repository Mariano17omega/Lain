"""What the "Gráficos" tab and the thumbnail strip list (spec 135 R3, R5): the folders of a project
and, for each, the figures it gives, by group, each with its state and thumbnail. No Qt; for workers.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .. import cancel
from ..calculations import DetectionResult, module_for
from ..calculations.base import CalculationModule, LoadError, SniffFn
from ..calculations.listing import IGNORED_SUBDIRS
from ..detection import detect_folder
from ..project.folder_memory import FolderMemory
from ..search.folder_index import list_folders
from .exported import figure_thumbnail
from .figure_list import FigureList
from .saved import has_export
from .thumbs import FigureState, Thumb

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class FigureEntry:
    kind: str
    label: str  # short, under the thumbnail
    name: str  # whole, the tooltip and the list
    thumb: Thumb
    reason: str = ""  # why it cannot open (``UNAVAILABLE``)
    exported: bool = False  # has a figure in ``plots/``


@dataclass(frozen=True)
class FigureGroup:
    name: str  # "" for the figures of a folder without groups
    figures: tuple[FigureEntry, ...]
    reason: str = ""  # why none of them can open


@dataclass(frozen=True)
class Badge:
    text: str
    token: str | None
    tooltip: str


@dataclass(frozen=True)
class FolderFigures:
    folder: Path
    groups: tuple[FigureGroup, ...]
    results: dict[str, DetectionResult]  # figure kind → the detected result it opens from
    badges: tuple[Badge, ...]
    files: frozenset[Path]

    def figures(self) -> tuple[FigureEntry, ...]:
        return tuple(entry for group in self.groups for entry in group.figures)

    @property
    def stale(self) -> bool:
        return any(entry.thumb.state is FigureState.STALE for entry in self.figures())

    def with_thumb(self, kind: str, thumb: Thumb) -> FolderFigures:
        """The same folder with the thumbnail of ``kind`` replaced (one that can open)."""
        groups = tuple(
            replace(
                group,
                figures=tuple(
                    replace(e, thumb=thumb)
                    if e.kind == kind and e.thumb.state is not FigureState.UNAVAILABLE
                    else e
                    for e in group.figures
                ),
            )
            for group in self.groups
        )
        return replace(self, groups=groups)


def exported_only(data: FolderFigures) -> FolderFigures | None:
    """``data`` with only the figures the user exported and can open, what the "Gráficos" tab
    shows; None when there is none. A group left empty stays in its place: the tab remembers the
    collapsed groups by index."""
    groups = tuple(
        replace(
            group,
            figures=tuple(
                e
                for e in group.figures
                if e.exported and e.thumb.state is not FigureState.UNAVAILABLE
            ),
            reason="",
        )
        for group in data.groups
    )
    if not any(group.figures for group in groups):
        return None
    return replace(data, groups=groups)


def project_folders(
    root: Path, hidden_dirs: list[str], cancelled: Callable[[], bool] = lambda: False
) -> list[Path]:
    """``root`` and every folder below it that may hold a calculation, a folder before its own
    subfolders (not ``plots/``, ``out/``, ``tmp_remote/`` and the like)."""
    found = [Path(root)]
    for folder in list_folders(Path(root), hidden_dirs, cancelled=cancelled):
        if not any(IGNORED_SUBDIRS.match(part) for part in folder.relative_to(root).parts):
            found.append(folder)
    return found


def _entry(
    folder: Path, module: CalculationModule[Any, Any], result: DetectionResult, reason: str = ""
) -> FigureEntry:
    files = [path for paths in result.files.values() for path in paths]
    thumb = Thumb(FigureState.UNAVAILABLE) if reason else figure_thumbnail(folder, module, files)
    label = module.short_name or module.display_name
    exported = has_export(folder, module.export_stems())
    return FigureEntry(module.kind, label, module.display_name, thumb, reason, exported)


def scan_folder(folder: Path, sniff: SniffFn, memory: FolderMemory | None) -> FolderFigures | None:
    """The figures of ``folder``; None when it gives none."""
    try:
        results = [r for r in detect_folder(folder, sniff, memory) if r.plottable]
    except OSError:
        return None
    plain: list[FigureEntry] = []
    groups: list[FigureGroup] = []
    by_kind: dict[str, DetectionResult] = {}
    badges: list[Badge] = []
    for result in results:
        module = result.module
        if not module.figures:
            plain.append(_entry(folder, module, result))
            by_kind[module.kind] = result
        else:
            try:
                reasons = module.figure_availability(result, memory)
            except LoadError:
                continue
            figures = FigureList.of(module, reasons)
            for name, kinds in figures.groups:
                entries = tuple(
                    _entry(folder, module_for(kind), result, reasons.get(kind, ""))
                    for kind in kinds
                )
                groups.append(FigureGroup(name, entries, figures.group_reason(kinds)))
                by_kind.update(dict.fromkeys(kinds, result))
        badges.append(Badge(module.badge, module.badge_token, module.badge_tooltip()))
    if plain:
        groups.insert(0, FigureGroup("", tuple(plain)))
    if not groups:
        return None
    files = frozenset(
        path for result in by_kind.values() for paths in result.files.values() for path in paths
    )
    return FolderFigures(Path(folder), tuple(groups), by_kind, tuple(badges), files)


def scan_folders(
    folders: Iterable[Path], sniff: SniffFn, memory: FolderMemory | None
) -> dict[Path, FolderFigures]:
    """The figures of each of ``folders`` (a folder before its own subfolders, ``project_folders``),
    whatever their state, without the folders that give none or are only the data of the one above."""
    found: dict[Path, FolderFigures] = {}
    for folder in folders:
        cancel.check()
        try:
            data = scan_folder(folder, sniff, memory)
        except cancel.Cancelled:
            raise
        except Exception as exc:  # one bad folder must not empty the list
            log.warning("folder: cannot read the figures of %s: %s", folder, exc)
            continue
        parent = found.get(folder.parent)
        if data is not None and not (parent is not None and is_part_of(data, parent)):
            found[folder] = data
    return found


def folder_above(folder: Path, root: Path) -> Path:
    """The folder whose line the container of ``folder`` goes under (the root's own: the root)."""
    return folder.parent if folder != root else root


def container_order(folder: Path, root: Path) -> tuple[tuple[str, ...], str]:
    """The sort key of the containers: by the folder above, so each parent has one run of them
    whatever its folders' own subfolders."""
    return folder_above(folder, root).parts, folder.name


def is_part_of(child: FolderFigures, parent: FolderFigures) -> bool:
    """Is ``child`` only the data of ``parent``'s own figures (the ``orbitals/`` of a PDOS run)?
    Then it gets no container of its own."""
    return set(child.results) <= set(parent.results) and bool(child.files & parent.files)


def container_of(
    folder: Path, folders: Collection[Path], parts: Mapping[Path, Path]
) -> Path | None:
    """The folder whose container shows ``folder``: itself, or the one above when it is only that
    one's data (``parts``: child → the folder above it); None when it gives no figure at all."""
    seen = {folder}
    while folder not in folders:
        folder = parts.get(folder, folder)
        if folder in seen:
            return None
        seen.add(folder)
    return folder


def scope_folders(folders: Collection[Path], parts: Mapping[Path, Path], scope: Path) -> list[Path]:
    """The containers the tab shows with ``scope`` open (spec 143): its own (or the one it is part
    of) and those of the folders below it, at any depth."""
    shown = {f for f in folders if f.is_relative_to(scope)}
    if (above := container_of(scope, folders, parts)) is not None:
        shown.add(above)
    return sorted(shown)


def scope_name(scope: Path, root: Path) -> str:
    """The open folder from the project, as the tab says it; empty for the project itself."""
    return "" if scope == root else scope.relative_to(root).as_posix()
