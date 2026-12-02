"""The converted input as text, written by ``InputEditor`` over the SCF's own text (spec 108 R2.4,
R2.5, R2.7, R3): what no step touches stays byte for byte.

- ``refuse_unsupported``: what the conversion cannot carry, refused before any work. Cards that list
  one row per atom (``CONSTRAINTS``, ``ATOMIC_FORCES``…) and ``HUBBARD`` ``V`` terms name atoms by
  their order, which the primitive cell changes; ``space_group`` describes the cell another way.
- ``rewrite_system``: in ``&SYSTEM`` the old cell (``ibrav``, ``celldm``, ``A``…, ``nat`` and the FFT
  grid ``nr*`` of the old cell) gives way to ``ibrav``, the ``celldm(i)`` it reads and ``nat``, at the
  top of the namelist. What is counted per cell is divided by its lattice points ``n``: the bands
  (``nbnd`` rounded up), ``tot_charge`` and ``tot_magnetization``.
- ``position_rows``: ``ATOMIC_POSITIONS crystal`` in QE's primitive vectors.
- ``kpoints_card``: the ``K_POINTS`` of the new cell.

The comments written into the input hold only symbols and numbers (``! C2/m (12), symprec 0.001 A``):
the input does not depend on the language of the window and stays ASCII. The name of the lattice goes
to the notes and the report, translated.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import numpy as np

from ....i18n import _
from ...qe.cell_card import CELL_KEYS
from ...qe.input_edit import InputEditor
from ...qe.lattice import Flags
from ...qe.pw_input import fortran_float, fortran_int
from ..kpath import KMesh
from .symmetry import CELLDM_INDEX, IbravConversionError, Structure, symprec_text
from .transform import MeshChange, convert_kpoints, mesh_change, split_comment

__all__ = [
    "KPointsCard",
    "SystemValues",
    "finish",
    "kpoints_card",
    "position_rows",
    "refuse_unsupported",
    "rewrite_system",
]

PER_ATOM_CARDS = ("CONSTRAINTS", "ATOMIC_VELOCITIES", "ATOMIC_FORCES", "OCCUPATIONS")
FFT_KEYS = ("nr1", "nr2", "nr3", "nr1s", "nr2s", "nr3s")
LIST_OPTIONS = ("tpiba", "crystal", "tpiba_b", "crystal_b")
_CELLDM = re.compile(r"celldm\(\d\)")


def refuse_unsupported(editor: InputEditor) -> None:
    """Raise for an input the conversion cannot carry (R2.7)."""
    ibrav = fortran_int(editor.get("system", "ibrav"))
    if ibrav is not None and ibrav != 0:
        raise IbravConversionError(_("O input já usa ibrav = {ibrav}").format(ibrav=ibrav))
    if editor.get("system", "space_group") is not None:
        raise IbravConversionError(_("input com space_group não é suportado"))
    for name in PER_ATOM_CARDS:
        if editor.card(name) is not None:
            raise IbravConversionError(
                _("cartão {name} depende da ordem/número dos átomos: converta à mão").format(
                    name=name
                )
            )
    hubbard = editor.card("HUBBARD")
    if hubbard is not None and any(line.split()[:1] == ["V"] for line in hubbard.lines):
        raise IbravConversionError(_("HUBBARD com termos V (índices de átomos): converta à mão"))


@dataclass(frozen=True)
class SystemValues:
    ibrav: int
    celldm: tuple[float, ...]  # six values, celldm(1) in Bohr
    a: float  # celldm(1) in Å, for its comment
    space_group: str
    number: int
    symprec: float
    nat_before: int
    nat_after: int
    lattice_points: int


def _celldm_comment(index: int, ibrav: int, a: float) -> str:
    if index == 1:
        return f"   ! a = {a:.10f} A"
    if index == 4:
        return "   ! cos(bc)" if ibrav == 14 else "   ! cos(alpha)"
    return {2: "   ! b/a", 3: "   ! c/a", 5: "   ! cos(ac)", 6: "   ! cos(ab)"}[index]


def _scale(editor: InputEditor, n: int) -> list[str]:
    """Divide by the lattice points what is counted per cell, each change with its note."""
    notes = []
    for key in ("nbnd", "tot_charge", "tot_magnetization"):
        written = editor.get("system", key)
        if written is None:
            continue
        value = fortran_float(written)
        if value is None:
            raise IbravConversionError(
                _("{key} ilegível: {value}").format(key=key, value=written.strip())
            )
        if key == "nbnd":
            bands = math.ceil(value / n)
            editor.set("system", key, str(bands))
            notes.append(
                _("nbnd {old} → {new} (÷ {n}); confira se há bandas vazias suficientes").format(
                    old=written.strip(), new=bands, n=n
                )
            )
            continue
        scaled = value / n
        editor.set("system", key, f"{scaled:.10g}")
        notes.append(
            _("{key} {old} → {new} (÷ {n}, por célula primitiva)").format(
                key=key, old=written.strip(), new=f"{scaled:g}", n=n
            )
        )
    return notes


def rewrite_system(editor: InputEditor, values: SystemValues) -> list[str]:
    """The new ``&SYSTEM`` (R2.4, R2.5); returns its notes."""
    notes = []
    for key in editor.keys("system"):
        if key in ("ibrav", "nat") or key in CELL_KEYS or _CELLDM.fullmatch(key):
            editor.remove("system", key)
        elif key in FFT_KEYS:
            editor.remove("system", key)
            notes.append(_("{key} removido (grade FFT da célula antiga)").format(key=key))
    n = values.lattice_points
    if n > 1:
        notes.extend(_scale(editor, n))
    header = f"{values.space_group} ({values.number}), symprec {symprec_text(values.symprec)} A"
    entries = [("ibrav", str(values.ibrav), f"   ! {header}")]
    for i in CELLDM_INDEX[values.ibrav]:
        comment = _celldm_comment(i, values.ibrav, values.a)
        entries.append((f"celldm({i})", f"{values.celldm[i - 1]:.10f}", comment))
    count = f"   ! {values.nat_before}/{n}" if n > 1 else ""
    entries.append(("nat", str(values.nat_after), count))
    if not editor.prepend("system", [f"{k} = {v}{c}" for k, v, c in entries]):
        for key, value, __ in entries:  # a namelist on one line: no room for comments
            editor.set("system", key, value)
    return notes


def position_rows(
    labels: list[str], frac: np.ndarray, flags: tuple[Flags | None, ...]
) -> list[str]:
    """``ATOMIC_POSITIONS crystal`` rows in the script's format (16.10f), ``if_pos`` kept."""
    rows = []
    for label, xyz, flag in zip(labels, frac, flags, strict=True):
        row = f"{label:4s} {xyz[0]:16.10f} {xyz[1]:16.10f} {xyz[2]:16.10f}"
        if flag is not None:
            row += "  " + " ".join(str(v) for v in flag)
        rows.append(row)
    return rows


