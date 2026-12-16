"""The Wannier90 figures against μ − E_F (spec 114 R1): S, σ, σS, K, κ_e, PF, ZT_e and ZT total, and
κ_L of Slack against T. Their titles carry the temperature and τ (``render_mu.auto_title``).

PF is ``(Sᵀσ S)_ii`` and the ZTs use it (spec 124 R1). With "Outra direção" each transport figure draws
its quantity along the vector n instead of the diagonals (spec 124 R2–R3, ``direction.py``,
``analysis/transport_direction.py``).

κ_L and the ZT total take the average of the sound velocities of their section "κ_L (Slack)" (spec
122, ``kappa_slack.py``), which also has "Salvar grandezas" (``WannierFigure.run_action``) and, on a
surface, the 2D approximation with the layer's thickness (specs 123, 149, ``kappa_layer.py``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from ....i18n import _
from ...analysis.transport_direction import along
from ..base import AxesLimits
from ..figure_text import MethodBlock
from ..params import ParamField, RenderInfo, SectionDef
from .data import WannierDataset
from .direction import chosen_direction, direction_fields, start_direction
from .figure_base import WannierFigure
from .kappa_layer import layer_automatic, layer_locked
from .kappa_slack import below_theta_notes, figure_kappa_on_grid, no_kappa, slack_notes
from .methods import transport_method
from .methods_kappa import kappa_l_method
from .params import (
    COMPONENT_COLORS,
    SECTION_SLACK,
    SECTION_SURFACE,
    SECTION_TRANSPORT,
    SURFACE_FIELD,
    WannierParams,
    chosen_temperatures,
    color_fields,
    common_fields,
    slack_fields,
    transport_fields,
)
from .render_kappa import draw_kappa_l, kappa_l_title
from .render_mu import (
    Quantity,
    auto_title,
    components,
    draw_mu,
    mu_axis,
    surface_notes,
    transport_of,
)
from .table import kappa_l_table, mu_table

if TYPE_CHECKING:
    from matplotlib.figure import FigureBase

    from ...config import AppConfig
    from ...plotting.style import PlotStyle
    from ...plotting.table import PlotTable

__all__ = ["KappaLFigure", "TransportFigure"]

TWO_PANELS_WIDTH = (
    1.8  # the default width of a figure with the off-diagonal panel, times the style's
)
TRANSPORT_SECTIONS = ((SECTION_TRANSPORT, "x_axis"),)
VOLUME_SECTIONS = (*TRANSPORT_SECTIONS, (SECTION_SURFACE, "style"))
SLACK_SECTIONS = ((SECTION_SLACK, "style"),)  # after "Correção de superfície" (spec 122)
# The formulas of the titles (spec 124 R1) in mathtext: the figure's font has no "ᵀ".
PF_FORMULA = r"$PF = S^{T}\sigma S$"
ZTE_FORMULA = r"$ZT_e = T\,S^{T}\sigma S/\kappa_e$"
ZT_FORMULA = r"$ZT = T\,S^{T}\sigma S/(\kappa_e + \kappa_L)$"


class TransportFigure(WannierFigure):
    view_fields: ClassVar[tuple[str, ...]] = ("mu_min", "mu_max")
    quantity: ClassVar[Quantity]
    per_volume: ClassVar[bool] = False  # σ, σS, K, κ_e, PF, ZT: the "Correção de superfície"
    against_t: ClassVar[bool] = False  # the X axis is T, at a fixed μ (``t_figures``)
    default_panels: ClassVar[str] = "both"
    default_log: ClassVar[bool] = False
    log_floor: ClassVar[float | None] = None
    notes_from: ClassVar[tuple[str, ...]] = ("tau", "cell", "transport")
    sections: ClassVar[tuple[tuple[SectionDef, str | None], ...]] = TRANSPORT_SECTIONS
    # The figure's sections after the transport and the surface ones.
    own_sections: ClassVar[tuple[tuple[SectionDef, str | None], ...]] = ()

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        common = VOLUME_SECTIONS if cls.per_volume else TRANSPORT_SECTIONS
        cls.sections = (*common, *cls.own_sections)

    def adjust_defaults(
        self, params: WannierParams, dataset: WannierDataset, config: AppConfig
    ) -> None:
        params.panels = self.default_panels
        params.y_log = self.default_log
        start_direction(params, dataset.transport.axes)
        __, off = components(dataset.transport.axes, self.quantity)
        if off and self.default_panels == "both":
            params.figure_width = round(params.figure_width * TWO_PANELS_WIDTH, 2)

    def param_schema(self, dataset: WannierDataset) -> list[ParamField]:
        axes = dataset.transport.axes
        __, off = components(axes, self.quantity)
        return [
            *transport_fields(
                off_diagonal=bool(off),
                direction=direction_fields(axes),
                temperature_grid=dataset.transport.temperature,
            ),
            *([SURFACE_FIELD] if self.per_volume else []),
            *color_fields([("gap_color", _("Cor dos gaps"))]),
            *common_fields(),
        ]

    def series_colors(
        self, dataset: WannierDataset, params: WannierParams, style: PlotStyle
    ) -> dict[str, str]:
        """The color of each component (the panel's "Componentes"): the user's, else the style's."""
        diagonal, off = components(dataset.transport.axes, self.quantity)
        base = {**COMPONENT_COLORS, **params.component_colors}
        return {
            c: params.series_colors.get(c, base.get(c, style.text)) for __, __, c in diagonal + off
        }

    def values(self, dataset: WannierDataset, params: WannierParams) -> Any:
        """The quantity's tensors or, along a direction (spec 124 R3), its ``(nμ, nT)`` values."""
        transport = transport_of(dataset, params, self.per_volume)
        direction, __ = chosen_direction(params, transport.axes)
        kappa = figure_kappa_on_grid(dataset, params)
        if direction is not None:
            return self.quantity.values(along(transport, direction.block), kappa)
        return self.quantity.values(transport, kappa)

    def automatic_title(self, dataset: WannierDataset, params: WannierParams) -> str:
        temperatures, __ = chosen_temperatures(params.temperatures, dataset.transport.temperature)
        used = [float(dataset.transport.temperature[t]) for t in temperatures]
        text = self.title_text or self.display_name
        direction, __ = chosen_direction(params, dataset.transport.axes)
        return auto_title(text, dataset, used, self.quantity.tau, direction)

    def automatic_values(
        self, dataset: WannierDataset, params: WannierParams, style: PlotStyle
    ) -> dict[str, Any]:
        """The title and, when left to the grid, the ends of the X window."""
        found = super().automatic_values(dataset, params, style)
        return found | self.window_values(dataset, params)

    def window_values(self, dataset: WannierDataset, params: WannierParams) -> dict[str, Any]:
        """The ends of the μ window left to the grid (the figures against T: of T, spec 127)."""
        found: dict[str, Any] = {}
        mu, __, __ = mu_axis(dataset)
        if params.mu_min is None:
            found["mu_min"] = round(float(mu[0]), 3)
        if params.mu_max is None:
            found["mu_max"] = round(float(mu[-1]), 3)
        return found

    def render(
        self, figure: FigureBase, dataset: WannierDataset, params: WannierParams, style: PlotStyle
    ) -> RenderInfo:
        colors = self.series_colors(dataset, params, style)
        __, notes = draw_mu(
            figure,
            self.quantity,
            self.values(dataset, params),
            dataset,
            params,
            style,
            colors,
            self.title(dataset, params),
            self.log_floor,
        )
        if self.per_volume:
            notes += surface_notes(dataset, params, zt=self.quantity.key == "zt")
        notes += self.extra_notes(dataset, params)
        return self.info(figure, dataset, params, notes)

    def extra_notes(self, dataset: WannierDataset, params: WannierParams) -> list[str]:
        """The figure's own notes, after the common ones."""
        return []

    def method(self, dataset: WannierDataset, params: WannierParams) -> tuple[MethodBlock, ...]:
        return transport_method(self.quantity, self.per_volume, self.against_t, dataset, params)

    def table(self, dataset: WannierDataset, params: WannierParams) -> PlotTable | None:
        diagonal, off = components(dataset.transport.axes, self.quantity)
        colors = dict.fromkeys((c for __, __, c in diagonal + off), "")  # the CSV has no colors
        return mu_table(self.quantity, self.values(dataset, params), dataset, params, colors)

    def summary(self, dataset: WannierDataset, params: WannierParams) -> str:
        temperatures, __ = chosen_temperatures(params.temperatures, dataset.transport.temperature)
        used = ", ".join(f"{dataset.transport.temperature[t]:g}" for t in temperatures)
        parts = [f"T = {used} K"]
        if dataset.fermi is not None:
            parts.insert(0, f"E_F = {dataset.fermi:.4f} eV")
        if self.quantity.tau:
            parts.append(f"τ = {dataset.tau_fs:g} fs")
        return " · ".join(parts)

    def apply_limits(
        self, dataset: WannierDataset, params: WannierParams, axes_limits: AxesLimits
    ) -> None:
        """The μ window only: each panel's Y stays automatic."""
        if axes_limits:
            params.mu_min, params.mu_max = axes_limits[0][0]

    def format_coordinates(
        self, x: float, y: float, axes_index: int, dataset: WannierDataset, params: WannierParams
    ) -> str:
        name = "μ − E_F" if dataset.fermi is not None else "μ"
        unit = f" {self.quantity.unit}" if self.quantity.unit else ""
        return f"{name} = {x:+.3f} eV · {y:.4g}{unit}"


class SeebeckFigure(TransportFigure):
    kind: ClassVar[str] = "w90_seebeck"
    display_name: ClassVar[str] = _("Seebeck (S)")
    short_name: ClassVar[str] = "S"
    description: ClassVar[str] = _("Coeficiente Seebeck do BoltzWann (não depende de τ)")
    quantity: ClassVar[Quantity] = Quantity(
        "seebeck", "S", "μV/K", "S", scale=1e6, symmetric=False, tau=False
    )
    title_text: ClassVar[str] = _("Seebeck no plano (não depende de τ)")
    notes_from: ClassVar[tuple[str, ...]] = ("cell", "transport")


class SigmaFigure(TransportFigure):
    kind: ClassVar[str] = "w90_sigma"
    display_name: ClassVar[str] = _("Condutividade elétrica (σ)")
    short_name: ClassVar[str] = "σ"
    description: ClassVar[str] = _("Condutividade elétrica do BoltzWann (∝ τ)")
    quantity: ClassVar[Quantity] = Quantity("sigma", r"\sigma", "S/m", "sigma")
    per_volume: ClassVar[bool] = True
    default_log: ClassVar[bool] = True


class SigmaSFigure(TransportFigure):
    kind: ClassVar[str] = "w90_sigma_s"
    display_name: ClassVar[str] = _("σS")
    short_name: ClassVar[str] = "σS"
    description: ClassVar[str] = _("σS do BoltzWann, com o sinal coerente com S (∝ τ)")
    quantity: ClassVar[Quantity] = Quantity("sigma_s", r"(\sigma S)", "A/(m·K)", "sigmaS")
    per_volume: ClassVar[bool] = True
    title_text: ClassVar[str] = _("σS (sinal coerente com S)")


class KFigure(TransportFigure):
    kind: ClassVar[str] = "w90_k"
    display_name: ClassVar[str] = _("Coeficiente K")
    short_name: ClassVar[str] = "K"
    description: ClassVar[str] = _("O coeficiente K do BoltzWann, que não é κ_e (∝ τ)")
    quantity: ClassVar[Quantity] = Quantity("k", "K", "W/(m·K)", "K")
    per_volume: ClassVar[bool] = True
    title_text: ClassVar[str] = _("Coeficiente K do BoltzWann (não é κ_e)")


class KappaEFigure(TransportFigure):
    kind: ClassVar[str] = "w90_kappa_e"
    display_name: ClassVar[str] = _("Condutividade térmica eletrônica (κ_e)")
    short_name: ClassVar[str] = "κ_e"
    description: ClassVar[str] = _("κ_e = K − T·Sᵀσ S (∝ τ)")
    quantity: ClassVar[Quantity] = Quantity("kappa_e", r"\kappa", "W/(m·K)", "kappa_e", sub="e,")
    per_volume: ClassVar[bool] = True
    title_text: ClassVar[str] = r"$\kappa_e = K - T\,S^{T}\sigma S$"  # a formula: no text


class PfFigure(TransportFigure):
    kind: ClassVar[str] = "w90_pf"
    display_name: ClassVar[str] = _("Fator de potência (PF)")
    short_name: ClassVar[str] = "PF"
    description: ClassVar[str] = _("Fator de potência Sᵀσ S (∝ τ)")
    quantity: ClassVar[Quantity] = Quantity("pf", "PF", "W/(m·K²)", "PF", tensor=False)
    per_volume: ClassVar[bool] = True
    default_panels: ClassVar[str] = "diagonal"
    title_text: ClassVar[str] = _("Fator de potência {formula}").format(formula=PF_FORMULA)


class ZteFigure(TransportFigure):
    kind: ClassVar[str] = "w90_zte"
    display_name: ClassVar[str] = _("ZT eletrônico (ZT_e)")
    short_name: ClassVar[str] = "ZT_e"
    description: ClassVar[str] = _("T·Sᵀσ S/κ_e, sem κ_L: não depende de τ nem do vácuo")
    quantity: ClassVar[Quantity] = Quantity(
        "zte", "ZT", "", "ZT_e", tensor=False, tau=False, sub="e,"
    )
    default_panels: ClassVar[str] = "diagonal"
    default_log: ClassVar[bool] = True
    log_floor: ClassVar[float | None] = 1e-4
    title_text: ClassVar[str] = _("{formula} (sem κ_L)").format(formula=ZTE_FORMULA)
    notes_from: ClassVar[tuple[str, ...]] = ("cell", "transport")


class ZtFigure(TransportFigure):
    kind: ClassVar[str] = "w90_zt"
    display_name: ClassVar[str] = _("ZT total")
    short_name: ClassVar[str] = "ZT"
    description: ClassVar[str] = _("T·Sᵀσ S/(κ_e + κ_L), com o κ_L de Slack do bulk")
    quantity: ClassVar[Quantity] = Quantity("zt", "ZT", "", "ZT", tensor=False)
    per_volume: ClassVar[bool] = True
    default_panels: ClassVar[str] = "diagonal"
    needs: ClassVar[tuple[str, ...]] = ("thermo_pw",)
    title_text: ClassVar[str] = ZT_FORMULA  # a formula: no text
    notes_from: ClassVar[tuple[str, ...]] = ("tau", "transport", "thermo")
    own_sections: ClassVar[tuple[tuple[SectionDef, str | None], ...]] = SLACK_SECTIONS

    def param_schema(self, dataset: WannierDataset) -> list[ParamField]:
        unavailable = "" if dataset.has_kappa else no_kappa()
        slack = slack_fields(
            unavailable, mark=False, layer=dataset.is_surface, locked=layer_locked(dataset)
        )
        return [*super().param_schema(dataset), *slack]

    def automatic_values(
        self, dataset: WannierDataset, params: WannierParams, style: PlotStyle
    ) -> dict[str, Any]:
        """Also the layer's automatic thickness (spec 123)."""
        found = super().automatic_values(dataset, params, style)
        return found | layer_automatic(dataset, params)

    def extra_notes(self, dataset: WannierDataset, params: WannierParams) -> list[str]:
        """The directional average missing, and each temperature drawn below θ_a (spec 122 R2)."""
        return slack_notes(dataset, params) + below_theta_notes(dataset, params)


# -- κ_L, bands and DOS ---------------------------------------------------------------------
class KappaLFigure(WannierFigure):
    kind: ClassVar[str] = "w90_kappa_l"
    display_name: ClassVar[str] = _("κ_L (Slack)")
    short_name: ClassVar[str] = "κ_L"
    description: ClassVar[str] = _("Condutividade térmica de rede do bulk pelo modelo de Slack")
    needs: ClassVar[tuple[str, ...]] = ("thermo_pw",)
    notes_from: ClassVar[tuple[str, ...]] = ("bulk", "thermo")
    title_text: ClassVar[str] = _("κ_L de Slack do bulk")
    sections: ClassVar[tuple[tuple[SectionDef, str | None], ...]] = SLACK_SECTIONS

    def param_schema(self, dataset: WannierDataset) -> list[ParamField]:
        unavailable = "" if dataset.has_kappa else no_kappa()
        return [
            *slack_fields(
                unavailable, mark=True, layer=dataset.is_surface, locked=layer_locked(dataset)
            ),
            *color_fields(
                [("kappa_l_color", _("Cor de κ_L")), ("theta_a_color", _("Cor da faixa T < θ_a"))]
            ),
            *common_fields(),
        ]

    def automatic_title(self, dataset: WannierDataset, params: WannierParams) -> str:
        return kappa_l_title(self.title_text, dataset, params)

    def automatic_values(
        self, dataset: WannierDataset, params: WannierParams, style: PlotStyle
    ) -> dict[str, Any]:
        """The title and the layer's automatic thickness (spec 123)."""
        found = super().automatic_values(dataset, params, style)
        return found | layer_automatic(dataset, params)

    def render(
        self, figure: FigureBase, dataset: WannierDataset, params: WannierParams, style: PlotStyle
    ) -> RenderInfo:
        draw_kappa_l(figure, dataset, params, style, self.title(dataset, params))
        return self.info(figure, dataset, params, slack_notes(dataset, params))

    def method(self, dataset: WannierDataset, params: WannierParams) -> tuple[MethodBlock, ...]:
        return kappa_l_method(dataset, params)

    def table(self, dataset: WannierDataset, params: WannierParams) -> PlotTable | None:
        return kappa_l_table(dataset, params)

    def format_coordinates(
        self, x: float, y: float, axes_index: int, dataset: WannierDataset, params: WannierParams
    ) -> str:
        return f"T = {x:.0f} K · κ_L = {y:.4g} W/(m·K)"
