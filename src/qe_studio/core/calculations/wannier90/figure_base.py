"""The base of the Wannier90 figures (spec 114 R1): one module (one ``kind``) per figure, so each has
its tab, its ``<kind>.plot``, its export and its panel, all drawing from one ``WannierDataset``.

The title without one typed is ``automatic_title``: the figure draws it and the panel shows it in
"Título" (``automatic_values``, spec 121). The one button of their panels, "Salvar grandezas" of the
κ_L and ZT total figures, is ``run_action`` (spec 122).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, cast

from ....i18n import _
from ...analysis.level_of_theory import element
from ...qe.structure import format_formula
from ..base import CalculationModule, DetectionResult, FileRole, SniffFn
from ..info import Wannier90Module
from ..params import RenderInfo, apply_common_config
from .data import WannierDataset, load_wannier
from .explanations import EXPLANATIONS
from .kappa_layer import layer_locked
from .params import WannierParams
from .quantities import save_quantities

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import FigureBase

    from ...config import AppConfig
    from ...plotting.style import PlotStyle
    from ..base import Stores

__all__ = ["WannierFigure"]


class WannierFigure(CalculationModule[WannierDataset, WannierParams]):
    badge: ClassVar[str] = "W90"
    badge_token: ClassVar[str | None] = "w90"
    plottable: ClassVar[bool] = True
    selectable: ClassVar[bool] = False  # made from the Wannier90 detection, never mapped by hand
    has_table: ClassVar[bool] = True
    sources_label: ClassVar[str] = _("Pastas do Wannier90…")
    # The files of the Wannier90 module, none an anchor: listed in "Arquivos", never detected alone.
    roles: ClassVar[tuple[FileRole, ...]] = tuple(
        replace(role, anchor=False) for role in Wannier90Module.roles
    )
    # The sources without which "Gerar gráfico" does not open the figure (spec 114 R3.3).
    needs: ClassVar[tuple[str, ...]] = ()
    # The groups of the diagnostics the figure shows as notes (``diagnostics.GROUPS``).
    notes_from: ClassVar[tuple[str, ...]] = ()
    # The title without one typed (the quantity; the temperature and τ are added).
    title_text: ClassVar[str] = ""

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if "kind" in cls.__dict__:
            cls.explanation = EXPLANATIONS.get(cls.kind, "")

    # -- data ---------------------------------------------------------------------------------
    def load(self, result: DetectionResult, sniff: SniffFn) -> WannierDataset:
        return load_wannier(result, sniff)

    def load_cached(self, result: DetectionResult, sniff: SniffFn) -> WannierDataset:
        return load_wannier(result, sniff)  # cached already, once for every figure

    def formula(self, dataset: WannierDataset) -> str | None:
        """Of the cell of the ``.win``."""
        try:
            labels, __ = dataset.win.atoms()
        except ValueError:
            return None
        return format_formula(Counter(element(label) for label in labels))

    def read_stamps(self, result: DetectionResult, dataset: WannierDataset) -> dict[str, int]:
        return dict(dataset.stamps)  # the other folders' files too, as the cached dataset read them

    # -- parameters ---------------------------------------------------------------------------
    def default_params(self, config: AppConfig, dataset: WannierDataset) -> WannierParams:
        params = WannierParams()
        apply_common_config(params, config)
        params.surface_correction = dataset.is_surface and dataset.surface is not None
        params.layer_2d = bool(
            layer_locked(dataset)
        )  # else the folder's choice (``stored_params``)
        self.adjust_defaults(params, dataset, config)
        return params

    def adjust_defaults(
        self, params: WannierParams, dataset: WannierDataset, config: AppConfig
    ) -> None:
        """The figure's own defaults over the shared ones."""

    def stored_params(self, dataset: WannierDataset, stores: Stores) -> dict[str, Any]:
        """ "Usar aproximação 2D" of the folder (spec 149); fixed by the thermo_pw of a layer."""
        if stores.memory is None or not dataset.is_surface or layer_locked(dataset):
            return {}
        return {"layer_2d": bool(stores.memory.use_2d(dataset.folder))}

    def save_stored(
        self, dataset: WannierDataset, params: WannierParams, name: str, stores: Stores
    ) -> None:
        if name == "layer_2d" and stores.memory is not None:
            stores.memory.set_use_2d(dataset.folder, params.layer_2d)

    def series_colors(
        self, dataset: WannierDataset, params: WannierParams, style: PlotStyle
    ) -> dict[str, str]:
        return {}

    def automatic_title(self, dataset: WannierDataset, params: WannierParams) -> str:
        """The title the figure has when none is typed: the panel shows it in "Título" (spec 121)."""
        return self.title_text or self.display_name

    def title(self, dataset: WannierDataset, params: WannierParams) -> str:
        return params.title.strip() or self.automatic_title(dataset, params)

    def automatic_values(
        self, dataset: WannierDataset, params: WannierParams, style: PlotStyle
    ) -> dict[str, Any]:
        found = super().automatic_values(dataset, params, style)
        if not params.title.strip():
            found["title"] = self.automatic_title(dataset, params)
        return found

    def run_action(
        self, name: str, dataset: WannierDataset, params: WannierParams, folder: Path
    ) -> Path:
        """ "Salvar grandezas" (``slack_fields``): the quantities of κ_L in ``plots/``."""
        if name != "save_quantities":
            raise ValueError(name)
        return save_quantities(dataset, params, folder)

    # -- drawing ------------------------------------------------------------------------------
    def notes(self, dataset: WannierDataset) -> list[str]:
        """What could not be read, the run's convergence (spec 125), the figure's diagnostics and
        the sources that are missing."""
        groups = dataset.groups
        names = ("read", "convergence", *self.notes_from, "missing")
        return [line for name in names for line in groups.get(name, ())]

    def summary(self, dataset: WannierDataset, params: WannierParams) -> str:
        parts = []
        if dataset.fermi is not None:
            parts.append(f"E_F = {dataset.fermi:.4f} eV")
        parts.append(f"τ = {dataset.tau_fs:g} fs")
        return " · ".join(parts)

    def info(
        self, figure: FigureBase, dataset: WannierDataset, params: WannierParams, notes: list[str]
    ) -> RenderInfo:
        xlim, ylim = (0.0, 1.0), (0.0, 1.0)
        axes = cast("list[Axes]", figure.axes)  # the stubs type it as one Axes
        if axes:
            (x0, x1), (y0, y1) = axes[0].get_xlim(), axes[0].get_ylim()
            xlim, ylim = (float(x0), float(x1)), (float(y0), float(y1))
        every = list(dict.fromkeys([*notes, *self.notes(dataset)]))
        return RenderInfo(xlim, ylim, self.summary(dataset, params), tuple(every))


# -- the transport figures, against μ − E_F -------------------------------------------------
