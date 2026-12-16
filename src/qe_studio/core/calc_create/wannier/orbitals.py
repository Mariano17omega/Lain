"""The initial projections of the ``.win`` from the orbitals of the PDOS (spec 142): one line per species.

``count_wannier`` (``num_wann.py``) gives each projection file's share of the states in the outer window
and whether it reaches ``THRESHOLD``. Here they become Wannier90's projections, **by species**: a species
takes an orbital ``l`` when any of its atoms has it above the threshold (the union of its atoms), and two
``wfc`` of the same ``l`` (a semicore ``5s`` and a valence ``6s``) give one ``s``. Wannier90 puts
``Bi: p`` on every atom labelled ``Bi`` in ``atoms_cart``, so the functions of a row are ``2l + 1`` times
the atoms of that label in the structure, not in the PDOS.

``lines`` writes the rows as the ``projections`` block takes them (``Hg: s,d``), the species in the order
of ``atoms_cart`` and the orbitals as s, p, d, f; ``random`` goes before them (``seed.win.j2``), since
Wannier90 reads it only as the first line (``readwrite.F90``, ``get_projections``).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .num_wann import MULTIPLICITY, WannierCount
from .sources import PdosSource

__all__ = ["PdosProjections", "SpeciesOrbital", "has_spin_orbit", "species_projections"]

ORDER = tuple(MULTIPLICITY)  # s, p, d, f


@dataclass(frozen=True)
class SpeciesOrbital:
    species: str
    l: str  # noqa: E741  (s, p, d, f)
    fraction: float  # the largest share of the window among the species' atoms
    atoms: int  # of the species' label in the structure (``atoms_cart``)
    with_orbital: int  # atoms of the PDOS that have the orbital above the threshold
    in_pdos: int  # atoms of the species in the PDOS

    @property
    def functions(self) -> int:
        return MULTIPLICITY[self.l] * self.atoms

    @property
    def divergent(self) -> bool:
        """Some atoms of the species have the orbital above the threshold and others do not."""
        return self.with_orbital < self.in_pdos


@dataclass(frozen=True)
class PdosProjections:
    rows: tuple[SpeciesOrbital, ...]
    missing: tuple[str, ...] = ()  # species of the PDOS that are not among the structure's labels

    @property
    def functions(self) -> int:
        return sum(row.functions for row in self.rows)

    def lines(self) -> list[str]:
        """The lines of the ``projections`` block after ``random``: ``<species>: <l>,<l>``."""
        species = list(dict.fromkeys(row.species for row in self.rows))
        return [
            f"{name}: {','.join(row.l for row in self.rows if row.species == name)}"
            for name in species
        ]

    def divergent(self) -> list[SpeciesOrbital]:
        return [row for row in self.rows if row.divergent]


def has_spin_orbit(source: PdosSource) -> bool:
    """Whether the PDOS projects on spinors (``j``): its orbitals do not give these projections."""
    return any(series.j is not None for series in source.series)


def species_projections(count: WannierCount, labels: Sequence[str]) -> PdosProjections:
    """The rows of ``count`` by (species, ``l``), for a structure whose ``atoms_cart`` has ``labels``."""
    atoms_of: dict[str, set[int]] = {}
    above: dict[tuple[str, str], set[int]] = {}
    fraction: dict[tuple[str, str], float] = {}
    for row in count.rows:
        atoms_of.setdefault(row.species, set()).add(row.atom)
        key = (row.species, row.l)
        fraction[key] = max(fraction.get(key, 0.0), row.fraction)
        if row.counted:
            above.setdefault(key, set()).add(row.atom)
    known = list(dict.fromkeys(labels))
    order = {name: index for index, name in enumerate(known)}
    keys = sorted(
        above,
        key=lambda key: (order.get(key[0], len(order)), key[0], ORDER.index(key[1])),
    )
    rows = tuple(
        SpeciesOrbital(
            species,
            l,
            fraction[(species, l)],
            sum(1 for label in labels if label == species),
            len(above[(species, l)]),
            len(atoms_of[species]),
        )
        for species, l in keys  # noqa: E741
    )
    missing = tuple(dict.fromkeys(row.species for row in rows if row.species not in order))
    return PdosProjections(rows, missing)
