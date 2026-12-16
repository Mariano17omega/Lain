"""An ``ibrav = 0`` pw.x input converted to the ``ibrav`` of its lattice, on its primitive cell
(spec 108): a port of the user's ``ibrav0_para_ibrav.py`` over the app's own ``latgen``
(``qe/lattice.py:cell_vectors``), structure reader (``crystal_from_editor``) and ``InputEditor``.
Thermo_pw runs faster with ``ibrav ≠ 0`` (spec 109 calls this before anything else). Qt-free.

The steps, each in its module:

1. ``symmetry``: spglib finds the space group within ``symprec``; the crystal system and the
   centring pick the ``ibrav`` and the standardized cell gives ``celldm``; spglib's primitive cell is
   the new structure (``n`` lattice points fewer atoms).
2. ``transform``: the integer change of basis ``M`` from spglib's primitive vectors to QE's
   (``cell_vectors(ibrav, celldm)``), the rotation between the two frames (for k-point lists and
   partial ``if_pos``), the mapping of every atom and the k mesh with the same density. ``frame``
   then refuses an electric field the new axes or origin would misplace.
3. ``rewrite``: the new text, the rest of the input as written.
4. ``transform.verify``: the text read back must be the original structure (a rotation and a
   translation apart), or nothing is returned. The check is never switched off.

``convert_to_ibrav`` raises only ``IbravConversionError`` (a translated sentence) and is cached on its
arguments: the window plans on every edit.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass

import numpy as np

from ....i18n import _, ngettext
from ...qe.input_edit import InputEditor
from ...qe.lattice import BOHR_ANGSTROM, StructureError, cell_vectors, position_flags
from ..kpath import KMesh
from .frame import check_frame
from .rewrite import (
    SystemValues,
    finish,
    kpoints_card,
    position_rows,
    refuse_unsupported,
    rewrite_system,
)
from .symmetry import (
    CELLDM_INDEX,
    DEFAULT_SYMPREC,
    LATTICE_NAMES,
    MAX_SYMPREC,
    IbravConversionError,
    ToleranceGroup,
    bravais,
    dataset,
    primitive,
    read_structure,
    scan,
    symprec_text,
    tolerance_note,
    tolerance_scan,
)
from .transform import (
    allowed_deviation,
    integer_matrix,
    map_atoms,
    rotation,
    transfer_flags,
    verify,
)

__all__ = [
    "DEFAULT_SYMPREC",
    "MAX_SYMPREC",
    "IbravConversion",
    "IbravConversionError",
    "ToleranceGroup",
    "convert_to_ibrav",
    "report_lines",
    "tolerance_scan",
]

TWO_PI = 2.0 * math.pi


@dataclass(frozen=True)
class IbravConversion:
    """What the conversion gives (R1.1); shared by the cache, so only immutable values."""

    text: str  # the new input
    ibrav: int
    space_group: str  # "C2/m"
    space_group_number: int
    celldm: tuple[float, ...]  # six values, celldm(1) in Bohr, 0.0 where the ibrav reads none
    nat_before: int
    nat_after: int
    lattice_points: int  # n: the original cell holds n primitive cells
    max_deviation: float  # Å, from the check of the text read back
    kmesh_before: KMesh | None  # the automatic meshes; None for another card
    kmesh_after: KMesh | None
    tolerance_groups: tuple[ToleranceGroup, ...]  # R4
    notes: tuple[str, ...]  # translated
    symprec: float  # Å


def _celldm(values: list[float]) -> tuple[float, ...]:
    """Six celldm with celldm(1) in Bohr, from ``bravais`` (celldm(1) in Å)."""
    six = [*values, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0][:6]
    six[0] = values[0] / BOHR_ANGSTROM
    return tuple(float(v) for v in six)


def _qe_cell(ibrav: int, celldm: tuple[float, ...]) -> np.ndarray:
    """QE's primitive vectors (rows, Å): the app's one ``latgen``."""
    try:
        return cell_vectors(ibrav, celldm) * BOHR_ANGSTROM
    except StructureError as exc:
        raise IbravConversionError(str(exc)) from exc


def _convert(text: str, symprec: float, kmesh: KMesh | None) -> IbravConversion:
    if not 0.0 < symprec <= MAX_SYMPREC:  # false for nan too; spglib must not see these
        raise IbravConversionError(
            _(
                "a tolerância de simetria (symprec) deve ser maior que 0 e no máximo {max} Å: {symprec}"
            ).format(max=symprec_text(MAX_SYMPREC), symprec=symprec_text(symprec))
        )
    editor = InputEditor.from_text(text)
    refuse_unsupported(editor)
    structure = read_structure(editor)
    found = dataset(structure, symprec)
    group, number = str(found.international), int(found.number)
    ibrav, celldm_a = bravais(found)
    lattice, frac, types = primitive(structure, symprec)
    nat = len(structure.labels)
    n = nat // len(types)
    if n * len(types) != nat:
        raise IbravConversionError(_("nº de átomos da primitiva não divide nat"))
    celldm = _celldm(celldm_a)
    qe = _qe_cell(ibrav, celldm)

    # The new structure in QE's primitive vectors, species in the order of ATOMIC_SPECIES.
    matrix = integer_matrix(lattice, qe)
    new_frac = (frac @ np.linalg.inv(matrix)) % 1.0
    new_frac[np.abs(new_frac - 1) < 1e-10] = 0.0
    labels = [structure.species[t] for t in types]
    order = sorted(range(len(labels)), key=lambda i: structure.species.index(labels[i]))
    new_frac, labels = new_frac[order], [labels[i] for i in order]
    turn = rotation(found, matrix, lattice, qe, structure.cell)
    __, mapping = map_atoms(
        structure.cell, structure.frac, structure.labels, turn, qe, new_frac, labels
    )
    flags = transfer_flags(position_flags(editor), mapping, turn, len(labels))
    frame_notes = check_frame(
        editor, structure, turn, qe, new_frac, labels, mapping, allowed_deviation(symprec)
    )

    notes = [
        _(
            "ibrav = 0 convertido para ibrav = {ibrav}, {lattice}: grupo {group} ({number}), "
            "{before} → {after} átomos"
        ).format(
            ibrav=ibrav,
            lattice=LATTICE_NAMES[ibrav],
            group=group,
            number=number,
            before=nat,
            after=len(labels),
        )
    ]
    values = SystemValues(ibrav, celldm, celldm_a[0], group, number, symprec, nat, len(labels), n)
    notes += frame_notes
    notes += rewrite_system(editor, values)
    kpoints = kpoints_card(editor, structure, qe, celldm_a[0], turn, n, kmesh)
    if kpoints is not None:
        notes += kpoints.notes
    if editor.card("ADDITIONAL_K_POINTS") is not None:
        notes.append(_("ADDITIONAL_K_POINTS copiado sem conversão: revise"))
    new_text = finish(editor, position_rows(labels, new_frac, flags), kpoints)
    deviation = verify(new_text, structure, turn, qe, ibrav, n, symprec)

    groups = scan(structure)
    note = tolerance_note(structure, symprec, group, groups)
    if note is not None:
        notes.append(note)
    mesh = kpoints.mesh if kpoints is not None else None
    return IbravConversion(
        text=new_text,
        ibrav=ibrav,
        space_group=group,
        space_group_number=number,
        celldm=celldm,
        nat_before=nat,
        nat_after=len(labels),
        lattice_points=n,
        max_deviation=deviation,
        kmesh_before=mesh.before if mesh is not None else None,
        kmesh_after=mesh.after if mesh is not None else None,
        tolerance_groups=groups,
        notes=tuple(notes),
        symprec=symprec,
    )


@functools.lru_cache(maxsize=16)  # the window plans on every edit; the text rarely changes
def convert_to_ibrav(
    text: str, symprec: float = DEFAULT_SYMPREC, kmesh: KMesh | None = None
) -> IbravConversion:
    """The pw.x input ``text`` (``ibrav = 0``) with the ``ibrav`` of its lattice, on its primitive
    cell; ``symprec`` is spglib's tolerance (Å, above 0 and at most ``MAX_SYMPREC``) and ``kmesh``
    forces the automatic mesh. Raises ``IbravConversionError`` only."""
    try:
        return _convert(text, symprec, kmesh)
    except IbravConversionError:
        raise
    except Exception as exc:  # noqa: BLE001 - the contract is one exception (R1.1)
        raise IbravConversionError(
            _("Não foi possível converter o input: {exc}").format(exc=exc)
        ) from exc


def _kpoints_line(conversion: IbravConversion, volume: float) -> str:
    """The K_POINTS row of the report: both meshes and their densities, or the card's option."""
    after, before = conversion.kmesh_after, conversion.kmesh_before
    if after is None:
        card = InputEditor.from_text(conversion.text).card("K_POINTS")
        if card is None:
            return _("ausente")
        return card.option or "tpiba"
    density = math.prod(after.n) * volume / TWO_PI**3
    new = " ".join(str(v) for v in after.n)
    if before is None:
        return _("{new} (densidade {density} pontos/Å⁻³)").format(new=new, density=f"{density:.1f}")
    old_density = math.prod(before.n) * volume * conversion.lattice_points / TWO_PI**3
    return _("{old} → {new} (densidade {old_density} → {density} pontos/Å⁻³)").format(
        old=" ".join(str(v) for v in before.n),
        new=new,
        old_density=f"{old_density:.1f}",
        density=f"{density:.1f}",
    )


