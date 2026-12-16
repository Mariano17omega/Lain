"""The curves of the Wannier90 figures as columns (spec 114 R1.5, spec 32 R4): what each figure
draws, whole, with the surface correction when it is on. The column names are file data, not
interface: they do not follow the language (spec 55 R2)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from ...plotting.table import Column, PlotTable
from .energies import chosen_energies
from .params import WannierParams, chosen_temperatures
from .render_bands import dft_reference, dos_curves, path_axis
from .render_kappa import slack_curve
from .render_mu import Quantity, mu_axis, mu_panels
from .render_t import t_panels

if TYPE_CHECKING:
    from .data import WannierDataset

__all__ = ["bands_table", "dos_table", "kappa_l_table", "mu_table", "t_table"]

DOS_UNIT = "estados/eV"


def mu_table(
    quantity: Quantity,
    values: np.ndarray | None,
    ds: WannierDataset,
    params: WannierParams,
    colors: dict[str, str],
) -> PlotTable:
    """μ (relative to E_F when known), then one column per curve drawn: ``S_xx 300 K (μV/K)``."""
    mu, __, known = mu_axis(ds)
    columns = [Column("μ − E_F (eV)" if known else "μ (eV)", mu)]
    if values is None:
        return PlotTable.of(columns)
    temperatures, __ = chosen_temperatures(params.temperatures, ds.transport.temperature)
    unit = f" ({quantity.unit})" if quantity.unit else ""
    panels, __ = mu_panels(quantity, values, ds, params, colors, temperatures)
    for panel in panels:
        for curve in panel.curves:
            name = f"{quantity.csv}_{curve.component} {curve.where}{unit}"
            columns.append(Column(name, curve.values))
    return PlotTable.of(columns)


def t_table(
    quantity: Quantity,
    values: np.ndarray | None,
    ds: WannierDataset,
    params: WannierParams,
    colors: dict[str, str],
) -> PlotTable:
    """The figures against T (spec 127 R4): T, then one column per curve drawn,
    ``S_xx μ−E_F=0 eV (μV/K)``."""
    columns = [Column("T (K)", ds.transport.temperature)]
    if values is None:
        return PlotTable.of(columns)
    energies, __ = chosen_energies(params.energies, ds)
    unit = f" ({quantity.unit})" if quantity.unit else ""
    panels, __ = t_panels(quantity, values, ds, params, colors, energies)
    for panel in panels:
        for curve in panel.curves:
            name = f"{quantity.csv}_{curve.component} {curve.where}{unit}"
            columns.append(Column(name, curve.values))
    return PlotTable.of(columns)


def bands_table(ds: WannierDataset, params: WannierParams) -> PlotTable:
    """The Wannier90 bands (one block) and the DFT ones (another), E − E_F, on the same path; a set
    hidden in the figure is not in the table (spec 121)."""
    path = path_axis(ds)
    ref = ds.fermi or 0.0
    columns: list[Column] = []
    if params.show_w90 and ds.w90_bands is not None and path.w90 is not None:
        columns.append(Column(f"k Wannier90 ({path.unit})", path.w90))
        columns += [
            Column(f"Wannier90 banda {n + 1} (eV)", energies)
            for n, energies in enumerate(ds.w90_bands.energies - ref)
        ]
    if params.show_dft and ds.dft is not None and path.dft is not None:
        dft_ref = dft_reference(ds)
        columns.append(Column(f"k DFT ({path.unit})", path.dft))
        columns += [
            Column(f"DFT banda {n + 1} (eV)", energies)
            for n, energies in enumerate(ds.dft.energies - dft_ref)
        ]
    return PlotTable.of(columns)


def dos_table(ds: WannierDataset, params: WannierParams) -> PlotTable:
    curves = dos_curves(ds, params)
    columns: list[Column] = []
    if curves.boltzwann is not None:
        energy, values, __ = curves.boltzwann
        columns += [Column("E − E_F (eV)", energy), Column(f"BoltzWann ({DOS_UNIT})", values)]
    if curves.broadened is not None:
        columns.append(Column(f"BoltzWann alargada ({DOS_UNIT})", curves.broadened[1]))
    if curves.projwfc is not None:
        energy, values, __ = curves.projwfc
        columns += [
            Column("E − E_F projwfc (eV)", energy),
            Column(f"projwfc DOS total ({DOS_UNIT})", values),
        ]
    return PlotTable.of(columns)


def kappa_l_table(ds: WannierDataset, params: WannierParams) -> PlotTable:
    """The curve drawn: κ_L by the panel's average (spec 122)."""
    curve = slack_curve(ds, params)
    if curve is None:
        return PlotTable.of([])
    temperatures, values = curve
    return PlotTable.of([Column("T (K)", temperatures), Column("κ_L (W/(m·K))", values)])
