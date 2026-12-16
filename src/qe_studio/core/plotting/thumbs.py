"""The thumbnails of the figures (spec 135 R1, R2): a small PNG and the dates of the files it was
drawn from, one pair per folder and kind, in the user's cache and never in the simulation folder.
Deleting the cache only makes the figures show as not generated. No Qt; everything here is for workers.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from io import BytesIO
from pathlib import Path
from typing import Any

import matplotlib

from ..appdirs import atomic_write_bytes, atomic_write_text, cache_dir
from ..calculations.base import CalculationModule
from ..calculations.stamps import changed
from .export import render_figure
from .mpl_lock import MPL_LOCK
from .style import figure_style

log = logging.getLogger(__name__)

THUMB_SIZE = (240, 180)  # pixels the whole figure fits in
LIMIT_BYTES = 100 * 1024 * 1024
PAPER = "#ffffff"  # white as the export, whatever the app theme or the figure's background


class FigureState(StrEnum):
    GENERATED = "generated"
    STALE = "stale"
    NONE = "none"  # not generated: no thumbnail
    UNAVAILABLE = "unavailable"  # needs a folder that is missing


@dataclass(frozen=True)
class Thumb:
    state: FigureState
    png: bytes | None = None


def thumbs_dir() -> Path:
    return cache_dir() / "thumbs"


def _folder_dir(folder: Path) -> Path:
    digest = hashlib.sha1(os.fsencode(folder), usedforsecurity=False).hexdigest()
    return thumbs_dir() / digest[:20]


def png_path(folder: Path, kind: str) -> Path:
    return _folder_dir(folder) / f"{kind}.png"


def _stamps_path(folder: Path, kind: str) -> Path:
    return _folder_dir(folder) / f"{kind}.json"


def write_thumbnail(
    module: CalculationModule[Any, Any],
    dataset: Any,
    params: Any,
    folder: Path,
    kind: str,
    stamps: Mapping[str, int],
) -> bool:
    """Draw the figure small, on white paper, and keep it with the ``stamps`` of its data; False
    when the one kept already shows the same data and parameters."""
    look = hashlib.sha1(repr(params).encode(), usedforsecurity=False).hexdigest()
    record = {"files": dict(stamps), "look": look}
    if png_path(folder, kind).is_file() and _record(folder, kind) == record:
        return False
    twin = copy.copy(params)
    twin.background = PAPER
    width, height = twin.figure_size
    dpi = min(THUMB_SIZE[0] / width, THUMB_SIZE[1] / height)
    style = figure_style(PAPER)
    buffer = BytesIO()
    with MPL_LOCK:
        figure = render_figure(module, dataset, twin, style, dpi)
        with matplotlib.rc_context(style.rc(twin.font_size)):
            figure.savefig(buffer, format="png", dpi=dpi, facecolor=figure.get_facecolor())
    atomic_write_bytes(png_path(folder, kind), buffer.getvalue())
    atomic_write_text(_stamps_path(folder, kind), json.dumps(record))
    return True


def _record(folder: Path, kind: str) -> dict[str, Any] | None:
    try:
        return json.loads(_stamps_path(folder, kind).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_thumbnail(folder: Path, kind: str) -> Thumb:
    """The thumbnail of a figure and its state; reading it counts as using it (``trim``)."""
    path = png_path(folder, kind)
    try:
        record = _record(folder, kind)
        if record is None:
            return Thumb(FigureState.NONE)
        png = path.read_bytes()
        state = FigureState.STALE if changed(record["files"]) else FigureState.GENERATED
    except (OSError, KeyError, TypeError, AttributeError):
        return Thumb(FigureState.NONE)
    with contextlib.suppress(OSError):
        os.utime(path)
    return Thumb(state, png)


def trim(limit: int = LIMIT_BYTES) -> int:
    """Remove the thumbnails used longest ago until the cache fits ``limit``; how many went."""
    entries: list[tuple[float, int, Path]] = []  # (last used, bytes, png)
    total = 0
    for png in thumbs_dir().glob("*/*.png"):
        try:
            used = png.stat()
            size = used.st_size
            with contextlib.suppress(FileNotFoundError):
                size += png.with_suffix(".json").stat().st_size
        except OSError:
            continue
        entries.append((used.st_mtime, size, png))
        total += size
    removed = 0
    for _used, size, png in sorted(entries):
        if total <= limit:
            break
        for path in (png, png.with_suffix(".json")):
            with contextlib.suppress(OSError):
                path.unlink()
        with contextlib.suppress(OSError):
            png.parent.rmdir()  # only when it was the folder's last
        total -= size
        removed += 1
    if removed:
        log.debug("file: removed %d old thumbnails", removed)
    return removed
