"""Converting a ready pw.x input, the same structure written another way (spec 144), and a CIF into a
pw.x input (spec 145). Qt-free.

- ``source``: the input read once, and why it cannot be converted.
- ``cif``: the CIF read once, one atom per site, and what that loses.
- ``cif_input``: the input written from it, ``???`` in what is left to fill.
- ``units``: the cell and the positions in other units.
- ``check``: the converted text read back and compared, by the app and by ASE.
- ``save``: the new file beside the source.

The ``ibrav`` conversion is spec 108's (``calc_create/ibrav``). A window asks for a ``Preview``
(``preview_units``, ``preview_ibrav``, ``preview_cif``) on every change and hands the last one to ``save``, which checks
the text again before writing it. A preview never raises: what is wrong is its ``problem``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path

from ....i18n import _
from ...qe.lattice import Crystal
from ...qe.pairing import IBRAV_COPY, UNITS_COPY
from ..ibrav import DEFAULT_SYMPREC, IbravConversionError, convert_to_ibrav, report_lines
from ..ibrav.symmetry import symprec_problem
from ..preview import changed_lines
from .check import check_ibrav, check_units
from .cif import CifSource, read_cif
from .cif_input import check_cif, input_prefix, input_text, primitive
from .save import free_path, write_converted
from .source import NOT_PW, ConvertError, Source, read_source
from .units import CELL_UNITS, POSITION_UNITS, convert_units

__all__ = [
    "CELL_UNITS",
    "DEFAULT_SYMPREC",
    "NOT_PW",
    "POSITION_UNITS",
    "CifSource",
    "ConvertError",
    "Preview",
    "Source",
    "preview_cif",
    "preview_ibrav",
    "preview_units",
    "read_cif",
    "read_source",
    "save",
]


@dataclass(frozen=True)
class Preview:
    """What a conversion would write. With a ``problem`` the text is the source's."""

    source: Source | CifSource
    suffix: str  # of the new file's name: ``scf-<suffix>.in``; "" from a CIF
    text: str = field(repr=False)
    changed: tuple[int, ...] = ()  # the lines (0-based) that are not the source's
    report: tuple[tuple[str, str], ...] = ()
    notes: tuple[str, ...] = ()
    target: str = ""  # the name the file would get now
    problem: str = ""
    # Raises ``ConvertError`` when a text is not the structure of the source.
    check: Callable[[str], object] | None = field(default=None, repr=False)

    @property
    def can_save(self) -> bool:
        return not self.problem and self.text != self.source.text


def _refused(
    source: Source | CifSource, suffix: str, problem: str, notes: tuple[str, ...] = ()
) -> Preview:
    return Preview(source, suffix, source.text, notes=notes, problem=problem)


def _ready(
    source: Source | CifSource,
    suffix: str,
    text: str,
    check: Callable[[str], object],
    report: list[tuple[str, str]],
    notes: tuple[str, ...],
) -> Preview:
    return Preview(
        source,
        suffix,
        text,
        tuple(changed_lines(source.text, text)),
        tuple(report),
        notes,
        free_path(source.output(suffix)).name,
        check=check,
    )


def preview_units(source: Source, cell_unit: str, position_unit: str) -> Preview:
    """``source`` with its cell and positions in other units (R2). Workers only."""
    try:
        converted = convert_units(source, cell_unit, position_unit)
        if converted.text == source.text:
            return Preview(source, UNITS_COPY, source.text)
        check = partial(check_units, source.text)
        by_ase = check(converted.text)
    except ConvertError as exc:
        return _refused(source, UNITS_COPY, str(exc))
    if by_ase:
        reading = _("Lain e ASE leem a mesma estrutura")
    elif source.ibrav != 0:
        reading = _("o Lain lê a mesma estrutura")
    else:
        reading = _("o Lain lê a mesma estrutura (o ASE não consegue ler este input)")
    report = [(_("Verificação"), reading)]
    return _ready(source, UNITS_COPY, converted.text, check, report, converted.notes)


def preview_ibrav(source: Source, symprec: float = DEFAULT_SYMPREC) -> Preview:
    """``source`` (``ibrav = 0``) with the ``ibrav`` of its lattice, on its primitive cell (R3).
    Workers only."""
    problem = source.problem or symprec_problem(symprec, _("A tolerância de simetria"))
    if problem:
        return _refused(source, IBRAV_COPY, problem)
    try:
        conversion = convert_to_ibrav(source.text, symprec)
    except IbravConversionError as exc:
        return _refused(source, IBRAV_COPY, str(exc))
    check = partial(check_ibrav, source.text, symprec=symprec)
    report = report_lines(conversion)
    return _ready(source, IBRAV_COPY, conversion.text, check, report, conversion.notes)


def preview_cif(
    source: CifSource, primitive_cell: bool = False, pseudo_dir: str | None = None
) -> Preview:
    """The input of the CIF ``source``, on its cell or on a primitive one (spec 145). Workers only."""
    if source.problem or source.cell is None or source.frac is None:
        return _refused(source, "", source.problem)
    crystal = Crystal(source.cell, source.symbols, source.frac)
    try:
        if primitive_cell:
            crystal = primitive(crystal)
        text = input_text(crystal, input_prefix(source.path.stem), pseudo_dir)
        check_cif(crystal, text)
    except ConvertError as exc:
        return _refused(source, "", str(exc), source.warnings)
    report = [
        (_("Átomos no input"), str(len(crystal.labels))),
        (_("Verificação"), _("o Lain lê a mesma estrutura")),
    ]
    check = partial(check_cif, crystal)
    preview = _ready(source, "", text, check, report, source.warnings)
    return replace(preview, changed=())  # a new file: no line of it "changed"


def save(preview: Preview) -> Path:
    """Write ``preview`` beside its source and return where it went. The text is checked once more
    (R4): nothing is written when it is not the same structure, nor when the source changed on the disk
    since it was read. Raises ``ConvertError`` and ``OSError``. Workers only."""
    if preview.problem or preview.check is None:
        raise ConvertError(preview.problem or _("Nada a converter"))
    preview.check(preview.text)
    return write_converted(preview.source, preview.source.output(preview.suffix), preview.text)
