"""The fields of "Teste de convergência" and the series they mean (spec 147 R1 to R3).

Two choices decide what shows: what varies (``VARY``) and, for the cutoff, the kind of pseudopotential,
a shortcut for the ratio ``ecutrho / ecutwfc``. ``ecut_series`` and ``meshes_of`` read the values without
a ``Work``, so the base input, the script and the pools all start from the same answer.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ....i18n import N_, _
from ..kpath import KMesh
from ..scf_info import ScfInfo
from ..series import EcutSeries, number_text, parse_meshes
from .base import FormField
from .script import SCRIPT_KEY

__all__ = [
    "ECUTWFC",
    "FACTOR",
    "KMESHES",
    "KPOINTS",
    "LOW_FACTOR",
    "RANGE",
    "SERIES",
    "VARY",
    "convergence_fields",
    "ecut_series",
    "meshes_of",
    "varies_mesh",
]

VARY = "vary"
START, STOP, STEP = RANGE = "ecut_start", "ecut_stop", "ecut_step"
PSEUDO = "pseudo"
FACTOR = "ecut_factor"
SERIES = "series"
KMESHES = "kmeshes"

ECUTWFC = N_("Energia de corte (ecutwfc)")
KPOINTS = N_("Malha de k-points")
NC = N_("Norm-conserving (NC): 4 ×")
PAW = N_("PAW: 4 ×")
US = N_("Ultrasoft (US/USPP): 8 ×")
MANUAL = N_("Manual")
FACTORS = {NC: 4.0, PAW: 4.0, US: 8.0}

DEFAULT_RANGE = {START: 40, STOP: 130, STEP: 10}  # Ry
DEFAULT_FACTOR = 4  # pw.x's, when the input sets no ecutrho
LOW_FACTOR = 4
MESH_EXAMPLE = "2 2 1 0 0 0"

PAW_TIP = _(
    "ecutrho = 4 × ecutwfc costuma bastar com PAW, mas depende da carga de aumento: o INPUT_PW manda "
    "testar. Compare com um fator maior em “Manual”"
)


def scf_factor(scf: ScfInfo) -> float | int:
    """``ecutrho / ecutwfc`` of the SCF (640 / 80 = 8), or pw.x's 4 when it sets no ``ecutrho``."""
    if not scf.ecutwfc or not scf.ecutrho or scf.ecutwfc < 0 or scf.ecutrho < 0:
        return DEFAULT_FACTOR
    factor = float(number_text(scf.ecutrho / scf.ecutwfc))
    return int(factor) if factor.is_integer() else factor


def convergence_fields(scf: ScfInfo) -> list[FormField]:
    """In the script's tab: the values of the series are at the top of the script."""
    cutoff, mesh = (VARY, (ECUTWFC,)), (VARY, (KPOINTS,))

    def energy(field_id: str, label: str, tooltip: str) -> FormField:
        return FormField(
            field_id,
            label,
            "float",
            DEFAULT_RANGE[field_id],
            group=SCRIPT_KEY,
            tooltip=tooltip,
            standard=True,
            shown_when=(cutoff,),
        )

    return [
        FormField(
            VARY,
            _("Variar"),
            "choice",
            ECUTWFC,
            group=SCRIPT_KEY,
            choices=(ECUTWFC, KPOINTS),
            standard=True,
            radio=True,
            tooltip=_("O que muda de um SCF para o outro; o resto do input fica igual"),
        ),
        energy(START, _("ecutwfc inicial (Ry)"), _("&SYSTEM ecutwfc do primeiro SCF")),
        energy(
            STOP,
            _("ecutwfc final (Ry)"),
            _("Entra quando o passo cai nele; senão, o último é o maior valor que não passa dele"),
        ),
        energy(STEP, _("Passo (Ry)"), _("Quanto o ecutwfc cresce de um SCF para o outro")),
        FormField(
            PSEUDO,
            _("Pseudopotencial"),
            "choice",
            MANUAL,
            group=SCRIPT_KEY,
            choices=(NC, PAW, US, MANUAL),
            standard=True,
            radio=True,
            shown_when=(cutoff,),
            tooltip=_("Atalho para o fator: ecutrho = fator × ecutwfc em todos os SCFs"),
            choice_tips=((PAW, PAW_TIP),),
        ),
        FormField(
            FACTOR,
            _("Fator (ecutrho / ecutwfc)"),
            "float",
            scf_factor(scf),
            group=SCRIPT_KEY,
            standard=True,
            shown_when=(cutoff, (PSEUDO, (MANUAL,))),
            tooltip=_("&SYSTEM ecutrho = fator × ecutwfc. Começa no do SCF base"),
        ),
        FormField(
            SERIES,
            _("O que vai rodar"),
            "info",
            group=SCRIPT_KEY,
            standard=True,
            auto=True,
            shown_when=(cutoff,),
            tooltip=_("Um SCF por valor, em sequência, no mesmo job"),
        ),
        FormField(
            KMESHES,
            _("Malhas de k-points (uma por linha)"),
            "lines",
            group=SCRIPT_KEY,
            standard=True,
            shown_when=(mesh,),
            hint=MESH_EXAMPLE,
            tooltip=_(
                "Uma malha por linha, com os números separados por espaços: n1 n2 n3, ou n1 n2 n3 s1 "
                "s2 s3 com os deslocamentos (0 ou 1). Rodam na ordem digitada"
            ),
        ),
    ]


def varies_mesh(values: Mapping[str, Any]) -> bool:
    return values.get(VARY) == KPOINTS


def meshes_of(values: Mapping[str, Any]) -> tuple[list[KMesh], list[str]]:
    """The meshes typed and what is wrong with them (``parse_meshes``)."""
    return parse_meshes(values.get(KMESHES) or "")


def ecut_series(values: Mapping[str, Any]) -> tuple[EcutSeries, dict[str, str]]:
    """The cutoffs the fields mean and the problem of each wrong one, by field id. A number that is
    not a cutoff (or could not be read) counts as its default, so there is always a series to show."""
    problems: dict[str, str] = {}
    numbers = {key: float(values[key]) for key in DEFAULT_RANGE if values.get(key) is not None}
    for key, text in (
        (START, _("O ecutwfc inicial deve ser maior que zero")),
        (STOP, _("O ecutwfc final deve ser maior que zero")),
        (STEP, _("O passo deve ser maior que zero")),
    ):
        if key in numbers and numbers[key] <= 0:
            problems[key] = text
    readable = not problems and len(numbers) == len(DEFAULT_RANGE)
    if readable and numbers[STOP] < numbers[START]:
        problems[STOP] = _("O ecutwfc final é menor que o inicial")
    chosen = values.get(PSEUDO)
    factor = FACTORS.get(chosen or "", values.get(FACTOR))
    if factor is not None and factor <= 1:
        problems[FACTOR] = _(
            "O fator deve ser maior que 1: com ecutrho ≤ ecutwfc o pw.x para com erro"
        )
    if factor is None or factor <= 1:
        factor = DEFAULT_FACTOR
    if not readable or STOP in problems:
        numbers = {key: float(value) for key, value in DEFAULT_RANGE.items()}
    # As the script has them: it computes from the numbers written in it.
    written = (numbers[START], numbers[STOP], numbers[STEP], factor)
    series = EcutSeries(*(float(number_text(number)) for number in written))
    if series.count < 2:
        problems[STEP] = _(
            "Só um valor de ecutwfc cabe neste intervalo: use um passo menor ou um final maior"
        )
    return series, problems
