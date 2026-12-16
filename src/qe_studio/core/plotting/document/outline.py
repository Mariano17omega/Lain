"""The project as the export window lists it and as the document is organized (spec 146 R1, R3):
the folders that have something to export, in natural order, each with its ``notes.md`` and its
figures. Reads the disk only in ``read_project``: for workers.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from ... import cancel
from ...calculations.base import SniffFn
from ...files.paths import natural_key
from ...project.folder_memory import FolderMemory
from ..gallery import FolderFigures, project_folders, scan_folders
from ..thumbs import FigureState

NOTES_NAME = "notes.md"  # the user's notes of a folder, by this exact name (R7)
LAST_LEVEL = 5  # chapter 0, section, subsection, subsubsection, paragraph, subparagraph 5


class FigureKey(NamedTuple):
    folder: Path
    kind: str


@dataclass(frozen=True)
class FigureItem:
    key: FigureKey
    name: str
    state: FigureState
    reason: str = ""  # why it cannot be drawn (``UNAVAILABLE``)

    @property
    def available(self) -> bool:
        return self.state is not FigureState.UNAVAILABLE


@dataclass(frozen=True)
class FolderNode:
    """A folder with something to export in it or below it; the root is the project."""

    folder: Path
    figures: tuple[FigureItem, ...] = ()
    has_note: bool = False
    children: tuple[FolderNode, ...] = ()

    @property
    def name(self) -> str:
        return self.folder.name

    @property
    def empty(self) -> bool:
        """Only the project itself can be."""
        return not (self.figures or self.has_note or self.children)

    def walk(self) -> Iterator[FolderNode]:
        """This folder and the ones below, in the order of the document."""
        yield self
        for child in self.children:
            yield from child.walk()


@dataclass(frozen=True)
class Section:
    """A title of the document with what comes right after it: the note, then the figures."""

    level: int  # 0: chapter … ``LAST_LEVEL``: subparagraph
    title: str
    folder: Path
    note: bool = False
    figures: tuple[FigureKey, ...] = ()


def find_notes(folders: Iterable[Path]) -> set[Path]:
    """The folders that have a ``notes.md``."""
    return {folder for folder in folders if (folder / NOTES_NAME).is_file()}


def read_project(
    root: Path, hidden_dirs: list[str], sniff: SniffFn, memory: FolderMemory | None
) -> FolderNode:
    """Worker: the project's folders with figures (whatever their state) or notes."""
    folders = project_folders(root, hidden_dirs, cancel.is_cancelled)
    figures = scan_folders(folders, sniff, memory)
    cancel.check()
    return project_tree(root, figures, find_notes(folders))


def project_tree(
    root: Path, figures: Mapping[Path, FolderFigures], notes: Iterable[Path]
) -> FolderNode:
    """The folders of ``figures`` and ``notes`` under ``root``, with the ones that lead to them."""
    root, noted = Path(root), set(notes)
    below: dict[Path, set[Path]] = {}
    for folder in (*figures, *noted):
        while folder != root and folder.is_relative_to(root):
            below.setdefault(folder.parent, set()).add(folder)
            folder = folder.parent

    def node(folder: Path) -> FolderNode:
        children = sorted(below.get(folder, ()), key=lambda child: natural_key(child.name))
        data = figures.get(folder)
        items = tuple(
            FigureItem(FigureKey(folder, e.kind), e.name, e.thumb.state, e.reason)
            for e in (data.figures() if data is not None else ())
        )
        return FolderNode(folder, items, folder in noted, tuple(node(child) for child in children))

    return node(root)


def sections(
    tree: FolderNode,
    figure_chosen: Callable[[FigureKey], bool],
    note_chosen: Callable[[Path], bool],
) -> list[Section]:
    """The document's titles in order, for what was chosen: only folders with something chosen in
    them or below. What is in the project's own folder makes a first chapter with its name; past the
    last level a folder is titled by its path from that level, and only if it has content of its own.
    """
    found: list[Section] = []

    def own(node: FolderNode) -> tuple[bool, tuple[FigureKey, ...]]:
        figures = tuple(i.key for i in node.figures if i.available and figure_chosen(i.key))
        return node.has_note and note_chosen(node.folder), figures

    def has_content(node: FolderNode) -> bool:
        return any(any(own(one)) for one in node.walk())

    def add(node: FolderNode, depth: int, trail: tuple[str, ...]) -> None:
        note, figures = own(node)
        if depth > LAST_LEVEL:
            trail = (*trail, node.name)
        if depth <= LAST_LEVEL:
            found.append(Section(depth, node.name, node.folder, note, figures))
            trail = (node.name,)
        elif note or figures:
            found.append(Section(LAST_LEVEL, "/".join(trail), node.folder, note, figures))
        for child in node.children:
            if has_content(child):
                add(child, depth + 1, trail)

    note, figures = own(tree)
    if note or figures:
        found.append(Section(0, tree.name, tree.folder, note, figures))
    for child in tree.children:
        if has_content(child):
            add(child, 0, ())
    return found
