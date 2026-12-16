"""The figure of a convergence test: the total energy and, under it, |ΔE| from each point to the next."""

from __future__ import annotations

from matplotlib.axes import Axes
from matplotlib.figure import FigureBase
from matplotlib.lines import Line2D

from ....i18n import _, ngettext
from ...plotting.draw import (
    DASHED,
    add_legend,
    empty_panel,
    finish,
    positive_for_log,
    stacked_axes,
    style_axes,
    tight,
)
from ...plotting.style import PlotStyle
from ..params import RenderInfo
from ..readout import signed
from .criterion import converged_index, plain_number
from .data import ConvergenceDataset
from .params import ConvergenceParams

ONE_POINT = _("São necessários pelo menos dois pontos para calcular |ΔE|.")
MARGIN = 0.05  # of the cutoffs' range, at each side
SLANTED = 8  # more meshes than this are written at an angle


def render_convergence(
    figure: FigureBase, dataset: ConvergenceDataset, params: ConvergenceParams, style: PlotStyle
) -> RenderInfo:
    axes = stacked_axes(figure, style, 2 if params.show_delta else 1)
    handles = _energy(axes[0], dataset, params, style)
    if params.show_delta:
        add_legend(axes[1], params, _delta(axes[1], dataset, params, style))
    _x_axis(axes[-1], dataset, params)
    finish(figure, axes[0], params, handles)
    tight(figure)  # again: the panels' new size may give the long energies one more decimal
    return RenderInfo(axes[0].get_xlim(), axes[0].get_ylim(), summary(dataset, params))


def _line(ax: Axes, x: list[float], y: list[float], color: str, params: ConvergenceParams) -> None:
    size = max(3.0, params.line_width * 3)
    ax.plot(x, y, color=color, lw=params.line_width, marker="o", markersize=size, zorder=3)


def _energy(
    ax: Axes, dataset: ConvergenceDataset, params: ConvergenceParams, style: PlotStyle
) -> list[Line2D]:
    _line(ax, dataset.positions, dataset.energies, params.energy_color, params)
    ax.ticklabel_format(axis="y", style="plain", useOffset=False)
    ax.set_ylabel(_("Energia total (Ry)"))
    style_axes(ax, style)
    if not params.show_line:
        return []
    index = converged_index(dataset.deltas, params.tolerance)
    if index is None:  # nothing to draw: the legend only says so
        return [Line2D([], [], ls="none", label=verdict(dataset, params))]
    color = params.threshold_color
    ax.axhline(dataset.energies[index], color=color, lw=1.0, ls=DASHED, zorder=2)
    return [Line2D([], [], color=color, lw=1.0, ls=DASHED, label=verdict(dataset, params))]


def _delta(
    ax: Axes, dataset: ConvergenceDataset, params: ConvergenceParams, style: PlotStyle
) -> list[Line2D]:
    if not dataset.deltas:
        empty_panel(ax, ONE_POINT, style)
        return []
    ax.set_yscale("log")
    sizes = positive_for_log([abs(delta) for delta in dataset.deltas])
    _line(ax, dataset.positions[1:], sizes, params.delta_color, params)
    ax.set_ylabel("|ΔE| (Ry)")
    style_axes(ax, style)
    if not params.show_line:
        return []
    color = params.threshold_color
    ax.axhline(params.tolerance, color=color, lw=1.0, ls=DASHED, zorder=2)
    label = _("Tolerância: {value} Ry").format(value=plain_number(params.tolerance))
    return [Line2D([], [], color=color, lw=1.0, ls=DASHED, label=label)]


def _x_axis(bottom: Axes, dataset: ConvergenceDataset, params: ConvergenceParams) -> None:
    """The ticks and the limits, shared by both panels."""
    x = dataset.positions
    if dataset.by_mesh:
        bottom.set_xlabel(_("Malha de k-points"))
        slanted = len(x) > SLANTED
        bottom.set_xticks(
            x, dataset.labels, rotation=45 if slanted else 0, ha="right" if slanted else "center"
        )
        margin = 0.5
    else:
        bottom.set_xlabel("ecutwfc (Ry)")
        margin = (x[-1] - x[0]) * MARGIN or 1.0
    low = params.xmin if params.xmin is not None else x[0] - margin
    high = params.xmax if params.xmax is not None else x[-1] + margin
    bottom.set_xlim(low, high if high > low else low + 1)


def verdict(dataset: ConvergenceDataset, params: ConvergenceParams) -> str:
    """``Convergido em 90 Ry``, or that the last step is still over the tolerance."""
    index = converged_index(dataset.deltas, params.tolerance)
    if index is None:
        return _("Não convergiu com |ΔE| ≤ {value} Ry").format(value=plain_number(params.tolerance))
    return _("Convergido em {value}").format(value=dataset.labels[index])


def summary(dataset: ConvergenceDataset, params: ConvergenceParams) -> str:
    count = len(dataset.points)
    parts = [ngettext("{count} ponto", "{count} pontos", count).format(count=count)]
    if dataset.deltas:
        parts.append(verdict(dataset, params))
        parts.append(_("último |ΔE| = {delta:.1e} Ry").format(delta=abs(dataset.deltas[-1])))
    return " · ".join(parts)


def readout(x: float, dataset: ConvergenceDataset) -> str:
    """The point nearest to ``x``: ``90 Ry · E = −1802.346268 Ry · |ΔE| = 1.1e-03 Ry``."""
    positions = dataset.positions
    index = min(range(len(positions)), key=lambda i: abs(positions[i] - x))
    text = f"{dataset.labels[index]} · E = {signed(dataset.energies[index], '.6f')} Ry"
    if index == 0:
        return text
    return f"{text} · |ΔE| = {abs(dataset.deltas[index - 1]):.1e} Ry"
