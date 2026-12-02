"""The space group of an ``ibrav = 0`` input, the ``ibrav`` and ``celldm`` of its lattice, and its
primitive cell (spec 108 R2.2, R4).

spglib finds the space group within ``symprec`` (a distance in Å: two atoms closer than it count as
the same site) and gives two cells built from it:

- the *standardized conventional* cell (``std_lattice``), in the setting of the International Tables:
  its lengths and angles are what QE's ``celldm`` describe, and its centring letter (P, C, A, F, I, R)
  together with the crystal system picks the ``ibrav``;
- the *primitive* cell (``standardize_cell(to_primitive=True)``), one lattice point only: a centred
  input (38 atoms in a C-centred cell) becomes the smaller cell QE builds for a centred ``ibrav``
  (19 atoms). Both are *idealized*: lengths, angles and positions are made exactly symmetric, which is
  why the converted structure differs from the input by up to ``symprec``.

``bravais`` is the table of the user's script (``ibrav0_para_ibrav.py``, ``bravais``), the choice of
``ibrav`` this port keeps: cubic P/F/I → 1/2/3, hexagonal and trigonal P → 4, trigonal R → 5,
tetragonal P/I → 6/7, orthorhombic P/C/A/F/I → 8/9/91/10/11, monoclinic P/C (unique axis b) →
-12/-13, triclinic → 14.

Whether the group depends on the tolerance is a fact of the structure, so ``scan`` repeats the search
over a range of ``symprec`` (the script's ``--scan``) and ``tolerance_note`` warns when a tenth of the
tolerance used finds another group: a structure that is not quite relaxed.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass
from typing import Any

import numpy as np

from ....i18n import _
from ...qe.input_edit import InputEditor
from ...qe.lattice import StructureError, crystal_from_editor

__all__ = [
    "CELLDM_INDEX",
    "DEFAULT_SYMPREC",
    "LATTICE_NAMES",
    "MAX_SYMPREC",
    "SCAN_SYMPRECS",
    "IbravConversionError",
    "Structure",
    "ToleranceGroup",
    "bravais",
    "dataset",
    "primitive",
    "read_structure",
    "scan",
    "symprec_problem",
    "symprec_text",
    "tolerance_note",
    "tolerance_scan",
]

DEFAULT_SYMPREC = 1e-3  # Å: the script's, and the rest of "Criar cálculo" (types/pools.py)
SCAN_SYMPRECS = (1e-5, 1e-4, 1e-3, 1e-2, 1e-1)
# Å: the largest tolerance a conversion takes, the top of the scan. spglib 2.8 kills the process
# (segfault) with a negative or nan tolerance and with some above 1 Å, and takes seconds with 0.
MAX_SYMPREC = SCAN_SYMPRECS[-1]
# The celldm(i) each written ibrav needs (1-based, as in QE's documentation).
CELLDM_INDEX: dict[int, tuple[int, ...]] = {
    1: (1,),
    2: (1,),
    3: (1,),
    4: (1, 3),
    5: (1, 4),
    6: (1, 3),
    7: (1, 3),
    8: (1, 2, 3),
    9: (1, 2, 3),
    91: (1, 2, 3),
    10: (1, 2, 3),
    11: (1, 2, 3),
    -12: (1, 2, 3, 5),
    -13: (1, 2, 3, 5),
    14: (1, 2, 3, 4, 5, 6),
}
LATTICE_NAMES: dict[int, str] = {
    1: _("cúbica simples"),
    2: _("cúbica de face centrada"),
    3: _("cúbica de corpo centrado"),
    4: _("hexagonal"),
    5: _("trigonal R (eixo 3 ao longo de z)"),
    6: _("tetragonal simples"),
    7: _("tetragonal de corpo centrado"),
    8: _("ortorrômbica simples"),
    9: _("ortorrômbica base-centrada (C)"),
    91: _("ortorrômbica base-centrada (A)"),
    10: _("ortorrômbica de face centrada"),
    11: _("ortorrômbica de corpo centrado"),
    -12: _("monoclínica simples (eixo único b)"),
    -13: _("monoclínica base-centrada (eixo único b)"),
    14: _("triclínica"),
}
_ORTHORHOMBIC = {"P": 8, "C": 9, "A": 91, "F": 10, "I": 11}
_TETRAGONAL = {"P": 6, "I": 7}
_CUBIC = {"P": 1, "F": 2, "I": 3}
_MONOCLINIC = {"P": -12, "C": -13}


class IbravConversionError(Exception):
    """Why an input cannot be converted, as a translated sentence."""


@dataclass(frozen=True)
class Structure:
    """The crystal of the input as spglib takes it."""

    cell: np.ndarray  # (3, 3) rows a1 a2 a3 in Å
    frac: np.ndarray  # (n, 3) fractional coordinates in [0, 1)
    labels: tuple[str, ...]  # the ATOMIC_POSITIONS label of each atom
    species: tuple[str, ...]  # the labels of ATOMIC_SPECIES, in its order
    alat: float  # Å: pw.x's lattice parameter (the unit of tpiba k-points)

    @property
    def types(self) -> list[int]:
        """The index in ATOMIC_SPECIES of each atom: spglib's atom types, as in the script, so the
        primitive cell comes out in the same order."""
        return [self.species.index(label) for label in self.labels]

    def spglib_cell(self) -> tuple[list, list, list[int]]:
        return self.cell.tolist(), self.frac.tolist(), self.types


@dataclass(frozen=True)
class ToleranceGroup:
    """What spglib finds at one ``symprec``; None where it finds nothing."""

    symprec: float
    space_group: str | None
    number: int | None
    ibrav: int | None
    nat: int | None  # atoms of the primitive cell


def symprec_text(symprec: float) -> str:
    return f"{symprec:g}"


def symprec_problem(value: float, noun: str) -> str | None:
    """Why a tolerance typed by the user must not reach spglib (``noun``: "A tolerância de simetria"),
    or None when ``0 < value <= MAX_SYMPREC`` (spec 115)."""
    if 0.0 < value <= MAX_SYMPREC:  # false for nan too
        return None
    return _("{noun} deve ser maior que 0 e no máximo {max} Å").format(
        noun=noun, max=symprec_text(MAX_SYMPREC)
    )


def read_structure(editor: InputEditor) -> Structure:
    """The structure of the input through ``crystal_from_editor``, the one reader of the app."""
    try:
        crystal = crystal_from_editor(editor)
    except StructureError as exc:
        raise IbravConversionError(str(exc)) from exc
    card = editor.card("ATOMIC_SPECIES")
    species = tuple(line.split()[0] for line in card.lines if line.split()) if card else ()
    if not species:
        raise IbravConversionError(_("cartão ATOMIC_SPECIES ausente"))
    for label in crystal.labels:
        if label not in species:
            raise IbravConversionError(
                _("espécie {label} não está em ATOMIC_SPECIES").format(label=label)
            )
    frac = np.asarray(crystal.frac, float) % 1.0
    return Structure(np.asarray(crystal.cell, float), frac, crystal.labels, species, crystal.alat)


def _spglib_call(function: str, structure: Structure, symprec: float, **options: Any) -> Any:
    import spglib

    try:
        with warnings.catch_warnings():  # 2.x warns about its error handling at every call
            warnings.simplefilter("ignore", DeprecationWarning)
            found = getattr(spglib, function)(structure.spglib_cell(), symprec=symprec, **options)
    except spglib.SpglibError as exc:
        raise IbravConversionError(_("spglib falhou: {exc}").format(exc=exc)) from exc
    if found is None:  # the old error handling: None and a message
        raise IbravConversionError(
            _("spglib não encontrou a simetria da estrutura (symprec {symprec} Å)").format(
                symprec=symprec_text(symprec)
            )
        )
    return found


def dataset(structure: Structure, symprec: float) -> Any:
    """spglib's symmetry dataset: the group, its standardized cell and the rotation to it."""
    return _spglib_call("get_symmetry_dataset", structure, symprec)


