"""The dates of the files a figure was read from (spec 135 R2). No Qt.

Taken when the data is loaded, so redrawing data still in memory never hides a change on disk.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path


def stamp_files(paths: Iterable[Path]) -> dict[str, int]:
    """``{path: mtime_ns}`` of the files of ``paths`` that are there."""
    stamps = {}
    for path in paths:
        try:
            stamps[str(path)] = Path(path).stat().st_mtime_ns
        except OSError:
            continue
    return stamps


def changed(stamps: Mapping[str, int]) -> bool:
    """Does a file of ``stamps`` have another date than it had, or is it gone? Not only a newer
    one: a pull that keeps the cluster's dates (``rsync -t``) or a restored copy can be older."""
    for path, then in stamps.items():
        try:
            if Path(path).stat().st_mtime_ns != then:
                return True
        except OSError:
            return True
    return False
