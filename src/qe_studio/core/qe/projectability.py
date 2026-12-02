"""The projectability of each state in a projwfc.x output (spec 126): what SCDM's μ and σ are fitted to.

For every k-point and band, projwfc.x prints the state's energy, its largest projections on the atomic
wavefunctions and their sum (``QE:PP/src/projwfc.f90:441-482``)::

     k =   0.0000000000  0.0000000000  0.0000000000
    ==== e(   5) =   -31.01031 eV ====
         psi = 0.977*[# 217]+0.002*[# 184]+0.002*[# 192]+0.001*[#  19]+0.001*[#  27]
              +0.001*[#  55]+0.001*[# 179]+0.001*[# 187]+0.001*[# 215]
        |psi|^2 = 1.000

``|psi|^2`` is the projectability p_nk of Vitale et al. (2020): how much of the state the atomic orbitals
describe. The ``psi =`` line and its continuation lines are not read. A state whose energy overflowed its
``f11.5`` (``*``) is left out, and a second ``Program PROJWFC`` banner (a rerun appended to the same
file) starts over, as ``lowdin.py`` does with its block.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from .. import cancel

__all__ = ["read_projectabilities"]

_BANNER = "Program PROJWFC"
_ENERGY = re.compile(r"^\s*==== e\(\s*[\d*]+\) =\s*(-?\d+\.\d+) eV ====")
_PSI2 = re.compile(r"^\s*\|psi\|\^2 =\s*(\d+\.\d+)")


def read_projectabilities(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """The energy (eV) and the projectability of every state, in the order printed; both empty when the
    output has none. Raises ``OSError`` as ``open`` does."""
    energies: list[float] = []
    found: list[float] = []
    energy: float | None = None
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in cancel.checked(handle):
            if "====" in line:
                match = _ENERGY.match(line)
                energy = float(match.group(1)) if match else None
            elif "|psi|^2" in line:
                match = _PSI2.match(line)
                if match and energy is not None:
                    energies.append(energy)
                    found.append(float(match.group(1)))
                energy = None
            elif _BANNER in line:
                energies, found, energy = [], [], None
    return np.asarray(energies, dtype=float), np.asarray(found, dtype=float)
