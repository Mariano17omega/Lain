"""The κ_L figure (spec 114 R1, spec 122): κ_L of Slack against T, the user's script's
``10_kappa_L_Slack``, by the average of the sound velocities the panel chose (``kappa_slack.py``).

The law 1/T holds for T ≳ θ_a, the Umklapp regime (Slack, 1979; Morelli & Slack, 2006): the range
T < θ_a is shaded, with a line at θ_a, and the curve is left as it is. With the 2D approximation (spec
123), the curve, θ_a and the title are the layer's (``kappa_slack.figure_kappa``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import FigureBase

from ....i18n import _
from ...plotting.draw import add_legend, apply_text_sizes, empty_panel, style_axes, tight
from ...plotting.style import PlotStyle
from .kappa_slack import average_name, figure_kappa, no_kappa
from .params import WannierParams
from .render_mu import DASHED, GAP_ALPHA, row_axes

if TYPE_CHECKING:
    from .data import WannierDataset

__all__ = ["KAPPA_L_POINTS", "KAPPA_L_TMIN", "draw_kappa_l", "kappa_l_title", "slack_curve"]

KAPPA_L_POINTS = 200
KAPPA_L_TMIN = 50.0  # K: the script's ``max(50.0, T[0])``


def slack_curve(ds: WannierDataset, params: WannierParams) -> tuple[np.ndarray, np.ndarray] | None:
    """The figure's κ_L of Slack (the layer's, or the bulk's by the panel's average) on 200
    temperatures from the grid's lowest (or 50 K) to its highest; None without κ_L."""
    found = figure_kappa(ds, params)
    if found is None:
        return None
    grid = ds.transport.temperature
    end = float(grid[-1])
    start = max(KAPPA_L_TMIN, float(grid[0]))
    if start >= end:  # a grid ending at or below 50 K is drawn whole
        start = float(grid[0])
    temperatures = np.linspace(start, end, KAPPA_L_POINTS)
    return temperatures, found.info.at(temperatures)


def kappa_l_title(text: str, ds: WannierDataset, params: WannierParams) -> str:
    """The κ_L figure's title without a typed one: the layer's in 2D (spec 123), else ``text`` with
    the average used; the model's n, θ_a and γ."""
    found = figure_kappa(ds, params)
    if found is None:
        return text
    info = found.info
    numbers = {"n": found.n, "theta": f"{info.theta_a:.0f}", "gamma": f"{info.gamma:.2f}"}
    if found.source == "layer":
        return _("κ_L de Slack da camada 2D (n = {n}, θ_a = {theta} K, γ = {gamma})").format(
            **numbers
        )
    return _("{text}, {average} (n = {n}, θ_a = {theta} K, γ = {gamma})").format(
        text=text, average=average_name(found.source), **numbers
    )


def mark_extrapolation(
    ax: Axes, theta_a: float, span: tuple[float, float], params: WannierParams, style: PlotStyle
) -> bool:
    """The range T < θ_a of ``span`` (the T drawn) shaded, with a line at θ_a; False when the box is
    off or θ_a is not past the first T drawn (nothing to mark)."""
    start, end = span
    if not params.mark_theta_a or theta_a <= start:
        return False
    ax.axvspan(
        start,
        min(theta_a, end),
        color=params.theta_a_color,
        alpha=GAP_ALPHA,
        lw=0,
        zorder=0,
        label=_("T < θ_a: extrapolação"),
    )
    if theta_a < end:
        ax.axvline(theta_a, color=style.guide, ls=DASHED, lw=1.0, zorder=1)
    return True


def draw_kappa_l(
    figure: FigureBase,
    ds: WannierDataset,
    params: WannierParams,
    style: PlotStyle,
    title: str,
) -> Axes:
    """κ_L × T under ``title`` (the typed one or ``kappa_l_title``)."""
    ax = row_axes(figure, style, 1)[0]
    curve, found = slack_curve(ds, params), figure_kappa(ds, params)
    if curve is None or found is None:
        empty_panel(ax, no_kappa(), style)
        return ax
    temperatures, values = curve
    span = (float(temperatures[0]), float(temperatures[-1]))
    ax.plot(temperatures, values, color=params.kappa_l_color, lw=params.line_width, zorder=3)
    marked = mark_extrapolation(ax, found.info.theta_a, span, params, style)
    ax.set_xlabel("T (K)")
    ax.set_ylabel(r"$\kappa_L$ (W/(m·K))")
    ax.set_xlim(*span)
    style_axes(ax, style)
    apply_text_sizes(figure, params)
    figure.suptitle(title, fontsize=params.font_size * 1.1)
    if marked:  # the one labelled artist: no empty legend
        add_legend(ax, params)
    tight(figure)
    return cast("Axes", ax)
