"""What a pw.x output says of the calculation before it starts: the cutoffs, the atoms, the cell, the
smearing and the number of k-points. ``PwOutput`` has what the run gave; this is what it was asked for.

The header is streamed up to the ``number of k points`` line, the last of these, so a file of hundreds
of MB costs the same as a small one. A run cut before that line gives what it printed.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from pathlib import Path

from .relax import NUMBER
from .structure import SiteList
from .units import number

_VALUES = {
    "ecutwfc": re.compile(rf"kinetic-energy cutoff\s*=\s*({NUMBER})\s*Ry"),
    "ecutrho": re.compile(rf"charge density cutoff\s*=\s*({NUMBER})\s*Ry"),
    "volume": re.compile(rf"unit-cell volume\s*=\s*({NUMBER})"),
    "electrons": re.compile(rf"number of electrons\s*=\s*({NUMBER})"),
}
_KPOINTS = re.compile(r"number of k points=\s*(\d+)\s*(.*)")


@dataclass(frozen=True)
class PwHeader:
    ecutwfc: float | None = None  # Ry
    ecutrho: float | None = None  # Ry
    volume: float | None = None  # a.u.^3
    electrons: float | None = None
    species: tuple[tuple[str, int], ...] = ()  # (label, atoms), in alphabetical order
    n_kpoints: int | None = None
    # The rest of the k-points line: "Gaussian smearing, width (Ry)=  0.0100"; "" without a smearing.
    smearing: str = ""


def read_pw_header(path: Path) -> PwHeader | None:
    """The header of the pw.x output ``path``, None if it cannot be read; memoized on the file's
    (path, mtime, size), since the detection asks for the same outputs on every pass."""
    try:
        stat = path.stat()
        return _read(str(path), stat.st_mtime_ns, stat.st_size)
    except OSError:
        return None


@functools.lru_cache(maxsize=512)
def _read(path: str, _mtime_ns: int, _size: int) -> PwHeader:
    found: dict[str, float] = {}
    sites = SiteList()
    kpoints, smearing = None, ""
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if "tau(" in line:
                sites.feed(line)
            elif "number of k points" in line and (match := _KPOINTS.search(line)):
                kpoints, smearing = int(match[1]), " ".join(match[2].split())
                break
            elif "iteration #" in line:  # never past the header
                break
            elif "=" in line:
                for name, pattern in _VALUES.items():
                    if name not in found and (match := pattern.search(line)):
                        found[name] = number(match[1])
    return PwHeader(
        **found, species=tuple(sorted(sites.species.items())), n_kpoints=kpoints, smearing=smearing
    )
