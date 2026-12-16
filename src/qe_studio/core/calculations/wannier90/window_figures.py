"""The Wannier90 figures over an energy window (spec 114 R1, spec 121): the bands DFT × Wannier90
and the DOS of BoltzWann, against E − E_F, the outer window by default.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any, ClassVar

from ....i18n import _
from ..base import AxesLimits
from ..figure_text import MethodBlock
from ..params import ParamField, RenderInfo, SectionDef
from .data import WannierDataset
from .figure_base import WannierFigure
from .methods import dos_method, w90_bands_method
from .params import (
    SECTION_DOS,
    SECTION_W90_BANDS,
    WannierParams,
    color_fields,
    common_fields,
    curve_fields,
    window_fields,
)
from .render_bands import draw_bands, draw_dos
from .table import bands_table, dos_table

if TYPE_CHECKING:
    from matplotlib.figure import FigureBase

    from ...config import AppConfig
    from ...plotting.style import PlotStyle
    from ...plotting.table import PlotTable

__all__ = ["BandsFigure", "DosFigure", "WindowFigure"]

OUTSIDE_LEGEND_WIDTH = 1.5  # the bands figure, its legend beside the axes (spec 121)


class WindowFigure(WannierFigure):
    """The bands and the DOS: an energy window (E − E_F), the outer window by default."""

    view_fields: ClassVar[tuple[str, ...]] = ("emin", "emax")

    def adjust_defaults(
        self, params: WannierParams, dataset: WannierDataset, config: AppConfig
    ) -> None:
        window = dataset.outer_window
        lo, hi = window if window is not None else (config.plot.energy_min, config.plot.energy_max)
        params.emin, params.emax = round(lo, 3), round(hi, 3)

    def finish(self, figure: FigureBase, ax: Any, params: WannierParams, title: str) -> None:
        from ...plotting.draw import finish

        finish(figure, ax, replace(params, title=title))

    def format_coordinates(
        self, x: float, y: float, axes_index: int, dataset: WannierDataset, params: WannierParams
    ) -> str:
        return f"x = {x:.4g} · E = {y:+.3f} eV"


class BandsFigure(WindowFigure):
    kind: ClassVar[str] = "w90_bands"
    display_name: ClassVar[str] = _("Bandas DFT × Wannier90")
    short_name: ClassVar[str] = _("Bandas")
    description: ClassVar[str] = _("As bandas do Wannier90 sobre as do DFT (bands.x)")
    sections: ClassVar[tuple[tuple[SectionDef, str | None], ...]] = ((SECTION_W90_BANDS, "x_axis"),)
    notes_from: ClassVar[tuple[str, ...]] = ("fermi", "bands")
    title_text: ClassVar[str] = _("Bandas DFT × Wannier90")

    def adjust_defaults(
        self, params: WannierParams, dataset: WannierDataset, config: AppConfig
    ) -> None:
        super().adjust_defaults(params, dataset, config)
        # ~200 bands leave "best" no room: beside the axes, as the script (``bbox_to_anchor``).
        params.legend_loc, params.legend_frame = "outside", True
        params.figure_width = round(params.figure_width * OUTSIDE_LEGEND_WIDTH, 2)

    def param_schema(self, dataset: WannierDataset) -> list[ParamField]:
        extra = [
            ParamField(
                "mark_spurious",
                _("Marcar estados espúrios"),
                "w90_bands",
                "bool",
                tooltip=_(
                    "× num estado do Wannier90 sem estado DFT a menos de 50 meV, procurado na "
                    "janela congelada e em ±2 eV, em cada ponto k do caminho DFT (só nos pontos "
                    "de alta simetria quando os caminhos diferem ou falta a pasta de bandas)"
                ),
            ),
            ParamField(
                "mark_unmatched",
                _("Marcar DFT sem par Wannier90"),
                "w90_bands",
                "bool",
                tooltip=_(
                    "Quadrado num estado DFT da janela congelada que o Wannier90 não reproduz "
                    "(nenhum estado a menos de 50 meV), em cada ponto k do caminho DFT"
                ),
            ),
        ]
        colors = [
            ("w90_color", _("Cor do Wannier90")),
            ("dft_color", _("Cor do DFT")),
            ("spurious_color", _("Cor dos espúrios")),
            ("unmatched_color", _("Cor dos DFT sem par")),
            ("frozen_color", _("Cor da janela congelada")),
            ("outer_color", _("Cor da janela externa")),
            ("gap_color", _("Cor dos gaps")),
        ]
        return [
            *window_fields("w90_bands", extra),
            *color_fields(colors),
            *curve_fields(),
            *common_fields(),
        ]

    def automatic_values(
        self, dataset: WannierDataset, params: WannierParams, style: PlotStyle
    ) -> dict[str, Any]:
        """The title and, left empty, the DFT color: the text's."""
        found = super().automatic_values(dataset, params, style)
        if not params.dft_color:
            found["dft_color"] = style.text
        return found

    def render(
        self, figure: FigureBase, dataset: WannierDataset, params: WannierParams, style: PlotStyle
    ) -> RenderInfo:
        ax, notes = draw_bands(figure, dataset, params, style)
        self.finish(figure, ax, params, self.title(dataset, params))
        return self.info(figure, dataset, params, notes)

    def method(self, dataset: WannierDataset, params: WannierParams) -> tuple[MethodBlock, ...]:
        return w90_bands_method(dataset, params)

    def table(self, dataset: WannierDataset, params: WannierParams) -> PlotTable | None:
        return bands_table(dataset, params)

    def apply_limits(
        self, dataset: WannierDataset, params: WannierParams, axes_limits: AxesLimits
    ) -> None:
        if axes_limits:
            params.emin, params.emax = axes_limits[0][1]


