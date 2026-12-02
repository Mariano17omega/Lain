"""The surface correction of the BoltzWann quantities by the volume of the bulk (spec 113 R2.4).

BoltzWann divides σ, σS and K by the volume of the cell it was given (``Cell volume`` in
``_boltzdos.dat``): for a slab, the supercell with its vacuum, so a surface looks like a material
diluted by the empty space. The correction counts only the volume the material fills, from the bulk:

    N          = atoms of the supercell whose element exists in the bulk (an adsorbate stays out)
    V_material = N · (V/atom of the bulk)
    factor     = V_supercell / V_material

and every quantity per volume (σ, σS, K, κ_e, PF) is multiplied by it (``TransportSet.scaled``); S and
ZT_e are ratios and do not change. The result is the material's own value in 3D SI units: the
"almost 3D" of the research project (§5.5 b, eqs. 34–36: ``C2D = h·C`` and back to 3D dividing by
the layer's thickness t). For a slab made of whole bulk layers the two agree: the script's
``c⊥ / t`` (supercell height over the bulk's d(001)) is the same 3.0181 as ``V_cell / (76 · V/atom)``
in the user's example, and this form needs neither the layer's thickness nor its direction.

An adsorbate atom of an element the bulk also has (an H on a hydroxylated surface) counts as
material: the bulk cannot tell them apart.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ...i18n import _
from ..qe.lattice import MIN_SURFACE_GAP, vacuum_gaps
from ..qe.wannier90.win import WinFile
from .bulk import BulkFacts
from .level_of_theory import element

__all__ = ["SurfaceFactor", "looks_like_surface", "surface_factor"]

SURFACE_DIRECTIONS = ("x", "y", "z")


@dataclass(frozen=True)
class SurfaceFactor:
    factor: float  # V_cell / V_material
    n_material: int  # atoms of the cell of elements the bulk has
    v_material: float  # Å³
    v_cell: float  # Å³
    adsorbate: int  # the other atoms


def surface_factor(cell: np.ndarray, labels: Sequence[str], bulk: BulkFacts) -> SurfaceFactor:
    """Raises ``ValueError`` when no atom of the cell is of an element of the bulk."""
    elements = bulk.elements
    n = sum(element(label) in elements for label in labels)
    if n == 0:
        raise ValueError(_("O bulk não tem as espécies da superfície"))
    v_cell = abs(float(np.linalg.det(np.asarray(cell, float))))
    v_material = n * bulk.v_atom
    return SurfaceFactor(v_cell / v_material, n, v_material, v_cell, len(labels) - n)


def looks_like_surface(win: WinFile) -> bool:
    """A slab: ``boltz_2d_dir`` names a direction, or the cell of the ``.win`` has a vacuum of at
    least ``MIN_SURFACE_GAP`` along an axis (the rule of the input checks, spec 104)."""
    if win.normal in SURFACE_DIRECTIONS:
        return True
    try:
        cell = win.cell()
        __, positions = win.atoms()
    except ValueError:
        return False
    if not len(positions):
        return False
    frac = positions @ np.linalg.inv(cell)
    return max(vacuum_gaps(cell, frac)) >= MIN_SURFACE_GAP
