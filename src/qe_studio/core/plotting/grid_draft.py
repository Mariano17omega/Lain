"""The grid being put together in the "Grids" window (spec 136 R2): its cells by position, the one
selected, and whether there is something not saved yet.

Plain data, no Qt; rows and columns are 0-based, as in ``grid``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import replace

from .grid import MAX_SIZE, GridCell, GridSpec, PlotRef, panel_letter

Position = tuple[int, int]
NEW_SIZE = 2  # a new grid is 2 × 2


def default_name(taken: list[str]) -> str:
    """``1``, ``2``…: the first number no saved grid is called."""
    number = 1
    while str(number) in taken:
        number += 1
    return str(number)


class GridDraft:
    def __init__(self, spec: GridSpec, saved_as: str | None = None, *, kept: bool = True):
        """``saved_as``: the saved grid this one is. ``kept``: nothing is lost by dropping it as
        it comes (False for a grid composed from a selection)."""
        self.name, self.rows, self.cols = spec.name, spec.rows, spec.cols
        self.letters = spec.letters
        self.cells: dict[Position, GridCell] = {
            (cell.row, cell.col): cell
            for cell in spec.cells
            if 0 <= cell.row < spec.rows and 0 <= cell.col < spec.cols
        }
        self.selected: Position = self._first_empty() or (0, 0)
        self.saved_as = saved_as
        self._kept: GridSpec | None = self.spec() if kept else None

    @classmethod
    def new(cls, name: str) -> GridDraft:
        return cls(GridSpec(name, NEW_SIZE, NEW_SIZE, letters=True))

    @classmethod
    def from_spec(cls, spec: GridSpec) -> GridDraft:
        """A saved grid, as it was saved."""
        return cls(spec, spec.name)

    @classmethod
    def composed(cls, name: str, refs: Sequence[PlotRef]) -> tuple[GridDraft, int]:
        """A new grid holding ``refs`` in reading order, ⌈√n⌉ columns wide (spec 136 R5), and how
        many did not fit in the largest grid."""
        held = refs[: MAX_SIZE * MAX_SIZE]
        cols = max(1, math.ceil(math.sqrt(len(held))))
        rows = max(1, math.ceil(len(held) / cols))
        cells = [GridCell(*divmod(index, cols), ref) for index, ref in enumerate(held)]
        draft = cls(GridSpec(name, rows, cols, cells, letters=True), kept=False)
        return draft, len(refs) - len(held)

    # -- reading ---------------------------------------------------------------------------------
    def spec(self) -> GridSpec:
        cells = [self.cells[position] for position in sorted(self.cells)]
        return GridSpec(self.name.strip(), self.rows, self.cols, cells, self.letters)

    @property
    def current(self) -> GridCell | None:
        """The cell selected, None when it is empty."""
        return self.cells.get(self.selected)

    @property
    def dirty(self) -> bool:
        """Is there something to lose? A new grid with no figure has nothing."""
        if not self.cells and self.saved_as is None:
            return False
        return self.spec() != self._kept

    def letters_by_position(self) -> dict[Position, str]:
        """The letter of each filled cell, in reading order (none with the letters off)."""
        if not self.letters:
            return {}
        return {position: panel_letter(i) for i, position in enumerate(sorted(self.cells))}

    # -- changes ---------------------------------------------------------------------------------
    def select(self, position: Position) -> None:
        self.selected = position

    def put(self, ref: PlotRef) -> None:
        """``ref`` in the selected cell, and the selection on to the next empty one."""
        old = self.current
        title = old.title if old is not None and old.ref == ref else ""
        self.cells[self.selected] = GridCell(*self.selected, ref, title)
        self.selected = self._first_empty(after=self.selected) or self.selected

    def remove(self) -> None:
        self.cells.pop(self.selected, None)

    def set_title(self, title: str) -> None:
        if cell := self.current:
            self.cells[self.selected] = replace(cell, title=title)

    def outside(self, rows: int, cols: int) -> list[Position]:
        """The filled cells a ``rows`` × ``cols`` grid would not hold."""
        return [(r, c) for r, c in sorted(self.cells) if r >= rows or c >= cols]

    def resize(self, rows: int, cols: int) -> None:
        for position in self.outside(rows, cols):
            del self.cells[position]
        self.rows, self.cols = rows, cols
        row, col = self.selected
        self.selected = (min(row, rows - 1), min(col, cols - 1))

    def mark_saved(self) -> None:
        self.saved_as = self.name.strip()
        self._kept = self.spec()

    def forget_saved(self) -> None:
        """Its saved copy was deleted on purpose: what is on screen is not asked about."""
        self.saved_as = None
        self._kept = self.spec()

    def _first_empty(self, after: Position | None = None) -> Position | None:
        """The first empty position in reading order, from ``after`` on and around."""
        total = self.rows * self.cols
        start = 0 if after is None else after[0] * self.cols + after[1] + 1
        for step in range(total):
            position = divmod((start + step) % total, self.cols)
            if position not in self.cells:
                return position
        return None
