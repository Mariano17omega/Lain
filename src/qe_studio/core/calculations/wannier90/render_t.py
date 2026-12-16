"""The transport figures against T at a fixed energy (spec 127 R2, R3): the sisters of the figures
against μ − E_F (``render_mu.py``), with the axes swapped:

- one energy: a panel of the diagonal components and, with ``panels = "both"``, one of the
  off-diagonal ones (dashed);
- several: one panel per diagonal component, a curve per energy on the ramp of the temperatures (the
  off-diagonal ones are left out, with a note);
- along a direction n (spec 124): one panel of ``n̂ᵀT n̂``, a curve per energy;
- no DFT gaps (the X axis is T): an energy inside one is a note, its curve zero where BoltzWann is;
  the ZT total's range T < θ_a shaded as in the κ_L figure (``render_kappa.mark_extrapolation``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import FigureBase

from ....i18n import _
from ...plotting.draw import empty_panel, style_axes
from ...plotting.style import PlotStyle
from .direction import Direction, chosen_direction
from .energies import chosen_energies, energy_axis, energy_name, energy_text, gap_notes
from .params import WannierParams
from .render_kappa import mark_extrapolation
from .render_mu import (
    DASHED,
    Curve,
    Panel,
    Quantity,
    components,
    finish_row,
    log_bottom,
    panel_values,
    ramp,
    row_axes,
)

if TYPE_CHECKING:
    from .data import WannierDataset

__all__ = ["draw_t", "t_panels", "t_title", "t_window", "where"]

T_LABEL = "T (K)"


def row(values: np.ndarray, quantity: Quantity, i: int, j: int, e: int) -> np.ndarray:
    """The component ``ij`` at the ``e``-th μ, against T."""
    return values[e, :, i, j] if quantity.tensor else values[e, :, i]


def where(ds: WannierDataset, e: int) -> str:
    """The CSV column's suffix of the ``e``-th μ: ``μ−E_F=0 eV`` (``μ=… eV`` without E_F)."""
    grid, known = energy_axis(ds)
    name = "μ−E_F" if known else "μ"
    return f"{name}={energy_text(grid[e])} eV"


def legend(ds: WannierDataset, e: int) -> str:
    grid, __ = energy_axis(ds)
    return f"{energy_text(grid[e])} eV"


def t_title(
    text: str,
    ds: WannierDataset,
    energies: list[int],
    tau: bool,
    direction: Direction | None = None,
) -> str:
    """The title when the user typed none: ``render_mu.auto_title`` with the energy in place of the
    temperature."""
    grid, known = energy_axis(ds)
    parts = []
    if len(energies) == 1:
        parts.append(f"{energy_name(known)} = {energy_text(grid[energies[0]])} eV")
    if tau:
        parts.append(f"τ = {ds.tau_fs:g} fs")
    if direction is not None:
        parts.append(f"n = {direction.text}")
    return f"{text} — {', '.join(parts)}" if parts else text


def t_window(ds: WannierDataset, params: WannierParams) -> tuple[float, float]:
    """The T drawn: ``t_min`` and ``t_max``, the grid's ends when left empty."""
    grid = ds.transport.temperature
    lo = params.t_min if params.t_min is not None else float(grid[0])
    hi = params.t_max if params.t_max is not None else float(grid[-1])
    return lo, hi


def t_panels(
    quantity: Quantity,
    values: np.ndarray,
    ds: WannierDataset,
    params: WannierParams,
    colors: dict[str, str],
    energies: list[int],
) -> tuple[list[Panel], list[str]]:
    """What each panel draws and the notes; the CSV (``table.t_table``) takes the same curves."""
    direction, notes = chosen_direction(params, ds.transport.axes)
    shades = ramp(len(energies))
    if direction is not None:
        curves = tuple(
            Curve(values[e, :], legend(ds, e), shade, direction.csv, where(ds, e))
            for e, shade in zip(energies, shades, strict=True)
        )
        return [Panel(curves, "", params.y_log, quantity.along_label)], notes
    diagonal, off = components(ds.transport.axes, quantity)
    hidden = set(params.hidden_series)
    if len(energies) == 1:
        e = energies[0]
        diag = tuple(
            Curve(row(values, quantity, i, j, e), quantity.label(c), colors[c], c, where(ds, e))
            for i, j, c in diagonal
            if c not in hidden
        )
        panels = [Panel(diag, _("diagonais"), params.y_log)]
        if off and params.panels == "both":
            dashed = tuple(
                Curve(
                    row(values, quantity, i, j, e),
                    quantity.label(c),
                    colors[c],
                    c,
                    where(ds, e),
                    True,
                )
                for i, j, c in off
                if c not in hidden
            )
            panels.append(Panel(dashed, _("fora da diagonal"), False))
        return [p for p in panels if p.curves], notes
    if off and params.panels == "both":
        notes.append(_("Várias energias: só as componentes diagonais"))
    panels = []
    for i, j, c in diagonal:
        if c in hidden:
            continue
        curves = tuple(
            Curve(row(values, quantity, i, j, e), legend(ds, e), shade, c, where(ds, e))
            for e, shade in zip(energies, shades, strict=True)
        )
        panels.append(Panel(curves, quantity.label(c), params.y_log))
    return panels, notes


def draw_t(
    figure: FigureBase,
    quantity: Quantity,
    values: np.ndarray | None,
    ds: WannierDataset,
    params: WannierParams,
    style: PlotStyle,
    colors: dict[str, str],
    title: str,
    floor: float | None = None,
    theta_a: float | None = None,
) -> tuple[list[Axes], list[str]]:
    """Draw the figure under ``title``; the axes and the notes. ``theta_a``: the range T < θ_a is
    shaded (the ZT total's, with "Marcar T < θ_a")."""
    energies, notes = chosen_energies(params.energies, ds)
    notes += gap_notes(ds, energies)
    if values is None:
        ax = row_axes(figure, style, 1)[0]
        empty_panel(ax, _("Sem κ_L (thermo_pw e bulk): sem ZT total"), style)
        figure.suptitle(title, fontsize=params.font_size * 1.1)
        return [ax], notes
    panels, more = t_panels(quantity, values, ds, params, colors, energies)
    notes += more
    if not panels:
        ax = row_axes(figure, style, 1)[0]
        empty_panel(ax, _("Todas as componentes estão ocultas"), style)
        return [ax], notes
    temperatures = ds.transport.temperature
    span = t_window(ds, params)
    axes = row_axes(figure, style, len(panels))
    for ax, panel in zip(axes, panels, strict=True):
        bottom = log_bottom(panel.curves, floor) if panel.log else None
        for curve in panel.curves:
            ax.plot(
                temperatures,
                panel_values(curve.values, panel.log, bottom),
                color=curve.color,
                lw=params.line_width,
                ls=DASHED if curve.dashed else "-",
                label=curve.label,
                zorder=3,
            )
        if panel.log:
            ax.set_yscale("log")
            if bottom is not None:
                ax.set_ylim(bottom=bottom)
        else:
            ax.axhline(0.0, color=style.grid, lw=0.8, zorder=1)
            ax.ticklabel_format(axis="y", style="sci", scilimits=(-3, 4), useMathText=True)
        ax.set_ylabel(panel.ylabel or quantity.axis_label)
        ax.set_xlabel(T_LABEL)
        ax.set_title(panel.title, fontsize=params.font_size)
        if span[1] > span[0]:
            ax.set_xlim(*span)
        if theta_a is not None:
            mark_extrapolation(ax, theta_a, span, params, style)
        style_axes(ax, style)
    finish_row(figure, axes, params, title)
    return axes, notes