@dataclass(frozen=True)
class KPointsCard:
    option: str
    body: tuple[str, ...]
    mesh: MeshChange | None
    notes: tuple[str, ...]


def _mesh_text(n: tuple[int, ...]) -> str:
    return " ".join(str(v) for v in n)


def _spacing_text(spacing: tuple[float, ...]) -> str:
    return " ".join(f"{v:.4f}" for v in spacing)


def _mesh_notes(mesh: MeshChange) -> list[str]:
    notes = []
    before = mesh.before
    if before is not None and mesh.density_before is not None and mesh.spacing_before:
        facts = {
            "old": _mesh_text(before.n),
            "new": _mesh_text(mesh.after.n),
            "old_spacing": _spacing_text(mesh.spacing_before),
            "new_spacing": _spacing_text(mesh.spacing_after),
            "old_density": f"{mesh.density_before:.1f}",
            "new_density": f"{mesh.density_after:.1f}",
        }
        if mesh.raised:
            notes.append(
                _(
                    "K_POINTS automatic {old} → {new}: a proporção daria {plain}, que perde mais de "
                    "5 % da densidade (espaçamento {old_spacing} → {new_spacing} Å⁻¹; densidade "
                    "{old_density} → {new_density} pontos/Å⁻³)"
                ).format(plain=_mesh_text(mesh.proportional), **facts)
            )
        elif not mesh.forced and not mesh.kept:
            notes.append(
                _(
                    "K_POINTS automatic {old} → {new}: a densidade cai de {old_density} para "
                    "{new_density} pontos/Å⁻³ (os eixos com 1 ponto continuam com 1)"
                ).format(**facts)
            )
    if not mesh.forced and any(mesh.after.shift):
        notes.append(
            _(
                "malha de k deslocada (offset 1): confira se o deslocamento respeita a simetria da "
                "nova célula"
            )
        )
    return notes


