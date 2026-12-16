"""The convergence test as a plot type: the total energy × ``ecutwfc`` or × the k-point mesh."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from matplotlib.figure import FigureBase

from ....i18n import N_, _
from ...plotting.style import PlotStyle
from ...plotting.table import PlotTable
from ...qe.structure import header_formula
from ...sniff import FileKind, FileSniff
from ..base import (
    AxesLimits,
    CalculationModule,
    DetectionResult,
    FileRole,
    FolderListing,
    Method,
    SniffFn,
    output_of,
)
from ..explanations import CONVERGENCE
from ..figure_text import MethodBlock
from ..methods import convergence_method
from ..neighbours import SERIES_OUTPUTS
from ..params import ParamField, RenderInfo, SectionDef, apply_common_config
from ..stamps import stamp_files
from .data import ConvergenceDataset, load_convergence
from .params import SECTION, ConvergenceParams, convergence_fields
from .render import readout, render_convergence
from .series import read_series
from .table import convergence_table

if TYPE_CHECKING:
    from ...config import AppConfig


class ConvergenceModule(CalculationModule[ConvergenceDataset, ConvergenceParams]):
    kind: ClassVar[str] = "convergence"
    badge: ClassVar[str] = "CONV"
    badge_token: ClassVar[str | None] = "scf"  # the colour of its card in "Criar cálculo"
    view_fields: ClassVar[tuple[str, ...]] = ("xmin", "xmax")
    sections: ClassVar[tuple[tuple[SectionDef, str | None], ...]] = (
        (SectionDef(SECTION, N_("Convergência")), "x_axis"),
    )
    display_name: ClassVar[str] = _("Teste de convergência")
    short_name: ClassVar[str] = _("Convergência")
    description: ClassVar[str] = _("Energia total para vários ecutwfc ou malhas de k-points")
    explanation: ClassVar[str] = CONVERGENCE
    plottable: ClassVar[bool] = True
    selectable: ClassVar[bool] = False  # a folder with its outputs/, never files picked one by one
    has_table: ClassVar[bool] = True
    roles: ClassVar[tuple[FileRole, ...]] = (
        FileRole(
            "outputs",
            _("Saídas SCF do teste (pw.x)"),
            output_of(FileKind.PW_OUT, "scf"),
            required=True,
            multiple=True,
            anchor=True,
        ),
        FileRole(
            "inputs", _("Entradas SCF do teste (pw.x)"), output_of(FileKind.PW_IN), multiple=True
        ),
    )

    def match(
        self,
        listing: FolderListing,
        sniffs: dict[Path, FileSniff],
        sniff: SniffFn,
        forced: dict[str, list[Path]] | None = None,
    ) -> DetectionResult | None:
        """The series of ``outputs/`` and ``inputs/``, which ``listing`` does not have. Its runs still
        going are in the result: a change in one of them is a change of the plot."""
        series = read_series(listing.folder, sniff)
        if series is None:
            return None
        files = {"outputs": series.outputs}
        if series.inputs:
            files["inputs"] = series.inputs
        return DetectionResult(self, listing.folder, files, dict.fromkeys(files, Method.CONTENT))

    def load(self, result: DetectionResult, sniff: SniffFn) -> ConvergenceDataset:
        return load_convergence(result, sniff)

    def read_stamps(self, result: DetectionResult, dataset: ConvergenceDataset) -> dict[str, int]:
        """``outputs/`` itself too: its date changes when the job adds an output."""
        folder = result.folder / SERIES_OUTPUTS
        return {**super().read_stamps(result, dataset), **stamp_files([folder])}

    # -- plotting ------------------------------------------------------------------------------
    def default_params(self, config: AppConfig, dataset: ConvergenceDataset) -> ConvergenceParams:
        params = ConvergenceParams()
        apply_common_config(params, config)
        params.figure_height = round(params.figure_height * 1.5, 2)  # two panels by default
        return params

    def param_schema(self, dataset: ConvergenceDataset) -> list[ParamField]:
        return convergence_fields(dataset.by_mesh)

    def apply_limits(
        self, dataset: ConvergenceDataset, params: ConvergenceParams, axes_limits: AxesLimits
    ) -> None:
        """The X range only: Y stays automatic in each panel."""
        params.xmin, params.xmax = axes_limits[0][0]

    def format_coordinates(
        self,
        x: float,
        y: float,
        axes_index: int,
        dataset: ConvergenceDataset,
        params: ConvergenceParams,
    ) -> str:
        return readout(x, dataset)

    def table(self, dataset: ConvergenceDataset, params: ConvergenceParams) -> PlotTable:
        return convergence_table(dataset)

    def method(
        self, dataset: ConvergenceDataset, params: ConvergenceParams
    ) -> tuple[MethodBlock, ...]:
        return convergence_method(dataset, params)

    def formula(self, dataset: ConvergenceDataset) -> str | None:
        return header_formula(dataset.points[0].output)

    def render(
        self,
        figure: FigureBase,
        dataset: ConvergenceDataset,
        params: ConvergenceParams,
        style: PlotStyle,
    ) -> RenderInfo:
        return render_convergence(figure, dataset, params, style)
