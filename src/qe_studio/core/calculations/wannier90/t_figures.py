"""The Wannier90 figures against T at a fixed energy (spec 127): one sister per transport figure,
drawing the same quantity (formula, unit, sign, surface correction, κ_L, defaults) against T, a curve
per energy μ − E_F of the panel's "Energias".

A sister names its figure in ``sister`` and takes from it what the quantity is
(``TemperatureFigure.__init_subclass__``); what differs is the axis: the energies and the T window in
place of the temperatures and the μ window, no DFT gaps, the title with the energy
(``render_t.py``, ``energies.py``). "ZT total × T" takes κ_L of Slack at each T of the grid and shades
T < θ_a as the κ_L figure does.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from ....i18n import _
from ..base import AxesLimits
from ..params import ParamField, RenderInfo
from .data import WannierDataset
from .direction import chosen_direction, direction_fields
from .energies import chosen_energies, energy_axis, energy_name, energy_text, t_fields
from .figure_base import WannierFigure
from .kappa_layer import layer_automatic, layer_locked
from .kappa_slack import figure_kappa, no_kappa, slack_notes
from .params import SURFACE_FIELD, WannierParams, color_fields, common_fields, slack_fields
from .render_mu import components, surface_notes
from .render_t import draw_t, t_title
from .table import t_table
from .transport_figures import (
    KappaEFigure,
    KFigure,
    PfFigure,
    SeebeckFigure,
    SigmaFigure,
    SigmaSFigure,
    TransportFigure,
    ZteFigure,
    ZtFigure,
)

if TYPE_CHECKING:
    from matplotlib.figure import FigureBase

    from ...plotting.style import PlotStyle
    from ...plotting.table import PlotTable

__all__ = ["T_FIGURES", "TemperatureFigure"]

# What a sister takes from its figure against μ − E_F.
SHARED = (
    "quantity",
    "per_volume",
    "default_panels",
    "default_log",
    "log_floor",
    "notes_from",
    "title_text",
    "needs",
    "own_sections",
)


class TemperatureFigure(TransportFigure):
    """A transport figure against T: ``sister`` is the figure against μ − E_F it mirrors."""

    sister: ClassVar[type[TransportFigure]]
    view_fields: ClassVar[tuple[str, ...]] = ("t_min", "t_max")
    against_t: ClassVar[bool] = True

    def __init_subclass__(cls, **kwargs: Any) -> None:
        sister = cls.__dict__.get("sister")
        if sister is not None:
            for name in SHARED:
                setattr(cls, name, getattr(sister, name))
            cls.display_name = _("{name} × T").format(name=sister.display_name)
            cls.short_name = f"{sister.short_name} × T"
            cls.description = _("{description}, contra T numa energia fixa").format(
                description=sister.description
            )
        super().__init_subclass__(**kwargs)  # the sections, from ``per_volume``

    # -- parameters ---------------------------------------------------------------------------
    def param_schema(self, dataset: WannierDataset) -> list[ParamField]:
        return [*self.transport_schema(dataset), *color_fields([]), *common_fields()]

    def transport_schema(self, dataset: WannierDataset) -> list[ParamField]:
        """The energies, the direction, the panels and the T window; the surface correction."""
        axes = dataset.transport.axes
        __, off = components(axes, self.quantity)
        return [
            *t_fields(
                off_diagonal=bool(off),
                direction=direction_fields(axes),
                known=dataset.fermi is not None,
            ),
            *([SURFACE_FIELD] if self.per_volume else []),
        ]

    def automatic_title(self, dataset: WannierDataset, params: WannierParams) -> str:
        energies, __ = chosen_energies(params.energies, dataset)
        text = self.title_text or self.sister.display_name
        direction, __ = chosen_direction(params, dataset.transport.axes)
        return t_title(text, dataset, energies, self.quantity.tau, direction)

    def window_values(self, dataset: WannierDataset, params: WannierParams) -> dict[str, Any]:
        """The ends of the T window left to the grid."""
        found: dict[str, Any] = {}
        grid = dataset.transport.temperature
        if params.t_min is None:
            found["t_min"] = round(float(grid[0]), 1)
        if params.t_max is None:
            found["t_max"] = round(float(grid[-1]), 1)
        return found

    # -- drawing ------------------------------------------------------------------------------
    def theta_a(self, dataset: WannierDataset, params: WannierParams) -> float | None:
        """θ_a of the range T < θ_a to shade: None, the figure shades none."""
        return None

    def render(
        self, figure: FigureBase, dataset: WannierDataset, params: WannierParams, style: PlotStyle
    ) -> RenderInfo:
        colors = self.series_colors(dataset, params, style)
        __, notes = draw_t(
            figure,
            self.quantity,
            self.values(dataset, params),
            dataset,
            params,
            style,
            colors,
            self.title(dataset, params),
            self.log_floor,
            self.theta_a(dataset, params),
        )
        if self.per_volume:
            notes += surface_notes(dataset, params, zt=self.quantity.key == "zt")
        notes += self.extra_notes(dataset, params)
        return self.info(figure, dataset, params, notes)

    def table(self, dataset: WannierDataset, params: WannierParams) -> PlotTable | None:
        diagonal, off = components(dataset.transport.axes, self.quantity)
        colors = dict.fromkeys((c for __, __, c in diagonal + off), "")  # the CSV has no colors
        return t_table(self.quantity, self.values(dataset, params), dataset, params, colors)

    def summary(self, dataset: WannierDataset, params: WannierParams) -> str:
        energies, __ = chosen_energies(params.energies, dataset)
        grid, known = energy_axis(dataset)
        used = ", ".join(energy_text(grid[e]) for e in energies)
        parts = [f"{energy_name(known)} = {used} eV"]
        if dataset.fermi is not None:
            parts.insert(0, f"E_F = {dataset.fermi:.4f} eV")
        if self.quantity.tau:
            parts.append(f"τ = {dataset.tau_fs:g} fs")
        return " · ".join(parts)

    def apply_limits(
        self, dataset: WannierDataset, params: WannierParams, axes_limits: AxesLimits
    ) -> None:
        """The T window only: each panel's Y stays automatic."""
        if axes_limits:
            params.t_min, params.t_max = axes_limits[0][0]

    def format_coordinates(
        self, x: float, y: float, axes_index: int, dataset: WannierDataset, params: WannierParams
    ) -> str:
        unit = f" {self.quantity.unit}" if self.quantity.unit else ""
        return f"T = {x:.0f} K · {y:.4g}{unit}"


