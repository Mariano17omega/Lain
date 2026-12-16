"""Constantes elásticas (thermo_pw) (spec 109): the input thermo_pw.x reads as pw.x's, its
``thermo_control`` and ``geracao.md``.

The input is the SCF, converted from ``ibrav = 0`` to the ``ibrav`` of its lattice on the primitive
cell (``ibrav``, spec 108: thermo_pw runs faster so). A conversion that fails or is turned off never
blocks: the input keeps the SCF's cell and a note says why. thermo_pw relaxes the ions in every
strain even from a ``calculation = 'scf'``, with ``nstep = 20``; only a ``'relax'`` input with its
``&IONS`` raises that (``thermo_pw:src/set_thermo_work_todo.f90``, ``initialize_relaxation``), which
the "Aumentar nstep" box writes. The manual asks for a ``forc_conv_thr`` below pw.x's, so that one
key has a field and an advice; it starts as the SCF has it. thermo_pw turns on the stress it needs.
"""

from __future__ import annotations

import dataclasses
from typing import Any, ClassVar

import numpy as np

from ....i18n import _
from ...qe.input_edit import RESTART_COMMENT, InputEditor
from ..edits import put_comment, put_mesh, put_number, put_string
from ..ibrav import (
    DEFAULT_SYMPREC,
    MAX_SYMPREC,
    IbravConversion,
    IbravConversionError,
    convert_to_ibrav,
    report_lines,
)
from ..kpath import KMesh
from ..render import render
from ..scf_info import ScfInfo
from ..surface.report import report_file
from .base import CalcType, FormField, PlannedFile, Work
from .fields import check_mesh, kmesh_field, scf_number
from .files import InputFile, pw_input
from .relax import DEFAULT_FORC_CONV_THR, DEFAULT_NSTEP

KEY = "thermo"  # the key of the pw.x input and the group of every field
CONTROL_KEY = "thermo_control"
CONTROL_NAME = "thermo_control"  # thermo_pw reads it by this name (src/thermo_readin.f90)
CONTROL_TEMPLATE = "qe/thermo/thermo_control.j2"
WHAT = "scf_elastic_constants"
THERMO_NSTEP = 20  # thermo_pw's, in place of the nstep = 1 pw.x leaves in an scf
# The ids of the fields.
CONVERT = "convert_ibrav"
SYMPREC = "symprec"
MESH = "kmesh"
MORE_STEPS = "more_steps"
NSTEP = "nstep"
FORCES = "forc_conv_thr"

SLOWER = _("O thermo_pw roda com ibrav = 0, mais devagar")
FAILED = _(
    "Não foi possível converter para ibrav ≠ 0: {reason}. O thermo_pw roda com ibrav = 0, mais devagar"
)
FORCES_ADVICE = _(
    "O thermo_pw relaxa os íons em cada deformação; o manual recomenda um forc_conv_thr menor que o "
    "padrão do pw.x (1.0D-3), por exemplo 1.0D-4"
)


def _exponent(value: float) -> str:
    """``0.0001`` → ``1.0d-4``: a threshold as QE's inputs write it."""
    return np.format_float_scientific(value, trim="0", exp_digits=1).replace("e", "d")


def _forces_default(scf: ScfInfo) -> float:
    """What holds today: the SCF's ``forc_conv_thr``, else pw.x's."""
    written = scf_number(scf, "control", FORCES)
    return written if written is not None else DEFAULT_FORC_CONV_THR


