"""Drawing helpers shared by calculation modules."""

from __future__ import annotations

import math
from typing import cast

from matplotlib.axes import Axes
from matplotlib.figure import Figure, FigureBase

from ..calculations.params import LEGEND_SCALE, CommonParams
from .style import PlotStyle

DASHED = (0, (5, 3))  # threshold lines
MAX_TICKS = 20  # integer X ticks are thinned above this many


def new_axes(figure: FigureBase, style: PlotStyle) -> Axes:
    figure.clear()
    figure.set_facecolor(style.figure_bg)
    ax = figure.add_subplot()
    ax.set_facecolor(style.axes_bg)
    return ax


def stacked_axes(figure: FigureBase, style: PlotStyle, rows: int) -> list[Axes]:
    """``rows`` panels sharing the X axis (inner tick labels hidden), top to bottom."""
    figure.clear()
    figure.set_facecolor(style.figure_bg)
    axes = figure.subplots(rows, 1, sharex=True, squeeze=False)[:, 0]
    for ax in axes:
        ax.set_facecolor(style.axes_bg)
    return list(axes)


def side_axes(figure: FigureBase, style: PlotStyle, columns: int) -> list[Axes]:
    """``columns`` panels side by side sharing both axes (inner tick labels hidden)."""
    figure.clear()
    figure.set_facecolor(style.figure_bg)
    axes = figure.subplots(1, columns, sharex=True, sharey=True, squeeze=False)[0]
    for ax in axes:
        ax.set_facecolor(style.axes_bg)
    return list(axes)


def bands_dos_axes(figure: FigureBase, style: PlotStyle, ratios: tuple[float, float]) -> list[Axes]:
    """Two panels side by side sharing the Y axis (the energy of bands + DOS), widths in
    ``ratios``, no space between them (``finish_joined`` keeps it so)."""
    figure.clear()
    figure.set_facecolor(style.figure_bg)
    axes = figure.subplots(
        1, 2, sharey=True, gridspec_kw={"width_ratios": list(ratios), "wspace": 0}
    )
    for ax in axes:
        ax.set_facecolor(style.axes_bg)
    return list(axes)


def tight(figure: FigureBase) -> None:
    """``tight_layout`` of a whole figure. A ``SubFigure`` (a cell of a grid, spec 23) has none: the
    grid fits each cell itself (``cell_layout.fit_cell``)."""
    if isinstance(figure, Figure):
        figure.tight_layout(pad=0.6)


def _size(value: float | None, default: float) -> float:
    """A point size from the parameters; ``None`` or a stored value that cannot be one = ``default``."""
    if isinstance(value, int | float) and math.isfinite(value) and value > 0:
        return float(value)
    return default


def _unit(value: float, default: float) -> float:
    """``value`` limited to 0–1 (matplotlib rejects an alpha outside it); junk = ``default``."""
    if not isinstance(value, int | float) or not math.isfinite(value):
        return default
    return min(max(float(value), 0.0), 1.0)


def apply_text_sizes(figure: FigureBase, params: CommonParams) -> None:
    """Tick-label and axis-label sizes of every axes; one left unset keeps the figure font."""
    tick = _size(params.tick_size, 0.0)
    label = _size(params.label_size, 0.0)
    axes: list[Axes] = cast("list[Axes]", figure.axes)  # the stubs type it as one Axes
    for ax in axes:
        if tick:
            ax.tick_params(which="both", labelsize=tick)
        if label:
            ax.xaxis.label.set_fontsize(label)
            ax.yaxis.label.set_fontsize(label)


def _offset(value: float) -> float:
    """A legend shift (fraction of the axes) from the parameters: a number within -1…1, else none
    (a stored value that cannot be one falls back to the default, spec 36 R2.4)."""
    if isinstance(value, int | float) and math.isfinite(value) and -1.0 <= value <= 1.0:
        return float(value)
    return 0.0