def _list_card(
    editor: InputEditor, option: str, structure: Structure, qe: np.ndarray, alat: float, turn
) -> KPointsCard:
    card = editor.card("K_POINTS")
    rows = editor.card_rows("K_POINTS") or []
    lines = list(card.lines) if card is not None else []
    count = fortran_int(lines[0].split()[0]) if lines and lines[0].split() else None
    if count is None or count < 1 or len(lines) < count + 1:
        raise IbravConversionError(_("K_POINTS {option} incompleto").format(option=option))
    points, weights, comments = [], [], []
    for line, row in zip(lines[1 : count + 1], rows[1 : count + 1], strict=True):
        words = line.split()
        values = [fortran_float(word) for word in words[:3]]
        if len(values) < 3 or any(v is None for v in values):
            raise IbravConversionError(
                _("linha de K_POINTS ilegível: {row}").format(row=row.strip())
            )
        points.append([float(v) for v in values if v is not None])
        weights.append(words[3] if len(words) > 3 else "1")
        comments.append(split_comment(row)[1])
    new = convert_kpoints(np.array(points), option, structure.cell, structure.alat, qe, alat, turn)
    body = [str(count)]
    for k, weight, comment in zip(new, weights, comments, strict=True):
        line = f"{k[0]:14.10f} {k[1]:14.10f} {k[2]:14.10f} {weight}"
        body.append(f"{line}  {comment}" if comment else line)
    note = _(
        "K_POINTS {option}: mesmos k cartesianos, girados para o novo referencial; os nomes dos "
        "pontos de alta simetria podem mudar na célula primitiva"
    ).format(option=option)
    return KPointsCard(option, tuple(body), None, (note,))


def kpoints_card(
    editor: InputEditor,
    structure: Structure,
    qe: np.ndarray,
    alat: float,
    turn: np.ndarray,
    lattice_points: int,
    forced: KMesh | None,
) -> KPointsCard | None:
    """The ``K_POINTS`` of the new cell (R3); None when the input has none and none is forced.
    ``alat`` is the new ``celldm(1)`` in Å."""
    card = editor.card("K_POINTS")
    option = (card.option if card is not None else "") or ("tpiba" if card is not None else "")
    before = None
    if card is not None and option == "automatic":
        before = KMesh.parse(card.lines[0]) if card.lines else None
        if before is None or before.problems():
            raise IbravConversionError(_("K_POINTS automatic ilegível"))
    if forced is not None or before is not None:
        mesh = mesh_change(before, structure.cell, qe, turn, forced)
        return KPointsCard("automatic", tuple(mesh.after.card()[1]), mesh, tuple(_mesh_notes(mesh)))
    if card is None:
        return None
    if option == "gamma":
        notes = ()
        if lattice_points > 1:
            notes = (_("K_POINTS gamma numa célula menor equivale a uma malha mais grossa"),)
        return KPointsCard("gamma", (), None, notes)
    if option in LIST_OPTIONS:
        return _list_card(editor, option, structure, qe, alat, turn)
    raise IbravConversionError(
        _("K_POINTS {option} não é suportado (use automatic, gamma, tpiba, crystal ou *_b)").format(
            option=option
        )
    )


def finish(editor: InputEditor, positions: list[str], kpoints: KPointsCard | None) -> str:
    """The cards of the new cell, then the text; raises when an edit could not be made."""
    editor.remove_card("CELL_PARAMETERS")
    editor.replace_card("ATOMIC_POSITIONS", "crystal", positions)
    if kpoints is not None:
        editor.replace_card("K_POINTS", kpoints.option, list(kpoints.body))
    if editor.issues:
        raise IbravConversionError("; ".join(editor.issues))
    return editor.text()