def primitive(structure: Structure, symprec: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """spglib's idealized primitive cell: lattice (rows, Å), fractional positions, atom types."""
    lattice, frac, types = _spglib_call(
        "standardize_cell", structure, symprec, to_primitive=True, no_idealize=False
    )
    return np.asarray(lattice, float), np.asarray(frac, float), np.asarray(types, int)


def bravais(found: Any) -> tuple[int, list[float]]:
    """``(ibrav, celldm)`` from the standardized conventional cell: ``celldm(1)`` in Å (the caller
    takes it to Bohr), the others ratios and cosines, as many as the ibrav reads."""
    number, symbol = int(found.number), str(found.international)
    centring = symbol[0]
    std = np.asarray(found.std_lattice, float)
    a, b, c = np.linalg.norm(std, axis=1)
    cos_alpha = std[1] @ std[2] / (b * c)  # the angle between b and c
    cos_beta = std[0] @ std[2] / (a * c)
    cos_gamma = std[0] @ std[1] / (a * b)
    if number <= 2:  # triclinic: spglib's Niggli-reduced cell
        return 14, [a, b / a, c / a, cos_alpha, cos_beta, cos_gamma]
    if number <= 15:  # monoclinic: the standard setting has the unique axis b (alpha = gamma = 90)
        if abs(cos_alpha) > 1e-6 or abs(cos_gamma) > 1e-6:
            raise IbravConversionError(_("célula monoclínica padrão não tem eixo único b"))
        ibrav = _MONOCLINIC.get(centring)
        if ibrav is None:
            raise IbravConversionError(
                _("centragem monoclínica {centring} não suportada").format(centring=centring)
            )
        return ibrav, [a, b / a, c / a, 0.0, cos_beta, 0.0]
    table, celldm = None, [a]
    if number <= 74:
        table, celldm = _ORTHORHOMBIC, [a, b / a, c / a]
    elif number <= 142:
        table, celldm = _TETRAGONAL, [a, 0.0, c / a]
    elif number <= 167 and centring == "R":
        # spglib gives the hexagonal axes of the rhombohedral lattice (obverse setting); QE's ibrav 5
        # is the rhombohedral cell itself: a_r and the angle between its vectors.
        a_r = math.sqrt(3 * a**2 + c**2) / 3
        return 5, [a_r, 0.0, 0.0, (2 * c**2 - 3 * a**2) / (2 * c**2 + 6 * a**2)]
    elif number <= 194:  # hexagonal, and trigonal P on hexagonal axes
        return 4, [a, 0.0, c / a]
    else:
        table = _CUBIC
    ibrav = table.get(centring)
    if ibrav is None:
        raise IbravConversionError(
            _("centragem {centring} não suportada no grupo {group}").format(
                centring=centring, group=symbol
            )
        )
    return ibrav, celldm


def scan(structure: Structure) -> tuple[ToleranceGroup, ...]:
    """The group, ibrav and primitive size at each of ``SCAN_SYMPRECS`` (R4.1)."""
    out = []
    for symprec in SCAN_SYMPRECS:
        try:
            found = dataset(structure, symprec)
            nat = len(primitive(structure, symprec)[2])
        except IbravConversionError:
            out.append(ToleranceGroup(symprec, None, None, None, None))
            continue
        try:
            ibrav: int | None = bravais(found)[0]
        except IbravConversionError:
            ibrav = None
        out.append(ToleranceGroup(symprec, str(found.international), int(found.number), ibrav, nat))
    return tuple(out)


def tolerance_scan(text: str) -> tuple[ToleranceGroup, ...]:
    """``scan`` of the pw.x input ``text``. Raises ``IbravConversionError`` when its structure cannot
    be read."""
    return scan(read_structure(InputEditor.from_text(text)))


def tolerance_note(
    structure: Structure, symprec: float, group: str, groups: tuple[ToleranceGroup, ...]
) -> str | None:
    """The note of R4.2 when spglib finds another group at a tenth of ``symprec``: the symmetry then
    hangs on the tolerance, as in a structure that is not quite relaxed."""
    lower = symprec / 10
    known = next((g for g in groups if math.isclose(g.symprec, lower, rel_tol=1e-9)), None)
    if known is not None:
        lower_group = known.space_group
    else:
        try:
            lower_group = str(dataset(structure, lower).international)
        except IbravConversionError:
            lower_group = None
    if lower_group is None or lower_group == group:
        return None
    return _(
        "A simetria depende da tolerância: {lower_group} com symprec {lower} Å, {group} com "
        "{symprec} Å. Confira se a estrutura está relaxada"
    ).format(
        lower_group=lower_group,
        lower=symprec_text(lower),
        group=group,
        symprec=symprec_text(symprec),
    )
