"""The gap edges near E_F from a bands or a PDOS folder (spec 112 R2): where the windows start.

The windows of ``windows.py`` start from two energies, the top of the occupied states and the bottom of
the empty ones. The SCF's output often gives only E_F (smearing, or an odd number of electrons as in the
user's slab: E_F = -0.533 eV sits in a flat band, the conduction band starts at 0.966 eV), so the bands
folder gives them instead, by the rule of the user's ``plot_wannier_pure.py``:

1. The energy ranges of the bands are joined into blocks: two ranges closer than ``GAP_MIN`` (0.1 eV)
   belong to the same block.
2. The lower edge is the top of the last block that starts at or below E_F (the block holding E_F, or
   the one under the gap E_F sits in); the upper edge is the bottom of the next block.
3. With no block above, there is no gap near E_F: both edges are E_F, with a warning.
4. A lower edge more than ``MU_BELOW`` above E_F (E_F inside a wide block, a metal) would start the
   range of μ above E_F, so BoltzWann would never scan μ = E_F: both edges are E_F, with a warning.

A PDOS folder gives the same from the regions of its total DOS without states.
"""

from __future__ import annotations

from collections.abc import Iterable

from ....i18n import _
from ...qe.projwfc import EmptyRegion
from .windows import MU_BELOW, Edges

__all__ = [
    "FERMI_IN_BAND",
    "GAP_MIN",
    "NO_GAP_BANDS",
    "NO_GAP_PDOS",
    "blocks",
    "edges_from_bands",
    "edges_from_pdos",
]

# eV: a smaller gap between two bands joins them (the ``GAP_MIN`` of plot_wannier_pure.py).
GAP_MIN = 0.1
NO_GAP_BANDS = _("Sem gap perto do E_F nas bandas: janelas a partir do E_F")
NO_GAP_PDOS = _("Sem região sem estados perto do E_F na PDOS: janelas a partir do E_F")
FERMI_IN_BAND = _(
    "O E_F está dentro de uma banda larga (metal): μ e as janelas saem do E_F, não da borda da banda"
)


def blocks(
    ranges: Iterable[tuple[float, float]], gap_min: float = GAP_MIN
) -> list[tuple[float, float]]:
    """The ``(bottom, top)`` of each block of bands, from the bottom up."""
    joined: list[tuple[float, float]] = []
    for low, high in sorted(ranges):
        if joined and low - joined[-1][1] < gap_min:
            joined[-1] = (joined[-1][0], max(joined[-1][1], high))
        else:
            joined.append((low, high))
    return joined


def _reaches(edges: Edges, fermi: float) -> bool:
    """Whether the range of μ the edges give (from ``low - MU_BELOW`` up) still holds ``fermi``."""
    return edges.low - fermi <= MU_BELOW


def edges_from_bands(
    ranges: Iterable[tuple[float, float]], fermi: float, gap_min: float = GAP_MIN
) -> tuple[Edges, str | None]:
    """The edges around ``fermi`` and the warning when there is no gap above it."""
    found = blocks(ranges, gap_min)
    under = [block for block in found if block[0] <= fermi]
    above = [block for block in found if block[0] > fermi]
    if not above:
        return Edges(fermi, fermi), NO_GAP_BANDS
    if not under:  # E_F below every band read: only the upper edge is known
        return Edges(fermi, above[0][0], "E_F", "CBM(bands)"), None
    edges = Edges(under[-1][1], above[0][0], "VBM(bands)", "CBM(bands)")
    if not _reaches(edges, fermi):
        return Edges(fermi, fermi), FERMI_IN_BAND
    return edges, None


def edges_from_pdos(
    regions: Iterable[EmptyRegion], fermi: float, gap_min: float = GAP_MIN
) -> tuple[Edges, str | None]:
    """The edges of the region without states that holds ``fermi``, or of the first one above it
    (regions narrower than ``gap_min`` do not count)."""
    wide = (region for region in regions if region.width >= gap_min)
    region = next((region for region in wide if region.high > fermi), None)
    if region is None:
        return Edges(fermi, fermi), NO_GAP_PDOS
    edges = Edges(region.low, region.high, "VBM(PDOS)", "CBM(PDOS)")
    if not _reaches(edges, fermi):
        return Edges(fermi, fermi), FERMI_IN_BAND
    return edges, None
