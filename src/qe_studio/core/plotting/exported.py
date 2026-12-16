"""The thumbnail of a figure from the image the user exported into ``plots/`` (the PNG that "Gerar
Plot" or Ctrl+E wrote), the newest one, reduced to the size of the others; the cache of thumbnails
(``thumbs.py``) is the fallback for a figure never exported. No Qt; for workers.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from io import BytesIO
from pathlib import Path

from PIL import Image

from ..calculations.base import CalculationModule
from .saved import exported_images
from .thumbs import PAPER, THUMB_SIZE, FigureState, Thumb, read_thumbnail

log = logging.getLogger(__name__)


def _reduced(path: Path) -> bytes:
    """``path`` fitted in ``THUMB_SIZE`` on white paper (an export may be transparent)."""
    with Image.open(path) as source:
        image = source.convert("RGBA")
    image.thumbnail(THUMB_SIZE, Image.Resampling.LANCZOS)
    paper = Image.new("RGBA", image.size, PAPER)
    paper.alpha_composite(image)
    buffer = BytesIO()
    paper.convert("RGB").save(buffer, format="PNG")
    return buffer.getvalue()


def exported_thumbnail(
    folder: Path, module: CalculationModule, files: Iterable[Path]
) -> Thumb | None:
    """The newest exported PNG of the figure, as a thumbnail: stale when a file the figure reads
    is newer than it. None when there is none, or it cannot be read."""
    images = exported_images(folder, module.export_stems())
    if not images:
        return None
    image = images[-1]
    try:
        made = image.stat().st_mtime_ns
        png = _reduced(image)
        stale = any(Path(f).stat().st_mtime_ns > made for f in files if Path(f).exists())
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        log.debug("file: cannot read the exported figure %s: %s", image, exc)
        return None
    return Thumb(FigureState.STALE if stale else FigureState.GENERATED, png)


def figure_thumbnail(folder: Path, module: CalculationModule, files: Iterable[Path]) -> Thumb:
    """What the tab shows of a figure: its exported image, else the cached thumbnail."""
    files = tuple(files)
    return exported_thumbnail(folder, module, files) or read_thumbnail(folder, module.kind)
