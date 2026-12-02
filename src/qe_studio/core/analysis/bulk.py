"""What the transport plots need of the bulk's structure (spec 113 R2.3).

Read from a pw.x input (the bulk's SCF, or the one thermo_pw reads): the cell and atoms
(``core/qe/lattice.py:crystal_from_editor``), the mass of each species (``ATOMIC_SPECIES``), the
volume per atom and the mean atomic mass (the Slack model, ``slack.py``; the surface correction,
``surface.py``) and the atoms of the primitive cell. The same facts describe the cell of a 2D layer
(``layer2d.py``, spec 123), whose fractional coordinates also give its vacuum.

The script counted the lattice points of a centred cell by trying the translations between atoms of
the first species (``plot_wannier_pure.py:220-231``); here spglib's primitive cell gives it, with
``symprec = 1e-3`` Å as in the ``ibrav`` conversion (spec 108, ``calc_create/ibrav/symmetry.py``):
19 atoms for the user's 38-atom C2/m illite, the number thermo_pw prints for its primitive cell.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ...i18n import _
from ..calc_create.ibrav.symmetry import IbravConversionError, Structure, primitive
from ..qe.input_edit import InputEditor
from ..qe.lattice import StructureError, crystal_from_editor
from ..qe.units import number
from .level_of_theory import element
from .slack import AMU, ANGSTROM

__all__ = ["SYMPREC", "BulkFacts"]

SYMPREC = 1e-3  # Å, spglib's tolerance for the primitive cell (spec 108's default)


@dataclass(frozen=True, eq=False)
class BulkFacts:
    cell: np.ndarray = field(repr=False)  # (3, 3) rows in Å
    labels: tuple[str, ...]  # the ATOMIC_POSITIONS label of each atom
    masses: dict[str, float]  # u, by ATOMIC_SPECIES label
    n_prim: int  # atoms of the primitive cell
    # (nat, 3) fractional coordinates, wrapped into [0, 1): the vacuum of a layer (spec 123).
    frac: np.ndarray | None = field(default=None, repr=False)

    @property
    def nat(self) -> int:
        return len(self.labels)

    @property
    def volume(self) -> float:
        """Å³."""
        return abs(float(np.linalg.det(self.cell)))

    @property
    def v_atom(self) -> float:
        """Å³ per atom."""
        return self.volume / self.nat

    @property
    def m_avg(self) -> float:
        """The mean atomic mass, u (``:236``)."""
        return sum(self.masses[label] for label in self.labels) / self.nat

    @property
    def density(self) -> float:
        """kg/m³, M̄ / (V/atom): thermo_pw's "Density of this solid" for the same cell (spec 122)."""
        return self.m_avg * AMU / (self.v_atom * ANGSTROM**3)

    @property
    def elements(self) -> frozenset[str]:
        """The elements of the bulk (``O1`` → ``O``)."""
        return frozenset(element(label) for label in self.labels)

    @classmethod
    def from_input(cls, text: str, *, layer: bool = False) -> BulkFacts:
        """Raises ``ValueError`` with the reason (the structure, a species without a mass, spglib).
        ``layer``: the messages name the 2D layer's structure (spec 123), not the bulk's."""
        editor = InputEditor.from_text(text)
        try:
            crystal = crystal_from_editor(editor)
        except StructureError as exc:
            message = (
                _("Estrutura da camada ilegível: {exc}")
                if layer
                else _("Estrutura do bulk ilegível: {exc}")
            )
            raise ValueError(message.format(exc=exc)) from exc
        masses = _masses(editor)
        for label in crystal.labels:
            if label not in masses:
                message = (
                    _("A espécie {label} da camada não está no ATOMIC_SPECIES")
                    if layer
                    else _("A espécie {label} do bulk não está no ATOMIC_SPECIES")
                )
                raise ValueError(message.format(label=label))
        frac = np.asarray(crystal.frac, float) % 1.0
        structure = Structure(
            np.asarray(crystal.cell, float), frac, crystal.labels, tuple(masses), crystal.alat
        )
        try:
            n_prim = len(primitive(structure, SYMPREC)[2])
        except IbravConversionError as exc:
            raise ValueError(str(exc)) from exc
        return cls(np.asarray(crystal.cell, float), crystal.labels, masses, n_prim, frac)


def _masses(editor: InputEditor) -> dict[str, float]:
    card = editor.card("ATOMIC_SPECIES")
    masses: dict[str, float] = {}
    for line in card.lines if card is not None else ():
        tokens = line.split()
        if len(tokens) < 2 or tokens[0].startswith(("!", "#")):
            continue
        try:
            masses[tokens[0]] = number(tokens[1])
        except ValueError:
            continue
    return masses
