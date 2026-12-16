"""The figures of the command palette (spec 140): the "# Gráficos" group, which finds a figure of
any folder of the open project by its name or its folder's and opens it in the folder's tab.

The figures are the ones of the "Gráficos" tab (spec 135), which the gallery controller scans in a
worker; here they are only listed as rows and opened by the gallery's own click.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from ...core.search.figure_index import FigureHit, figure_hits
from ...core.search.fuzzy import SCOPES, Candidate
from ..widgets.shell.command_palette import PaletteRow

if TYPE_CHECKING:
    from ..plot.gallery_controller import GalleryController

GRAPHS = SCOPES["#"]
MAX_UNPREFIXED = 8  # figures shown among the other results (R1)
FIGURE_KEY = "figure"


class PaletteFigures:
    def __init__(self, gallery: Callable[[], GalleryController | None], local: Callable[[], bool]):
        self._gallery, self._local = gallery, local
        self._watching = False

    def _source(self) -> GalleryController | None:
        gallery = self._gallery()
        return gallery if gallery is not None and self._local() else None

    def ensure(self, on_changed: Callable[[], None]) -> None:
        """The figures are read when the palette opens, if the tab never did; ``on_changed`` runs
        when the scan brings more or a thumbnail arrives."""
        gallery = self._source()
        if gallery is None:
            return
        if not self._watching:
            self._watching = True
            gallery.changed.connect(on_changed)
        gallery.ensure_scanned()

    def hits(self) -> list[FigureHit]:
        gallery = self._source()
        return figure_hits(gallery.folders.values()) if gallery is not None else []

    def rows(self) -> tuple[dict[str, PaletteRow], list[Candidate]]:
        """The rows by key and their candidates (the name, then the folder's)."""
        rows: dict[str, PaletteRow] = {}
        candidates: list[Candidate] = []
        for hit in self.hits():
            key = f"{FIGURE_KEY}:{hit.kind}:{hit.folder}"
            rows[key] = PaletteRow(
                key,
                "",
                hit.name,
                figure=True,
                png=hit.thumb.png,
                trail=hit.folder_name,
            )
            candidates.append(Candidate(key, GRAPHS, hit.text))
        return rows, candidates

    def open(self, value: str) -> None:
        """Choose a row: ``value`` is ``<kind>:<folder>`` (a folder's name may hold colons)."""
        gallery = self._source()
        kind, _sep, folder = value.partition(":")
        if gallery is not None and folder:
            gallery.open_figure(Path(folder), kind)
