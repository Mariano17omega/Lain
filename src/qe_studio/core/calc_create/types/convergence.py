"""Teste de convergência (spec 147): the same SCF for several ``ecutwfc`` or several k-point meshes.

The folder gets one input, the SCF with the first value of the series, and a script that makes the others
in a loop (``qsub/convergence.qsub.j2``): it copies the base, changes the numbers, checks the copy and runs
it. The base keeps a form the script can read (``core/calc_create/series.py``); one edited by hand into
something else blocks "Criar" here, and would stop the job there before pw.x.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, ClassVar

from ....i18n import _
from ...config import JobsConfig
from ...qe.input_edit import InputEditor
from ..scf_info import ScfInfo
from ..series import (
    CUTOFF_KEYS,
    mesh_text,
    number_text,
    sets_cutoff,
    sets_mesh,
    write_cutoff,
    write_mesh,
)
from .base import CalcType, FormField, PlannedFile, Work
from .convergence_fields import (
    FACTOR,
    KMESHES,
    LOW_FACTOR,
    RANGE,
    SERIES,
    convergence_fields,
    ecut_series,
    meshes_of,
    varies_mesh,
)
from .fields import DEFAULT_MESH
from .files import InputFile, pw_input
from .pools import kpoint_count
from .script import SCRIPT_KEY

__all__ = ["ConvergenceType"]

KEY = "scf"
ECUT_PREFIX, MESH_PREFIX = "Conv_ecutwfc", "Conv_kpoints"
# How the script opens each kind of series: what says which of the two a text is.
ECUT_MARK, MESH_MARK = "\nECUT_START=", "\nKMESHES=("
# Each SCF starts from scratch: from the previous one's files it would mix two cutoffs or two meshes.
FROM_PREVIOUS = (
    ("control", "restart_mode", "restart"),
    ("electrons", "startingpot", "file"),
    ("electrons", "startingwfc", "file"),
)
FFT_GRIDS = ("nr1", "nr2", "nr3", "nr1s", "nr2s", "nr3s")
# A mesh of more points has at least 80 irreducible ones (no crystal has more than 48 operations), which
# give the largest nk whatever their number: spglib need not count them on every edit.
MANY_POINTS = 48 * 80


class ConvergenceType(CalcType):
    id: ClassVar[str] = "convergence"
    label: ClassVar[str] = _("Teste de convergência")
    badge: ClassVar[str] = "CONV"
    badge_style: ClassVar[str] = "scf"
    summary: ClassVar[str] = _("Energia total para vários ecutwfc ou malhas de k-points")
    folder_prefix: ClassVar[str] = ECUT_PREFIX
    other_prefixes: ClassVar[tuple[str, ...]] = (MESH_PREFIX,)
    script_stem: ClassVar[str] = "convergence"
    script_template: ClassVar[str] = "qsub/convergence.qsub.j2"
    runs_series: ClassVar[bool] = True

    def fields(
        self, scf: ScfInfo, jobs: JobsConfig, name: str = "", scfs: tuple[ScfInfo, ...] = ()
    ) -> list[FormField]:
        """The series first in the script's tab, above the job's name, NP and nk."""
        found = super().fields(scf, jobs, name, scfs)
        own = {form_field.id for form_field in self.input_fields(scf)}
        return sorted(found, key=lambda form_field: form_field.id not in own)

    def input_files(
        self, scf: ScfInfo, name: str = "", scfs: tuple[ScfInfo, ...] = ()
    ) -> list[InputFile]:
        return [pw_input(KEY, "scf", scf, _("SCF base"))]

    def input_fields(self, scf: ScfInfo) -> list[FormField]:
        return convergence_fields(scf)

    def script_values(self, work: Work) -> dict[str, Any]:
        work.run(KEY)  # declares the base input; the loop runs the copies
        if varies_mesh(work.values):
            meshes, __ = meshes_of(work.values)
            return {"ecut": None, "meshes": [mesh_text(mesh) for mesh in meshes]}
        series, __ = ecut_series(work.values)
        numbers = (series.start, series.stop, series.step, series.factor)
        return {"ecut": [number_text(number) for number in numbers], "meshes": []}

    def pool_kpoints(self, work: Work, inputs: Sequence[PlannedFile]) -> int | None:
        """The mesh of the list with the fewest k-points decides: one nk runs them all."""
        if not varies_mesh(work.values):
            return super().pool_kpoints(work, inputs)
        counts = []
        for mesh in meshes_of(work.values)[0]:
            if mesh.count > MANY_POINTS:
                continue
            editor = InputEditor.from_text(inputs[0].text)
            write_mesh(editor, mesh)
            counts.append(kpoint_count(editor.text()))
        return min((count for count in counts if count), default=None)

    def inputs(self, work: Work) -> list[PlannedFile]:
        editor = work.editor()
        self._start_from_scratch(editor, work)
        if varies_mesh(work.values):
            work.folder_prefix = MESH_PREFIX
            self._put_mesh(editor, work)
        else:
            work.folder_prefix = ECUT_PREFIX
            self._put_cutoff(editor, work)
        return [work.pw_file(KEY, editor)]

    def _start_from_scratch(self, editor: InputEditor, work: Work) -> None:
        for namelist, key, value in FROM_PREVIOUS:
            if (editor.get(namelist, key) or "").strip().lower() != value:
                continue
            editor.remove(namelist, key)
            work.notes.append(
                _(
                    "{key} = '{value}' removido: cada SCF da série partiria do anterior, feito com outro corte ou outra malha"
                ).format(key=key, value=value)
            )

    def _put_cutoff(self, editor: InputEditor, work: Work) -> None:
        series, problems = ecut_series(work.values)
        for field_id, text in problems.items():
            work.problem(field_id, text)
        if not problems and all(work.values.get(key) is not None for key in RANGE):
            work.auto[SERIES] = series.summary()
        if series.factor < LOW_FACTOR:
            work.advise(
                FACTOR,
                _(
                    "Fator menor que 4: o pw.x roda, mas o INPUT_PW desaconselha (ruído, principalmente nas forças e na tensão)"
                ),
            )
        fixed = [key for key in FFT_GRIDS if editor.get("system", key) is not None]
        if fixed:
            work.notes.append(
                _(
                    "{keys} no SCF: a grade de FFT fica fixa e não acompanha o ecutrho da série. Tire essas chaves para testar o corte"
                ).format(keys=", ".join(fixed))
            )
        for key, value in zip(CUTOFF_KEYS, series.pair(0), strict=True):
            write_cutoff(editor, key, value)

    def _put_mesh(self, editor: InputEditor, work: Work) -> None:
        meshes, problems = meshes_of(work.values)
        for text in problems:
            work.problem(KMESHES, text)
        option = work.scf.kpoints_option
        if option is None:
            work.notes.append(
                _("O SCF não tem K_POINTS (só o ponto gamma): o teste usa K_POINTS automatic")
            )
        elif option != "automatic":
            work.notes.append(
                _("K_POINTS {option} do SCF trocado por K_POINTS automatic").format(option=option)
            )
        write_mesh(editor, meshes[0] if meshes else work.scf.kmesh or DEFAULT_MESH)

    def text_errors(self, files: Sequence[PlannedFile]) -> list[str]:
        """What the script could not change in the base input as it will be written."""
        by_key = {planned.key: planned for planned in files}
        script, base = by_key.get(SCRIPT_KEY), by_key.get(KEY)
        if script is None or base is None:
            return []
        if ECUT_MARK in script.text:
            return [
                _(
                    "{name}: o script não acha {key}. Deixe uma só linha {key} = número no &SYSTEM"
                ).format(name=base.name, key=key)
                for key in CUTOFF_KEYS
                if not sets_cutoff(base.text, key)
            ]
        if MESH_MARK in script.text and not sets_mesh(base.text):
            return [
                _(
                    "{name}: o script não acha a malha. Deixe um só K_POINTS automatic, com n1 n2 n3 s1 s2 s3 na linha de baixo"
                ).format(name=base.name)
            ]
        return []
