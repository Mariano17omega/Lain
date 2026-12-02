"""The bands Wannier90 interpolated and the eigenvalues it was built from (spec 113 R1.2).

- ``<seed>_band.dat`` (``bands_plot = true``): one block per band, separated by a blank line, each
  ``x E`` along the path, x in Å⁻¹ (``plot_wannier_pure.py:161-168``, ``read_band_blocks``).
- ``<seed>_band.labelinfo.dat``: a row per high-symmetry point, ``label index x kx ky kz`` with the
  1-based index of the path point and its fractional k (``:171-177``).
- ``<seed>.eig`` (pw2wannier90.x): ``band k E`` (eV), the band index running fastest (``:180-183``).

These files have no header: they are found by the seed of the ``.win`` (the names Wannier90 gives
them) and their shape is checked here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ....i18n import _
from ... import cancel
from ..bands_x import BandData

__all__ = ["Label", "read_band_dat", "read_eig", "read_labelinfo"]

_BLANK = re.compile(r"\n\s*\n")


def _text(path: Path) -> str:
    return Path(path).read_text(encoding="utf-8", errors="replace")


def read_band_dat(path: Path) -> BandData:
    """``x[k]`` (Å⁻¹) and ``energies[band, k]`` (eV, absolute). Raises ``OSError`` or
    ``ValueError``."""
    name = Path(path).name
    blocks = [block for block in _BLANK.split(_text(path).strip()) if block.strip()]
    arrays = []
    for block in cancel.checked(blocks, every=16):
        try:
            rows = np.loadtxt(block.splitlines(), ndmin=2)
        except ValueError:
            rows = np.empty((0, 0))
        if rows.ndim != 2 or rows.shape[1] < 2 or not len(rows):
            raise ValueError(_("{name}: não são as bandas do Wannier90").format(name=name))
        arrays.append(rows)
    if not arrays:
        raise ValueError(_("{name}: não são as bandas do Wannier90").format(name=name))
    if len({len(rows) for rows in arrays}) != 1:
        message = _("{name}: as bandas têm números de pontos k diferentes")
        raise ValueError(message.format(name=name))
    return BandData(arrays[0][:, 0].copy(), np.array([rows[:, 1] for rows in arrays]))


@dataclass(frozen=True)
class Label:
    """A high-symmetry point of the Wannier90 path."""

    label: str
    index: int  # 0-based index of the path point
    x: float  # Å⁻¹
    k: tuple[float, float, float]  # fractional


def read_labelinfo(path: Path) -> list[Label]:
    """The rows of ``<seed>_band.labelinfo.dat`` (``:171-177``). Raises ``OSError`` or
    ``ValueError``."""
    found = []
    for line in _text(path).splitlines():
        parts = line.split()
        if len(parts) < 6:
            continue
        try:
            k = (float(parts[3]), float(parts[4]), float(parts[5]))
            found.append(Label(parts[0], int(parts[1]) - 1, float(parts[2]), k))
        except ValueError:
            message = _("{name}: linha ilegível: {line}")
            raise ValueError(message.format(name=Path(path).name, line=line.strip())) from None
    return found


def read_eig(path: Path) -> np.ndarray:
    """The eigenvalues of the ``.eig``, ``(nk, nbands)`` in eV (``:180-183``). Raises ``OSError``
    or ``ValueError``."""
    name = Path(path).name
    cancel.check()
    try:
        data = np.loadtxt(path, ndmin=2)
    except ValueError:
        data = np.empty((0, 0))
    cancel.check()
    if data.ndim != 2 or data.shape[1] != 3 or not len(data):
        raise ValueError(_("{name}: não é um .eig (banda, k, E)").format(name=name))
    n_bands, n_k = int(data[:, 0].max()), int(data[:, 1].max())
    if n_bands * n_k != len(data):
        raise ValueError(_("{name}: não é um .eig (banda, k, E)").format(name=name))
    return data[:, 2].reshape(n_k, n_bands)