def _conversion_fields() -> list[FormField]:
    """The fields of an ``ibrav = 0`` SCF: the conversion, its tolerance and the mesh, which the
    conversion computes while the field is empty (``auto``)."""
    return [
        FormField(
            CONVERT,
            _("Converter para ibrav ≠ 0"),
            "bool",
            True,
            group=KEY,
            tooltip=_(
                "Reescreve o input com o ibrav da rede, na célula primitiva (menos átomos): o "
                "thermo_pw roda mais rápido assim"
            ),
        ),
        FormField(
            SYMPREC,
            _("Tolerância de simetria (symprec, Å)"),
            "float",
            DEFAULT_SYMPREC,
            group=KEY,
            tooltip=_(
                "symprec do spglib na conversão: dois átomos mais próximos que isso contam como o "
                "mesmo sítio; maior que 0 e no máximo {max}"
            ).format(max=f"{MAX_SYMPREC:g}"),
            shown_when=((CONVERT, (True,)),),
        ),
        FormField(
            MESH,
            _("Rede de k-points"),
            "kmesh",
            None,
            group=KEY,
            tooltip=_(
                "K_POINTS automatic: n1 n2 n3 e os deslocamentos s1 s2 s3 (0 ou 1). Vazio: a rede "
                "que a conversão escolhe, com a densidade do SCF; sem conversão, a do SCF"
            ),
            hint=_("vazio = automático"),
            auto=True,
        ),
    ]


def _nstep_fields(scf: ScfInfo) -> list[FormField]:
    written = scf_number(scf, "control", NSTEP)
    longer = written is not None and written > THERMO_NSTEP
    return [
        FormField(
            MORE_STEPS,
            _("Aumentar nstep (relax)"),
            "bool",
            False,
            group=KEY,
            standard=True,
            hint=_("Sem marcar, o thermo_pw usa nstep = 20 em cada relaxação"),
            tooltip=_(
                "Marcado, o input usa calculation = 'relax' e o nstep abaixo (o thermo_pw só aceita "
                "um nstep maior com relax; só BFGS)"
            ),
        ),
        FormField(
            NSTEP,
            _("Passos máximos (nstep)"),
            "int",
            int(written) if written is not None and longer else DEFAULT_NSTEP,
            group=KEY,
            standard=True,
            tooltip=_("&CONTROL nstep: número máximo de passos de cada relaxação do thermo_pw"),
            shown_when=((MORE_STEPS, (True,)),),
        ),
    ]


def _convert(work: Work, mesh: KMesh | None) -> tuple[IbravConversion | None, str]:
    """The converted input; or None and the fact of ``geracao.md`` that says why there is none."""
    scf = work.scf
    if scf.ibrav is None:
        return None, _("Sem conversão (o SCF não define ibrav)")
    if scf.ibrav != 0:
        note = _("O SCF já usa ibrav = {ibrav}: sem conversão").format(ibrav=scf.ibrav)
        work.notes.append(note)
        return None, _("Sem conversão (ibrav = {ibrav})").format(ibrav=scf.ibrav)
    if not work.values[CONVERT]:
        work.notes.append(SLOWER)
        return None, _("Sem conversão (desligada): ibrav = 0")
    symprec = work.values[SYMPREC]
    if symprec is None:  # unreadable: already an error of the field
        symprec = DEFAULT_SYMPREC
    forced = mesh if mesh is not None and not mesh.problems() else None
    try:
        return convert_to_ibrav(scf.text, symprec, forced), ""
    except IbravConversionError as exc:
        note = FAILED.format(reason=exc)
        work.advise(CONVERT, note)
        return None, note


def _put_relax(editor: InputEditor, work: Work) -> None:
    """The box: ``relax`` with the ``nstep`` typed and the ``&IONS`` pw.x asks of it."""
    nstep = work.values[NSTEP]
    put_string(editor, "control", "calculation", "relax")
    if nstep is not None:
        put_number(editor, "control", NSTEP, nstep)
    put_comment(editor, "control", "restart_mode", RESTART_COMMENT)
    put_string(editor, "ions", "ion_dynamics", "bfgs")  # the only one thermo_pw takes
    if nstep is None:
        return
    if nstep < 1:
        work.problem(NSTEP, _("nstep deve ser ao menos 1"))
    elif nstep in (1, THERMO_NSTEP):  # thermo_pw replaces a 1 by its 20
        work.advise(
            NSTEP,
            _(
                "Com nstep = {nstep} a caixa não muda nada: o thermo_pw usa {default} passos por "
                "relaxação"
            ).format(nstep=nstep, default=THERMO_NSTEP),
        )
    elif nstep < THERMO_NSTEP:
        work.advise(
            NSTEP,
            _(
                "Com nstep = {nstep}, cada relaxação fica com menos passos que o padrão do "
                "thermo_pw ({default})"
            ).format(nstep=nstep, default=THERMO_NSTEP),
        )


