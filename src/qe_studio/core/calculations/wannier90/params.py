"""The parameters of the Wannier90 figures (spec 114 R1.3, R2) and the fields of their panels.

One ``WannierParams`` for every figure: each module shows only the fields it uses (``schema``). The
colors are the user's script's (``COR_DIAG``, ``COR_OFF``, ``COR_DFT``, ``COR_W90``, ``COR_SPUR``) as
the defaults of fields a plot style may give (``metadata={"kind": "color"}``); ``padrao.yaml`` does not
set them, so no figure of before changes. The temperatures of a figure with several follow the script's
sequential ramp (``TEMPERATURE_MAP``), not a style.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from ....i18n import N_, _
from ...analysis.slack import AVERAGES
from ..params import COMMON_FIELDS, CommonParams, PanelAction, ParamField, SectionDef, style_field

__all__ = [
    "COMPONENT_COLORS",
    "SECTION_DOS",
    "SECTION_SLACK",
    "SECTION_SURFACE",
    "SECTION_TRANSPORT",
    "SECTION_W90_BANDS",
    "TEMPERATURE_MAP",
    "W90_MARKERS",
    "W90_TRACES",
    "WannierParams",
    "chosen_temperatures",
    "layer_fields",
    "parse_temperatures",
    "slack_fields",
]

T_REF = 300.0  # K: the script's ``T_REF``, the default temperature
TEMPERATURE_MAP = ("Reds", 0.40, 0.95)  # the script's ``cm.Reds(np.linspace(0.40, 0.95, n))``
# xx, yy (the script's COR_DIAG), xy, yx (COR_OFF), and the third axis of a 3×3 tensor.
COMPONENT_COLORS = {
    "xx": "#0072E8",
    "yy": "#D9368B",
    "zz": "#2CA02C",
    "xy": "#FF8C00",
    "yx": "#8A2BE2",
    "xz": "#8C564B",
    "zx": "#17BECF",
    "yz": "#BCBD22",
    "zy": "#7F7F7F",
}

SECTION_TRANSPORT = SectionDef("transport", N_("Transporte"))
SECTION_SURFACE = SectionDef("surface", N_("Correção de superfície"))
SECTION_W90_BANDS = SectionDef("w90_bands", N_("Bandas e janelas"))
SECTION_DOS = SectionDef("w90_dos", N_("DOS"))
SECTION_SLACK = SectionDef("slack", N_("κ_L (Slack)"))  # the κ_L and ZT total figures (spec 122)


@dataclass
class WannierParams(CommonParams):
    show_legend: bool = True  # every figure compares curves (components, temperatures, sources)
    temperatures: str = "300"  # K, separated by commas or spaces
    panels: str = "both"  # "both" (diagonal and off-diagonal panels) | "diagonal"
    mu_min: float | None = None  # eV, μ − E_F; None = the whole grid
    mu_max: float | None = None
    # The figures against T (spec 127): the fixed energies (eV, μ − E_F; μ without E_F) and the T window.
    energies: str = "0"
    t_min: float | None = None  # K; None = the whole grid
    t_max: float | None = None
    y_log: bool = False  # the diagonal panels in log scale
    shade_gaps: bool = True  # the DFT gaps shaded
    surface_correction: bool = False  # multiply by V_supercell / V_material (spec 113 R2.4)
    emin: float = -5.0  # eV, E − E_F: the bands' and the DOS' window
    emax: float = 5.0
    show_frozen: bool = True  # the frozen window shaded, with its edges
    show_outer: bool = False  # the outer window [dis_win_min, dis_win_max] too (spec 121)
    mark_spurious: bool = True  # Wannier90 states without a DFT one marked with ×
    mark_unmatched: bool = True  # frozen DFT states without a Wannier90 one marked (spec 121)
    show_projwfc: bool = True  # the DOS of projwfc.x and the BoltzWann DOS broadened to it
    # The bands figure's curves (spec 121): each can be hidden; Wannier90 as a line, markers or both.
    show_dft: bool = True
    show_w90: bool = True
    w90_trace: str = "line"  # "line" | "markers" | "both"
    w90_marker: str = "o"  # a matplotlib marker (``W90_MARKERS``)
    w90_marker_size: float = 3.0  # pt
    hidden_series: list[str] = field(default_factory=list)  # components not drawn
    series_colors: dict[str, str] = field(default_factory=dict)  # the panel's overrides
    component_colors: dict[str, str] = field(
        default_factory=lambda: dict(COMPONENT_COLORS),
        metadata={"kind": "colors", "keys": tuple(COMPONENT_COLORS)},
    )
    w90_color: str = field(default="#0072E8", metadata={"kind": "color"})
    dft_color: str = field(default="", metadata={"kind": "color"})  # "": the text color
    spurious_color: str = field(default="#D62728", metadata={"kind": "color"})
    frozen_color: str = field(default="#0072E8", metadata={"kind": "color"})
    outer_color: str = field(default="#2CA02C", metadata={"kind": "color"})
    unmatched_color: str = field(default="#FF8C00", metadata={"kind": "color"})
    gap_color: str = field(default="#BFBFBF", metadata={"kind": "color"})
    projwfc_color: str = field(default="#D9368B", metadata={"kind": "color"})
    kappa_l_color: str = field(default="#0072E8", metadata={"kind": "color"})
    # κ_L of Slack (spec 122): the average of the sound velocities ("directional", thermo_pw's, or
    # "hill") and the range T < θ_a marked on the κ_L figure, where the law 1/T is an extrapolation.
    slack_average: str = field(
        default="directional", metadata={"kind": "choice", "choices": AVERAGES}
    )
    mark_theta_a: bool = True
    theta_a_color: str = field(default="#BFBFBF", metadata={"kind": "color"})
    # κ_L of the 2D layer (specs 123, 149): "Usar aproximação 2D", one per folder, kept with the
    # folder's sources (``.lain/``), not in the ``.plot``; and the layer's thickness t (Å; None =
    # automatic, the surface correction's).
    layer_2d: bool = field(default=False, metadata={"store": "folder"})
    layer_thickness: float | None = None
    # The transport figures along a direction n (spec 124), Cartesian in the ``.win``'s axes: off, the
    # diagonals. n starts with 1 on the block's first axis (``direction.start_direction``).
    direction: bool = False
    n_x: float = 1.0
    n_y: float = 0.0
    n_z: float = 0.0


def parse_temperatures(text: str) -> tuple[list[float], list[str]]:
    """The temperatures typed (K, separated by commas, semicolons or spaces) and what was ignored."""
    values, ignored = [], []
    for token in re.split(r"[,;\s]+", text.strip()):
        if not token:
            continue
        try:
            value = float(token)
        except ValueError:
            ignored.append(token)
            continue
        if value > 0 and np.isfinite(value):
            values.append(value)
        else:
            ignored.append(token)
    return values, ignored


def nearest(grid: np.ndarray, value: float) -> int:
    """The index of the point of ``grid`` nearest to ``value`` (the first of two equally near)."""
    return int(np.argmin(np.abs(grid - value)))


def chosen_temperatures(text: str, grid: np.ndarray) -> tuple[list[int], list[str]]:
    """The indices in ``grid`` of the typed temperatures, the nearest when one is not on it (with a
    note), each once; ``T_REF`` (or its nearest) when nothing valid was typed."""
    values, ignored = parse_temperatures(text)
    notes = []
    if ignored:
        notes.append(_("Temperaturas ignoradas: {values}").format(values=", ".join(ignored)))
    if not values:
        values = [T_REF]
    indices: list[int] = []
    for value in values:
        j = nearest(grid, value)
        used = float(grid[j])
        if not np.isclose(used, value):
            message = _("T = {t} K não está na grade do BoltzWann: usada {used} K")
            notes.append(message.format(t=f"{value:g}", used=f"{used:g}"))
        if j not in indices:
            indices.append(j)
    return indices, notes


# -- fields of the panel ----------------------------------------------------------------------
def _float(name: str, label: str, section: str, **extra) -> ParamField:
    return ParamField(
        name,
        label,
        section,
        "float",
        minimum=-1e4,
        maximum=1e4,
        step=0.5,
        decimals=3,
        suffix="eV",
        **extra,
    )


def temperature_snap(grid: np.ndarray | None) -> Callable[[float], float] | None:
    """The nearest temperature of ``grid`` (the one BoltzWann wrote, in K), by the rule that draws
    the figure, so that the chip is the curve. Only a temperature ``parse_temperatures`` takes counts
    (finite, above zero); None without one."""
    if grid is None:
        return None
    valid = grid[np.isfinite(grid) & (grid > 0)]
    if not valid.size:
        return None

    def snap(value: float) -> float:
        return float(valid[nearest(valid, value)])

    return snap


def transport_fields(
    *,
    off_diagonal: bool,
    log: bool = True,
    direction: list[ParamField] | None = None,
    temperature_grid: np.ndarray | None = None,
) -> list[ParamField]:
    """Temperatures, the direction (``direction``: its fields, spec 124), panels, log scale and gaps
    of a figure against μ − E_F."""
    fields_ = [
        ParamField(
            "temperatures",
            _("Temperaturas (K)"),
            "transport",
            "values",
            suffix="K",
            parse=parse_temperatures,
            snap=temperature_snap(temperature_grid),
            tooltip=_(
                "Digite uma temperatura em “+ K” e tecle Enter; o × remove. Uma temperatura fora da "
                "grade do BoltzWann vira a mais próxima. Com várias, uma curva por temperatura e um "
                "painel por componente diagonal."
            ),
        ),
        *(direction or []),
    ]
    if off_diagonal:
        fields_.append(
            ParamField(
                "panels",
                _("Painéis"),
                "transport",
                "choice",
                choices=(
                    ("both", _("Diagonais e fora da diagonal")),
                    ("diagonal", _("Só as diagonais")),
                ),
                disabled_by="direction",
                disabled_hint=_("Numa direção, a figura tem um só painel"),
            )
        )
    if log:
        fields_.append(ParamField("y_log", _("Escala log (diagonais)"), "transport", "bool"))
    fields_ += [
        ParamField("shade_gaps", _("Sombrear os gaps DFT"), "transport", "bool"),
        ParamField(
            "hidden_series",
            _("Componentes"),
            "transport",
            "series",
            colors="series_colors",
            disabled_by="direction",
            disabled_hint=_("Numa direção, uma curva por temperatura"),
        ),
        _float("mu_min", _("μ − E_F mín"), "x_axis", optional=True),
        _float("mu_max", _("μ − E_F máx"), "x_axis", optional=True),
    ]
    return fields_


SURFACE_FIELD = ParamField(
    "surface_correction",
    _("Corrigir pelo volume do bulk"),
    "surface",
    "bool",
    tooltip=_(
        "Uma superfície tem vácuo na célula: σ, σS, K, κ_e e PF do BoltzWann são por volume da "
        "supercélula. Marcado, eles são multiplicados por V_supercélula / V_material (V_material = "
        "átomos das espécies do bulk × volume por átomo do bulk). S e ZT_e não mudam"
    ),
)


SLACK_AVERAGES = (
    ("directional", _("Direcional (thermo_pw)")),
    ("hill", _("Hill (isotrópica)")),
)


def layer_fields(locked: str = "") -> list[ParamField]:
    """The 2D approximation of κ_L (specs 123, 149): the box, off and checked with ``locked`` (why),
    and the layer's thickness."""
    return [
        ParamField(
            "layer_2d",
            _("Usar aproximação 2D"),
            "slack",
            "bool",
            tooltip=_(
                "Marcada, o κ_L vem dos módulos 2D da camada: do thermo_pw do bulk (C2D = t·C) ou do "
                "thermo_pw da própria camada, com vácuo (C2D = h·C). Desmarcada, do bulk (3D). Vale "
                "para todas as figuras desta pasta"
            ),
            locked=locked,
        ),
        ParamField(
            "layer_thickness",
            _("Espessura da camada t (Å)"),
            "slack",
            "float",
            minimum=0.01,
            maximum=1e3,
            step=0.5,
            decimals=3,
            suffix="Å",
            optional=True,
            requires="layer_2d",
            tooltip=_(
                "Vazio: t = N·(volume por átomo do bulk)/A, N os átomos da camada de elementos do "
                "bulk e A a área da célula da camada, a espessura da correção de superfície. Com o "
                "thermo_pw da camada, κ_L ∝ t^(−2/3); com o do bulk, C2D = t·C e as velocidades "
                "também mudam com t."
            ),
        ),
    ]


