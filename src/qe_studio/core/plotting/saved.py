"""Whether a simulation folder was plotted before: what the sidebar "Plot" shows without asking.

Two things in its ``plots/`` (``plots_remote/`` in a scratch copy, spec 66) say so: a ``<kind>.plot``
(the settings of a plot the user edited) and figures (what "Gerar Plot" and Ctrl+E write: a file in
an export format). The 3D window's ``view3d.plot`` and its prints (``…-3d.png``), a grid's exports
(``grid_*``, in the project root) and whatever else is there (the ``.….tmp`` of an export that
crashed, a CSV, a note, a folder) are not plots of the folder, nor is a ``.plot`` that older versions
left in the folder itself (not read any more). Asked for one kind (the bands + DOS figure of two selected folders, kept in the bands folder),
only that kind's ``<kind>.plot`` and figures count. Reads the folder, so it runs in a worker.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import get_args

from ..config import ExportFormat
from .names import plots_folder
from .plot_file import SUFFIX

NOT_A_PLOT = {"view3d" + SUFFIX}
FIGURE_SUFFIXES = {f".{fmt}" for fmt in get_args(ExportFormat)}
GRID_PREFIX = "grid_"
PRINT = re.compile(r"-3d(_\d+)?$")  # image_file.print_stem: ``<prefix>-3d``, ``…_2`` if taken


def was_plotted(folder: Path, kind: str | None = None) -> bool:
    """True when ``folder/plots`` has a ``.plot`` file or an exported figure of the folder's own;
    with ``kind``, of that kind: its ``<kind>.plot`` or a figure named after it (``…-<kind>``, the
    default ``export_stem``, or ``…-<kind>_2``). Never raises."""
    named = None if kind is None else named_stem((kind,))
    try:
        return any(
            _is_settings(e, kind) or (_is_figure(e) and (named is None or named.search(e.stem)))
            for e in plots_folder(folder).iterdir()
        )
    except OSError:
        return False


def named_stem(stems: Iterable[str]) -> re.Pattern[str]:
    """The names an export of one of ``stems`` has: ``…-<stem>``, or ``…-<stem>_2`` if taken."""
    return re.compile(rf"(^|-)({'|'.join(re.escape(stem) for stem in stems)})(_\d+)?$")


def has_export(folder: Path, stems: Iterable[str]) -> bool:
    """True when ``folder/plots`` has a figure, in any export format, under one of ``stems``. Never
    raises."""
    named = named_stem(stems)
    try:
        return any(_is_figure(e) and named.search(e.stem) for e in plots_folder(folder).iterdir())
    except OSError:
        return False


def exported_images(folder: Path, stems: Iterable[str]) -> list[Path]:
    """The PNG figures in ``folder/plots`` exported under one of ``stems``, oldest first. Never
    raises."""
    named = named_stem(stems)
    try:
        found = [
            e
            for e in plots_folder(folder).iterdir()
            if e.suffix.lower() == ".png" and _is_figure(e) and named.search(e.stem)
        ]
        return sorted(found, key=lambda e: e.stat().st_mtime_ns)
    except OSError:
        return []


def _is_settings(entry: Path, kind: str | None = None) -> bool:
    if kind is not None and entry.name != kind + SUFFIX:
        return False
    return entry.name.endswith(SUFFIX) and entry.name not in NOT_A_PLOT and entry.is_file()


def _is_figure(entry: Path) -> bool:
    return (
        entry.suffix.lower() in FIGURE_SUFFIXES
        and not entry.name.startswith(".")
        and not entry.stem.startswith(GRID_PREFIX)
        and not PRINT.search(entry.stem)
        and entry.is_file()
    )
