"""The convergence of a wannier90.x run, read from its ``.wout`` (spec 125 R1). The messages and
columns are those of Wannier90's ``disentangle.F90`` and ``wannierise.F90``.

- the disentanglement rows end in ``<-- DIS``, followed by "criteria satisfied" or "not satisfied";
- the wannierisation writes "criteria satisfied" only with ``conv_window > 1``, and nothing when it
  reaches ``num_iter``: so the total spread of its last two ``<-- CONV`` rows is kept too. A row
  starts with the iteration and ends with ``spread time <-- CONV`` (the gamma-only one has no
  "RMS Gradient" column); the table's header and borders carry the same tag;
- the spread of each function counts only under ``Final State``: the initial state and every printed
  cycle share its format. The block ends on ``Omega Total``.
"""

from __future__ import annotations

import re
from collections import deque
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from ... import cancel
from ..units import BOHR_TO_ANGSTROM

__all__ = ["FinalSpreads", "WoutFile", "read_wout"]

_OMEGA = re.compile(r"Omega (I|D|OD|Total)\s*=\s*(\S+)")


@dataclass(frozen=True)
class FinalSpreads:
    """The spreads of the final state, in Å²."""

    omega_i: float
    omega_d: float
    omega_od: float
    total: float
    largest: float  # of one Wannier function


@dataclass(frozen=True)
class WoutFile:
    disentangled: bool  # it has ``<-- DIS`` rows
    dis_converged: bool | None  # None: neither message (no disentanglement, or cut during it)
    converged: bool  # the wannierisation wrote "convergence criteria satisfied"
    # |S1 − S2| / S2 of the last two printed spreads and the iterations between them.
    change: tuple[float, int] | None
    finished: bool  # the ``Final State`` block reached its ``Omega Total``
    # None without a finished final state, or when it has no Ω_I and Ω_OD (selective localisation).
    spreads: FinalSpreads | None


def _conv_row(line: str) -> tuple[int, float] | None:
    """(iteration, total spread) of a ``<-- CONV`` row; None for the table's header."""
    fields = line.split()
    try:
        return int(fields[0]), float(fields[-4])
    except (ValueError, IndexError):
        return None


class _FinalState:
    """The ``Final State`` block, fed line by line until its ``Omega Total``."""

    def __init__(self) -> None:
        self.widths: list[float] = []
        self.omega: dict[str, float] = {}
        self.factor = 1.0  # to Å²: the unit is on the first Ω line
        self.listing = True  # before ``Sum of centres and spreads``
        self.finished = False

    def feed(self, line: str) -> None:
        if "Sum of centres and spreads" in line:
            self.listing = False
        elif self.listing:
            if "WF centre and spread" in line:
                self._width(line)
        else:
            if "(Bohr^2)" in line:
                self.factor = BOHR_TO_ANGSTROM**2
            found = _OMEGA.search(line)
            if found is None:
                # "Omega Total_C" ends the block of a constrained selective localisation.
                self.finished = "Omega Total" in line
                return
            with suppress(ValueError):  # Fortran's "*****": the value did not fit
                self.omega[found[1]] = float(found[2])
            self.finished = found[1] == "Total"

    def _width(self, line: str) -> None:
        with suppress(ValueError, IndexError):  # a line cut by an interrupted job
            self.widths.append(float(line.rsplit(")", 1)[1].split()[0]))

    def spreads(self) -> FinalSpreads | None:
        if not self.finished or not self.widths or not {"I", "D", "OD", "Total"} <= set(self.omega):
            return None
        i, d, od, total, largest = (
            value * self.factor
            for value in (*(self.omega[k] for k in ("I", "D", "OD", "Total")), max(self.widths))
        )
        return FinalSpreads(i, d, od, total, largest)


def read_wout(path: Path) -> WoutFile:
    """What the run says of its convergence. Raises ``OSError``."""
    disentangled = converged = False
    dis_converged: bool | None = None
    rows: deque[tuple[int, float]] = deque(maxlen=2)
    final: _FinalState | None = None
    with Path(path).open(encoding="utf-8", errors="replace") as handle:
        for line in cancel.checked(handle):
            if final is not None and not final.finished:
                final.feed(line)
            elif line.strip() == "Final State":
                final = _FinalState()
            elif "<-- DIS" in line:
                disentangled = True
            elif "<-- CONV" in line:
                row = _conv_row(line)
                if row is not None:
                    rows.append(row)
            elif "Disentanglement convergence criteria" in line:
                dis_converged = "not satisfied" not in line
            elif "Wannierisation convergence criteria satisfied" in line:
                converged = True
    change = None
    if len(rows) == 2 and rows[1][1] > 0:
        (first, before), (last, after) = rows
        change = (abs(before - after) / after, last - first)
    return WoutFile(
        disentangled,
        dis_converged,
        converged,
        change,
        final is not None and final.finished,
        final.spreads() if final is not None else None,
    )