def slack_fields(
    unavailable: str, *, mark: bool, layer: bool = False, locked: str = ""
) -> list[ParamField]:
    """The section "κ_L (Slack)" (spec 122): the average of the sound velocities, the mark of the
    range T < θ_a (``mark``: the κ_L figure), on a surface (``layer``) the 2D approximation (specs
    123, 149; ``locked``: why its box cannot be changed) and "Salvar grandezas", off with
    ``unavailable``."""
    found = [
        ParamField(
            "slack_average",
            _("Média das velocidades"),
            "slack",
            "choice",
            choices=SLACK_AVERAGES,
            tooltip=_(
                "Direcional: a “Average Debye sound velocity” do thermo_pw, a média de 1/v³ dos três "
                "modos acústicos sobre as direções, do tensor elástico inteiro (equação de "
                "Christoffel). Hill: [(1/V_P³ + 2/V_G³)/3]^(−1/3) com as velocidades de "
                "Voigt-Reuss-Hill do thermo_pw, a aproximação de agregado isotrópico (Anderson, "
                "1963). θ_D, θ_a, κ_L e o ZT total seguem a escolhida."
            ),
            disabled_by="layer_2d" if layer else "",
            disabled_hint=_("Na aproximação 2D as velocidades vêm de K2D e G2D da camada"),
        )
    ]
    if mark:
        found.append(
            ParamField(
                "mark_theta_a",
                _("Marcar T < θ_a"),
                "slack",
                "bool",
                tooltip=_(
                    "A lei 1/T de Slack vale para T ≳ θ_a, o regime de Umklapp: abaixo de θ_a a "
                    "curva é uma extrapolação, que superestima κ_L"
                ),
            )
        )
    if layer:
        found += layer_fields(locked)
    found.append(
        ParamField(
            "save_quantities",
            _("Salvar grandezas"),
            "slack",
            "action",
            tooltip=_(
                "Grava <seed>_grandezas.md em plots/ com as entradas, as duas médias lado a lado e "
                "as fórmulas, para conferir sem abrir os arquivos originais"
            ),
            action=PanelAction(
                _("Grandezas salvas em {path}"),
                _("Não foi possível salvar as grandezas: {error}"),
                unavailable,
            ),
        )
    )
    return found