def report_lines(conversion: IbravConversion) -> list[tuple[str, str]]:
    """The facts for ``geracao.md`` (spec 109): ``(label, value)``, numbers with a decimal point."""
    c = conversion
    volume = abs(float(np.linalg.det(_qe_cell(c.ibrav, c.celldm))))  # Å³ of the new cell
    celldm = ", ".join(f"({i}) {c.celldm[i - 1]:.10f}" for i in CELLDM_INDEX[c.ibrav])
    atoms = ngettext(
        "{before} → {after} ({n} ponto de rede)",
        "{before} → {after} ({n} pontos de rede)",
        c.lattice_points,
    ).format(before=c.nat_before, after=c.nat_after, n=c.lattice_points)
    return [
        (
            _("Grupo espacial"),
            f"{c.space_group} ({c.space_group_number}), symprec {symprec_text(c.symprec)} Å",
        ),
        (_("Rede (ibrav)"), f"{c.ibrav}: {LATTICE_NAMES[c.ibrav]}"),
        ("celldm", celldm),
        (_("Átomos"), atoms),
        (_("Volume por átomo"), f"{volume / c.nat_after:.6f} Å³"),
        (_("Desvio máximo"), f"{c.max_deviation:.2e} Å"),
        ("K_POINTS", _kpoints_line(c, volume)),
    ]
