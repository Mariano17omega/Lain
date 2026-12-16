"""The data of a plot as a table, and its CSV text (spec 32 R4).

Columns side by side, each with its own name and length: a plot with two axes of different grids
(bands + DOS) is two blocks in one table, the shorter one blank at its end. The CSV is made for the
Excel / LibreOffice / Origin of a Portuguese-speaking user: the decimal is a comma, so the
columns are separated by ``;``.
"""

from __future__ import annotations

import csv
import io
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np

# The one file with a decimal comma (spec 32): Excel and Origin in a Portuguese locale read it so.
# Everything else Lain writes uses the point, as QE does (tests/test_decimal_point.py).
DELIMITER = ";"
LINE_END = "\n"
# Digits: QE prints at most 8, and E − E_F carries ~1e-16 of rounding noise to drop.
SIGNIFICANT = 10
FULL_PRECISION = 15  # a number as read from the output: a total energy has 12 digits or more
BOM = "\ufeff"  # Excel in a Portuguese locale reads a CSV as UTF-8 only with it


@dataclass(frozen=True)
class Column:
    name: str
    values: np.ndarray  # numbers, or texts (the meshes of a convergence test)
    digits: int = SIGNIFICANT


@dataclass(frozen=True)
class PlotTable:
    columns: tuple[Column, ...]

    @classmethod
    def of(cls, columns: Iterable[Column]) -> PlotTable:
        return cls(tuple(columns))

    def __add__(self, other: PlotTable) -> PlotTable:
        """The columns of ``other`` after these (the blocks of a plot with two axes)."""
        return PlotTable(self.columns + other.columns)

    @property
    def rows(self) -> int:
        return max((len(column.values) for column in self.columns), default=0)


def cell(value: float | str, digits: int = SIGNIFICANT) -> str:
    """A text as it is; a number as text with a decimal comma, ``digits`` significant digits (the
    rounding noise of ``E − E_F`` does not become digits of the file); empty for NaN and infinity
    (nothing plotted)."""
    if isinstance(value, str):
        return value
    number = float(value)
    if not math.isfinite(number):
        return ""
    return format(number, f".{digits}g").replace(".", ",")


def to_csv(table: PlotTable) -> str:
    """The names of the columns, then one line per row; no byte-order mark (the file writer adds it,
    ``BOM``)."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=DELIMITER, lineterminator=LINE_END)
    writer.writerow([column.name for column in table.columns])
    columns: list[tuple[Sequence[float | str], int]] = [
        (np.asarray(c.values).tolist(), c.digits) for c in table.columns
    ]
    for row in range(table.rows):
        writer.writerow([cell(v[row], d) if row < len(v) else "" for v, d in columns])
    return out.getvalue()