class DosFigure(WindowFigure):
    kind: ClassVar[str] = "w90_dos"
    display_name: ClassVar[str] = _("DOS do BoltzWann")
    short_name: ClassVar[str] = "DOS"
    description: ClassVar[str] = _("A DOS do BoltzWann e, com a PDOS, a DOS total do projwfc")
    sections: ClassVar[tuple[tuple[SectionDef, str | None], ...]] = ((SECTION_DOS, "x_axis"),)
    notes_from: ClassVar[tuple[str, ...]] = ("fermi", "dos")
    title_text: ClassVar[str] = _("DOS do BoltzWann")

    def param_schema(self, dataset: WannierDataset) -> list[ParamField]:
        extra = [ParamField("show_projwfc", _("DOS do projwfc"), "w90_dos", "bool")]
        colors = [
            ("w90_color", _("Cor da DOS alargada")),
            ("projwfc_color", _("Cor do projwfc")),
            ("frozen_color", _("Cor da janela congelada")),
            ("outer_color", _("Cor da janela externa")),
            ("gap_color", _("Cor dos gaps")),
        ]
        return [*window_fields("w90_dos", extra), *color_fields(colors), *common_fields()]

    def render(
        self, figure: FigureBase, dataset: WannierDataset, params: WannierParams, style: PlotStyle
    ) -> RenderInfo:
        ax, notes = draw_dos(figure, dataset, params, style)
        self.finish(figure, ax, params, self.title(dataset, params))
        return self.info(figure, dataset, params, notes)

    def method(self, dataset: WannierDataset, params: WannierParams) -> tuple[MethodBlock, ...]:
        return dos_method(dataset, params)

    def table(self, dataset: WannierDataset, params: WannierParams) -> PlotTable | None:
        return dos_table(dataset, params)

    def apply_limits(
        self, dataset: WannierDataset, params: WannierParams, axes_limits: AxesLimits
    ) -> None:
        if axes_limits:
            params.emin, params.emax = axes_limits[0][0]

    def format_coordinates(
        self, x: float, y: float, axes_index: int, dataset: WannierDataset, params: WannierParams
    ) -> str:
        return f"E = {x:+.3f} eV · DOS = {y:.4g}"


# The order "Gerar gráfico" opens them in (the spec's table).