def _put_forces(editor: InputEditor, work: Work) -> None:
    """``forc_conv_thr``, written only when it changes what holds today, and its advice."""
    current = _forces_default(work.scf)
    value = work.values[FORCES]
    if value is None:
        return
    if value != current:
        editor.set("control", FORCES, _exponent(value))
    if value >= DEFAULT_FORC_CONV_THR:
        work.advise(FORCES, FORCES_ADVICE)


def _report(
    conversion: IbravConversion | None, reason: str, editor: InputEditor, work: Work
) -> list[tuple[str, str]]:
    """The facts of ``geracao.md``: the conversion (or why there is none) and what thermo_pw runs."""
    lines = report_lines(conversion) if conversion else [(_("Conversão de ibrav"), reason)]
    if work.values[MORE_STEPS]:
        nstep = str(editor.get("control", NSTEP))
    else:
        nstep = _("{nstep} (padrão do thermo_pw)").format(nstep=THERMO_NSTEP)
    calculation = (editor.get("control", "calculation") or "scf").strip()
    return [
        *lines,
        ("what", f"'{WHAT}'"),
        ("calculation", f"'{calculation}'"),
        (NSTEP, nstep),
    ]


class ThermoPwType(CalcType):
    id: ClassVar[str] = "thermo_pw"
    label: ClassVar[str] = _("Constantes elásticas (thermo_pw)")
    badge: ClassVar[str] = "TPW"
    badge_style: ClassVar[str] = "other"
    summary: ClassVar[str] = _("Propriedades da rede (κ_L)")
    folder_prefix: ClassVar[str] = "Thermo"
    script_stem: ClassVar[str] = "thermo_pw"
    script_template: ClassVar[str] = "qsub/thermo_pw.qsub.j2"
    input_templates: ClassVar[tuple[str, ...]] = (CONTROL_TEMPLATE,)
    writes_report: ClassVar[bool] = True

    def input_files(
        self, scf: ScfInfo, name: str = "", scfs: tuple[ScfInfo, ...] = ()
    ) -> list[InputFile]:
        return [
            pw_input(KEY, "thermo", scf, "thermo_pw"),
            InputFile(CONTROL_KEY, CONTROL_NAME, fixed=True),
        ]

    def input_fields(self, scf: ScfInfo) -> list[FormField]:
        """The conversion's fields only for an ``ibrav = 0`` SCF; the others keep the SCF's mesh
        unless one is typed."""
        mesh = _conversion_fields() if scf.ibrav == 0 else [kmesh_field(scf, KEY, required=False)]
        return [
            *mesh,
            *_nstep_fields(scf),
            FormField(
                FORCES,
                _("Critério de força (forc_conv_thr, Ry/Bohr)"),
                "float",
                _forces_default(scf),
                group=KEY,
                tooltip=_("&CONTROL forc_conv_thr: o critério de cada relaxação do thermo_pw"),
            ),
        ]

    def script_values(self, work: Work) -> dict[str, Any]:
        return {"pw_runs": [work.run(KEY)]}

    def inputs(self, work: Work) -> list[PlannedFile]:
        mesh = check_mesh(work)
        conversion, reason = _convert(work, mesh)
        scf = work.scf
        if conversion is not None:
            work.notes.extend(f"{work.name(KEY)}: {note}" for note in conversion.notes)
            scf = dataclasses.replace(scf, text=conversion.text)
        editor = work.editor(scf)
        if mesh is not None:
            put_mesh(editor, mesh)  # a no-op when the conversion already took it
        elif work.scf.ibrav == 0:
            computed = conversion.kmesh_after if conversion is not None else work.scf.kmesh
            if computed is not None:
                work.auto[MESH] = computed
        if work.values[MORE_STEPS]:
            _put_relax(editor, work)
        _put_forces(editor, work)
        return [
            work.pw_file(KEY, editor),
            work.planned(CONTROL_KEY, "qe_input", render(CONTROL_TEMPLATE, {"what": WHAT})),
            report_file(_report(conversion, reason, editor, work)),
        ]
