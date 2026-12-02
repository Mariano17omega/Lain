"""The ``.win`` of Wannier90 read back (spec 113 R1.1), as the user's script reads it
(``plot_wannier_pure.py:124-158``, ``read_win`` and ``cell_from_block``).

The format (Wannier90 user guide, "Input file"): one ``key = value`` per line (``=``, ``:`` or
blanks between them), keys in any case, ``!`` or ``#`` starting a comment, and blocks between
``begin <name>`` and ``end <name>``. ``unit_cell_cart`` and ``atoms_cart`` may start with a line
holding only the unit (``Bohr`` or ``Ang``, the default). A Unicode minus (U+2212, pasted from a
document) is not a minus for Fortran: the lines that have one outside a comment are a warning.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from ....i18n import _
from ..units import BOHR_TO_ANGSTROM, number

__all__ = ["UNICODE_MINUS", "WinFile", "read_win"]

UNICODE_MINUS = "−"
NO_DIRECTION = "no"  # ``boltz_2d_dir``'s default: periodic in x, y and z

_COMMENT = re.compile(r"[!#]")
_BEGIN = re.compile(r"begin\s+(\w+)")
_END = re.compile(r"end\s+\w+")
_KEY = re.compile(r"([A-Za-z_0-9]+)\s*[=:]?\s*(.*)")


@dataclass(frozen=True, eq=False)
class WinFile:
    """The keys (lower case → the value's text) and the blocks (name → their lines, comments out)."""

    params: dict[str, str] = field(default_factory=dict)
    blocks: dict[str, tuple[str, ...]] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()

    def text(self, key: str) -> str | None:
        return self.params.get(key.lower())

    def number(self, key: str) -> float | None:
        """The value of ``key`` as a number (Fortran's ``1.0d0`` too); None when the key is absent.
        Raises ``ValueError`` when it is there but not a number."""
        text = self.text(key)
        if text is None:
            return None
        tokens = text.split()
        try:
            return number(tokens[0] if tokens else text)
        except ValueError:
            raise ValueError(
                _("{key} = {text} no .win não é um número").format(key=key, text=text)
            ) from None

    @property
    def num_wann(self) -> int | None:
        value = self.number("num_wann")
        return int(value) if value is not None else None

    @property
    def normal(self) -> str:
        """``boltz_2d_dir``: the non-periodic Cartesian direction (``x``, ``y``, ``z``) or ``no``."""
        return (self.text("boltz_2d_dir") or NO_DIRECTION).strip().lower() or NO_DIRECTION

    def _block(self, name: str) -> tuple[str, ...]:
        lines = self.blocks.get(name)
        if not lines:
            raise ValueError(_("O .win não tem o bloco {name}").format(name=name))
        return lines

    @staticmethod
    def _unit(lines: tuple[str, ...]) -> tuple[float, tuple[str, ...]]:
        """The factor to Å of a block that may start with its unit, and its other lines."""
        if lines and len(lines[0].split()) == 1:
            unit = lines[0].strip().lower()
            return (BOHR_TO_ANGSTROM if unit.startswith("bohr") else 1.0), lines[1:]
        return 1.0, lines

    def cell(self) -> np.ndarray:
        """``unit_cell_cart``: rows a1 a2 a3 in Å. Raises ``ValueError``."""
        scale, lines = self._unit(self._block("unit_cell_cart"))
        try:
            rows = [[number(value) for value in line.split()[:3]] for line in lines[:3]]
            cell = np.array(rows, dtype=float)
        except ValueError:
            raise ValueError(_("O bloco unit_cell_cart do .win é ilegível")) from None
        if cell.shape != (3, 3):
            raise ValueError(_("O bloco unit_cell_cart do .win é ilegível"))
        return cell * scale

    def atoms(self) -> tuple[tuple[str, ...], np.ndarray]:
        """The label and the Cartesian position (Å) of every atom, from ``atoms_cart`` or
        ``atoms_frac``. Raises ``ValueError``."""
        if self.blocks.get("atoms_cart"):
            scale, lines = self._unit(self.blocks["atoms_cart"])
            labels, positions = self._rows(lines, "atoms_cart")
            return labels, positions * scale
        labels, fractions = self._rows(self._block("atoms_frac"), "atoms_frac")
        return labels, fractions @ self.cell()

    @staticmethod
    def _rows(lines: tuple[str, ...], name: str) -> tuple[tuple[str, ...], np.ndarray]:
        labels, rows = [], []
        for line in lines:
            tokens = line.split()
            try:
                if len(tokens) < 4:
                    raise ValueError(line)
                rows.append([number(value) for value in tokens[1:4]])
            except ValueError:
                raise ValueError(_("O bloco {name} do .win é ilegível").format(name=name)) from None
            labels.append(tokens[0])
        return tuple(labels), np.array(rows, dtype=float).reshape(-1, 3)

    def kpoints(self) -> np.ndarray:
        """The ``kpoints`` block (fractional, the NSCF's mesh): ``(nk, 3)``. Raises ``ValueError``."""
        try:
            rows = [[number(v) for v in line.split()[:3]] for line in self._block("kpoints")]
        except ValueError:
            raise ValueError(_("O bloco kpoints do .win é ilegível")) from None
        return np.array(rows, dtype=float).reshape(-1, 3)


def read_win(text: str) -> WinFile:
    """The keys and blocks of a ``.win`` (``plot_wannier_pure.py:124-149``)."""
    params: dict[str, str] = {}
    blocks: dict[str, list[str]] = {}
    minus: list[int] = []
    current: str | None = None
    for n, raw in enumerate(text.splitlines(), 1):
        line = _COMMENT.split(raw, maxsplit=1)[0].strip()
        if UNICODE_MINUS in line:
            minus.append(n)
        if not line:
            continue
        low = line.lower()
        if match := _BEGIN.match(low):
            name = str(match.group(1))
            blocks[name], current = [], name
            continue
        if _END.match(low):
            current = None
            continue
        if current:
            blocks[current].append(line)
            continue
        if match := _KEY.match(line):
            params[match.group(1).lower()] = match.group(2).strip()
    warnings = ()
    if minus:
        lines = ", ".join(str(n) for n in minus)
        warnings = (_("Sinal de menos Unicode (−) no .win, linhas {n}").format(n=lines),)
    return WinFile(params, {name: tuple(rows) for name, rows in blocks.items()}, warnings)