class SeebeckTFigure(TemperatureFigure):
    kind: ClassVar[str] = "w90_seebeck_t"
    sister: ClassVar[type[TransportFigure]] = SeebeckFigure


class SigmaTFigure(TemperatureFigure):
    kind: ClassVar[str] = "w90_sigma_t"
    sister: ClassVar[type[TransportFigure]] = SigmaFigure


class SigmaSTFigure(TemperatureFigure):
    kind: ClassVar[str] = "w90_sigma_s_t"
    sister: ClassVar[type[TransportFigure]] = SigmaSFigure


class KTFigure(TemperatureFigure):
    kind: ClassVar[str] = "w90_k_t"
    sister: ClassVar[type[TransportFigure]] = KFigure


class KappaETFigure(TemperatureFigure):
    kind: ClassVar[str] = "w90_kappa_e_t"
    sister: ClassVar[type[TransportFigure]] = KappaEFigure


class PfTFigure(TemperatureFigure):
    kind: ClassVar[str] = "w90_pf_t"
    sister: ClassVar[type[TransportFigure]] = PfFigure


class ZteTFigure(TemperatureFigure):
    kind: ClassVar[str] = "w90_zte_t"
    sister: ClassVar[type[TransportFigure]] = ZteFigure


class ZtTFigure(TemperatureFigure):
    """κ_L of Slack at each T of the grid, the section "κ_L (Slack)" of the ZT total and the box
    "Marcar T < θ_a": the range shaded, not a note per temperature (R3)."""

    kind: ClassVar[str] = "w90_zt_t"
    sister: ClassVar[type[TransportFigure]] = ZtFigure

    def param_schema(self, dataset: WannierDataset) -> list[ParamField]:
        unavailable = "" if dataset.has_kappa else no_kappa()
        return [
            *self.transport_schema(dataset),
            *color_fields([("theta_a_color", _("Cor da faixa T < θ_a"))]),
            *common_fields(),
            *slack_fields(
                unavailable, mark=True, layer=dataset.is_surface, locked=layer_locked(dataset)
            ),
        ]

    def automatic_values(
        self, dataset: WannierDataset, params: WannierParams, style: PlotStyle
    ) -> dict[str, Any]:
        """Also the layer's automatic thickness (spec 123)."""
        found = super().automatic_values(dataset, params, style)
        return found | layer_automatic(dataset, params)

    def theta_a(self, dataset: WannierDataset, params: WannierParams) -> float | None:
        found = figure_kappa(dataset, params)
        return None if found is None else found.info.theta_a

    def extra_notes(self, dataset: WannierDataset, params: WannierParams) -> list[str]:
        """The 2D approximation or the directional average not used (the T < θ_a range is shaded)."""
        return slack_notes(dataset, params)


T_FIGURES: tuple[WannierFigure, ...] = (
    SeebeckTFigure(),
    SigmaTFigure(),
    SigmaSTFigure(),
    KTFigure(),
    KappaETFigure(),
    PfTFigure(),
    ZteTFigure(),
    ZtTFigure(),
)