def window_fields(section: str, extra: list[ParamField]) -> list[ParamField]:
    """The energy window (E − E_F) and the options of the bands and the DOS figures."""
    return [
        _float("emin", _("E mín"), "energy"),
        _float("emax", _("E máx"), "energy"),
        ParamField(
            "show_frozen",
            _("Janela congelada"),
            section,
            "bool",
            tooltip=_(
                "[dis_froz_min, dis_froz_max] do .win, menos o E_F: sombreada e com as bordas"
            ),
        ),
        ParamField(
            "show_outer",
            _("Janela externa"),
            section,
            "bool",
            tooltip=_("[dis_win_min, dis_win_max] do .win, menos o E_F: sombreada e com as bordas"),
        ),
        ParamField(
            "shade_gaps",
            _("Sombrear os gaps DFT"),
            section,
            "bool",
            tooltip=_(
                "Os intervalos sem estado DFT (bandas e .eig) de pelo menos 0.1 eV, inteiros, que "
                "alcançam a janela externa, a grade de μ ou ±2 eV"
            ),
        ),
        *extra,
    ]


W90_TRACES = (
    ("line", _("Só a linha")),
    ("markers", _("Só marcadores")),
    ("both", _("Linha e marcadores")),
)
W90_MARKERS = (
    ("o", _("Círculo")),
    ("s", _("Quadrado")),
    ("^", _("Triângulo")),
    ("D", _("Losango")),
    ("x", "×"),
    ("+", "+"),
    (".", _("Ponto")),
)


def curve_fields() -> list[ParamField]:
    """The bands figure's curves in "Estilo" (spec 121): which are shown and how Wannier90 is drawn."""
    return [
        ParamField("show_dft", _("Mostrar bandas DFT"), "style", "bool"),
        ParamField("show_w90", _("Mostrar bandas Wannier90"), "style", "bool"),
        ParamField("w90_trace", _("Traço do Wannier90"), "style", "choice", choices=W90_TRACES),
        ParamField(
            "w90_marker", _("Marcador do Wannier90"), "style", "choice", choices=W90_MARKERS
        ),
        ParamField(
            "w90_marker_size",
            _("Tamanho do marcador"),
            "style",
            "float",
            minimum=0.5,
            maximum=20,
            step=0.5,
            decimals=1,
            suffix="pt",
        ),
    ]


def color_fields(names: list[tuple[str, str]]) -> list[ParamField]:
    return [style_field(), *(ParamField(name, label, "style", "color") for name, label in names)]


def common_fields() -> list[ParamField]:
    return list(COMMON_FIELDS)
