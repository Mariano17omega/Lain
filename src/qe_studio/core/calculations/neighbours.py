"""What the detection of a folder reads from other folders (spec 27-8 R4): the sibling ``*scf*``
folders ``CalculationModule.infer_from_neighbours`` takes the SCF output from, the subfolders
whose PDOS files ``FolderListing.scan`` takes, and the ``inputs/`` and ``outputs/`` of a convergence
test. ``DetectionService.invalidate`` uses the same rules to know which detections a change on disk
touches.
"""

from __future__ import annotations

import fnmatch
import os
from pathlib import Path

from .listing import IGNORED_SUBDIRS, is_pdos_name

__all__ = [
    "NEIGHBOUR_PATTERN",
    "SERIES_INPUTS",
    "SERIES_OUTPUTS",
    "feeds_parent",
    "is_neighbour_scf",
    "neighbour_scf_folders",
    "reads_from",
]

# Sibling folders ``infer_from_neighbours`` takes the SCF output from.
NEIGHBOUR_PATTERN = "*scf*"
# Subfolders a convergence test keeps its runs in (``convergence/series.py``).
SERIES_INPUTS, SERIES_OUTPUTS = "inputs", "outputs"


def is_neighbour_scf(name: str, pattern: str = NEIGHBOUR_PATTERN) -> bool:
    """Whether its siblings' detection reads a folder called ``name`` (shared by the two functions below)."""
    return fnmatch.fnmatch(name.lower(), pattern)


def neighbour_scf_folders(folder: Path, pattern: str = NEIGHBOUR_PATTERN) -> list[Path]:
    """The sibling folders of ``folder`` (never itself) its detection takes an SCF output from."""
    try:
        return sorted(
            p
            for p in folder.parent.iterdir()
            if p.is_dir() and p != folder and is_neighbour_scf(p.name, pattern)
        )
    except OSError:
        return []


def reads_from(key: Path, folder: Path) -> bool:
    """Whether the detection of folder ``key`` may read files of ``folder`` (``folder`` has changed):
    ``key`` lies inside it, or ``folder`` is a sibling SCF folder of ``key``. Pure: no disk, unlike
    ``neighbour_scf_folders``, which it mirrors. See ``feeds_parent`` for the third reader."""
    if key.is_relative_to(folder):
        return True
    return key != folder and key.parent == folder.parent and is_neighbour_scf(folder.name)


def feeds_parent(folder: Path) -> bool:
    """Whether the detection of ``folder.parent`` reads files of ``folder``: ``FolderListing.scan``
    takes the PDOS files of the immediate subfolders that are not ignored (``<calc>/orbitals``),
    and a convergence test the runs of its ``inputs/`` and ``outputs/``, whatever they hold now.
    Reads ``folder`` (one ``scandir``); one that cannot be read (gone, renamed: its files left
    the parent) counts as feeding it."""
    if IGNORED_SUBDIRS.match(folder.name):
        return False
    if folder.name in (SERIES_INPUTS, SERIES_OUTPUTS):
        return True
    try:
        return any(is_pdos_name(e.name) for e in os.scandir(folder) if e.is_file())
    except OSError:
        return True