# The point of the axes each ``legend_loc`` hangs from (``best`` is decided at draw time and takes
# no anchor: with a shift it counts as ``upper right``).
LEGEND_ANCHORS = {
    "best": (1.0, 1.0),
    "upper right": (1.0, 1.0),
    "upper left": (0.0, 1.0),
    "lower right": (1.0, 0.0),
    "lower left": (0.0, 0.0),
    "center right": (1.0, 0.5),
}
OUTSIDE_ANCHOR = (1.02, 1.0)  # "outside": the right of the axes, top aligned


def add_legend(ax: Axes, params: CommonParams, handles: list | None = None) -> None:
    """Legend as configured (position and shift, frame, size, transparency). ``handles`` None =
    the axes' labelled artists."""
    if not params.show_legend:
        return
    kwargs = {
        "frameon": params.legend_frame,
        "fontsize": _size(params.legend_size, params.font_size * LEGEND_SCALE),
        "framealpha": 1.0 - _unit(params.legend_transparency, 0.2),
    }
    dx, dy = _offset(params.legend_dx), _offset(params.legend_dy)
    if params.legend_loc == "outside":
        kwargs.update(loc="upper left", bbox_to_anchor=OUTSIDE_ANCHOR, borderaxespad=0.0)
        if dx or dy:
            x, y = OUTSIDE_ANCHOR
            kwargs.update(bbox_to_anchor=(x + dx, y + dy), bbox_transform=ax.transAxes)
    elif (dx or dy) and params.legend_loc in LEGEND_ANCHORS:
        x, y = LEGEND_ANCHORS[params.legend_loc]
        loc = "upper right" if params.legend_loc == "best" else params.legend_loc
        kwargs.update(loc=loc, bbox_to_anchor=(x + dx, y + dy), bbox_transform=ax.transAxes)
    else:
        kwargs["loc"] = params.legend_loc
    if handles is None:
        ax.legend(**kwargs)
    elif handles:
        ax.legend(handles=handles, **kwargs)


def finish(figure: FigureBase, ax: Axes, params: CommonParams, handles: list | None = None) -> None:
    """Title, legend and layout. ``handles`` = legend artists (None = axes' labelled artists)."""
    apply_text_sizes(figure, params)
    if params.title.strip():
        ax.set_title(params.title.strip(), fontsize=params.font_size * 1.1, pad=8)
    add_legend(ax, params, handles)
    tight(figure)


def finish_side(
    figure: FigureBase, axes: list[Axes], params: CommonParams, handles: list | None = None
) -> None:
    """Like ``finish`` for panels side by side: the title spans the figure, the legend sits in the
    first panel."""
    apply_text_sizes(figure, params)
    if params.title.strip():
        figure.suptitle(params.title.strip(), fontsize=params.font_size * 1.1)
    add_legend(axes[0], params, handles)
    tight(figure)


def finish_joined(
    figure: FigureBase, legend_ax: Axes, params: CommonParams, handles: list | None = None
) -> None:
    """Like ``finish_side`` for panels with no space between them (``bands_dos_axes``): the
    legend sits in ``legend_ax`` and the layout keeps the panels together."""
    apply_text_sizes(figure, params)
    if params.title.strip():
        figure.suptitle(params.title.strip(), fontsize=params.font_size * 1.1)
    add_legend(legend_ax, params, handles)
    tight(figure)
    figure.subplots_adjust(wspace=0)


def positive_for_log(values: list[float]) -> list[float]:
    """Non-positive values (e.g. |ΔE| = 0 between identical energies) as a floor below the data,
    so a log axis can show them (the reference's ``_positive_for_log``)."""
    positive = [v for v in values if v > 0]
    floor = min(positive) / 10 if positive else 1e-12
    return [v if v > 0 else floor for v in values]


def style_axes(ax: Axes, style: PlotStyle) -> None:
    ax.grid(axis="y", color=style.grid, lw=0.6, ls=":", zorder=0)
    ax.tick_params(axis="y", which="both", right=True)


def empty_panel(ax: Axes, message: str, style: PlotStyle) -> None:
    """Placeholder text in a panel without data (no axes drawn)."""
    ax.set_axis_off()
    ax.text(
        0.5,
        0.5,
        message,
        transform=ax.transAxes,
        ha="center",
        va="center",
        wrap=True,
        color=style.muted,
    )
