"""What the BoltzWann module of postw90.x writes (spec 113 R1.3).

Every file starts with ``# Written by the BoltzWann module of the Wannier90 code.``; the last comment
line of the header names the columns, which tells the files apart by content:

- ``<seed>_seebeck.dat``: ``Mu(eV) Temp(K) Seebeck_xx … Seebeck_zz``, nine components in the order
  ``SEEBECK_ORDER`` (the whole 3×3 tensor, row-major), V/K;
- ``_elcond.dat`` (``ElCond_*``, 1/(Ω·m)), ``_sigmas.dat`` (``(Sigma*S)_*``, A/(m·K)) and
  ``_kappa.dat`` (``Kappa_*``, the coefficient K, W/(m·K)): six components of a symmetric tensor in
  the order ``TENSOR6_ORDER``;
- ``_boltzdos.dat``: ``Energy(eV) DOS [DOS DOS ...]``, with the smearing and the cell volume in the
  header;
- ``_tdf.dat``: the transport distribution function (not read: spec 113, out of scope).

The grids are read as the user's script reads them (``plot_wannier_pure.py:260-269``, ``load_boltz``):
sorted by (μ, T) and required to be a full regular grid.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ....i18n import _
from ... import cancel

__all__ = [
    "BOLTZ_HEADER",
    "COMPONENTS",
    "SEEBECK_ORDER",
    "TENSOR6_ORDER",
    "BoltzDos",
    "BoltzGrid",
    "boltz_kind",
    "load_boltz",
    "read_boltzdos",
    "relaxation_time",
]

BOLTZ_HEADER = "# Written by the BoltzWann module of the Wannier90 code."
TENSOR6_ORDER = ("xx", "xy", "yy", "xz", "yz", "zz")
SEEBECK_ORDER = ("xx", "xy", "xz", "yx", "yy", "yz", "zx", "zy", "zz")
COMPONENTS = {"seebeck": 9, "elcond": 6, "sigmas": 6, "kappa": 6}  # columns after Mu and Temp
# The column name that tells each file apart, looked for in the header's comment lines.
_KINDS = (
    ("Seebeck_xx", "seebeck"),
    ("ElCond_xx", "elcond"),
    ("(Sigma*S)_xx", "sigmas"),
    ("Kappa_xx", "kappa"),
    ("TDF_xx", "tdf"),
    ("Energy(eV) DOS", "boltzdos"),
)
_HEADER_LINES = 20
_SMEARING = re.compile(r"fixed smearing of\s+([\d.Ee+-]+)\s*eV")
_VOLUME = re.compile(r"Cell volume \(ang\^3\):\s*([\d.Ee+-]+)")
_RELAXATION = re.compile(r"Relaxation time \(fs\):\s*([\d.Ee+-]+)")


def _header(path: Path) -> list[str]:
    """The comment lines at the top of a BoltzWann file."""
    lines = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for _n, line in zip(range(_HEADER_LINES), handle, strict=False):
            if not line.startswith("#"):
                break
            lines.append(line)
    return lines


def boltz_kind(path: Path) -> str | None:
    """``seebeck``, ``elcond``, ``sigmas``, ``kappa``, ``boltzdos`` or ``tdf``, by the columns its
    header names; None for another file. Raises ``OSError``."""
    header = _header(path)
    if not header or not header[0].startswith(BOLTZ_HEADER):
        return None
    text = "".join(header)
    return next((kind for needle, kind in _KINDS if needle in text), None)


@dataclass(frozen=True, eq=False)
class BoltzGrid:
    """A BoltzWann table on its (μ, T) grid."""

    mu: np.ndarray  # (nμ,) eV, absolute
    temperature: np.ndarray  # (nT,) K
    data: np.ndarray  # (nμ, nT, ncomp), SI

    def same_grid(self, other: BoltzGrid) -> bool:
        return (
            self.mu.shape == other.mu.shape
            and self.temperature.shape == other.temperature.shape
            and bool(np.allclose(self.mu, other.mu))
            and bool(np.allclose(self.temperature, other.temperature))
        )


def load_boltz(path: Path, ncomp: int) -> BoltzGrid:
    """The table of ``path`` with ``ncomp`` components after ``Mu Temp`` (``:260-269``). Raises
    ``OSError`` or ``ValueError`` (other columns, not a regular grid)."""
    name = Path(path).name
    cancel.check()
    try:
        data = np.loadtxt(path, ndmin=2)
    except ValueError:
        raise ValueError(_("{name}: não é uma tabela do BoltzWann").format(name=name)) from None
    cancel.check()
    if data.shape[1] != 2 + ncomp:
        message = _("{name}: esperadas {expected} colunas, há {found}")
        raise ValueError(message.format(name=name, expected=2 + ncomp, found=data.shape[1]))
    data = data[np.lexsort((data[:, 1], data[:, 0]))]
    mu, temperature = np.unique(data[:, 0]), np.unique(data[:, 1])
    if len(mu) * len(temperature) != len(data):
        raise ValueError(_("{name}: a grade (μ, T) não é regular").format(name=name))
    return BoltzGrid(mu, temperature, data[:, 2:].reshape(len(mu), len(temperature), ncomp))


@dataclass(frozen=True, eq=False)
class BoltzDos:
    """The DOS of ``_boltzdos.dat``: states/eV per cell, the spin factor 2 included."""

    energy: np.ndarray  # eV, absolute
    dos: np.ndarray  # the first DOS column (the total)
    smearing: float | None  # eV, the fixed smearing; None for an adaptive one
    volume: float | None  # Å³, the cell volume BoltzWann used

    @property
    def step(self) -> float:
        return float(self.energy[1] - self.energy[0]) if len(self.energy) > 1 else 0.0


def read_boltzdos(path: Path) -> BoltzDos:
    """Raises ``OSError`` or ``ValueError``."""
    name = Path(path).name
    header = "".join(_header(path))
    cancel.check()
    try:
        data = np.loadtxt(path, ndmin=2)
    except ValueError:
        data = np.empty((0, 0))
    if data.ndim != 2 or data.shape[1] < 2 or len(data) < 2:
        raise ValueError(_("{name}: não é a DOS do BoltzWann").format(name=name))
    smearing, volume = _SMEARING.search(header), _VOLUME.search(header)
    return BoltzDos(
        data[:, 0].copy(),
        data[:, 1].copy(),
        float(smearing.group(1)) if smearing else None,
        float(volume.group(1)) if volume else None,
    )


def relaxation_time(text: str) -> float | None:
    """τ (fs) the BoltzWann section of a ``.wpout`` printed (``:412-413``)."""
    match = _RELAXATION.search(text)
    return float(match.group(1)) if match else None
