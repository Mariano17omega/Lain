"""The transport figures against μ − E_F and the κ_L figure (spec 114 R1), as the user's script drew
them (``plot_panels``, ``plot_multiT``, ``decorate_mu``):

- one temperature: a panel of the diagonal components and, with ``panels = "both"``, one of the
  off-diagonal ones (dashed);
- several: one panel per diagonal component, a curve per temperature on the script's sequential ramp
  (the off-diagonal ones are left out, with a note);
- along a direction n (spec 124, ``direction.py``): one panel of ``n̂ᵀT n̂``, a curve per temperature on
  that ramp, the Y axis with the subscript n;
- in every panel the DFT gaps shaded and the line μ = E_F; a line at zero on a linear axis.

The quantities per volume take the surface correction when it is on (``transport_of``). The κ_L figure
is in ``render_kappa.py``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from matplotlib import colormaps
from matplotlib.axes import Axes
from matplotlib.figure import FigureBase

from ....i18n import _
from ...analysis.transport import TransportSet
from ...analysis.transport_direction import Along
from ...plotting.draw import add_legend, apply_text_sizes, empty_panel, style_axes, tight
from ...plotting.style import PlotStyle
from .direction import Direction, chosen_direction
from .params import TEMPERATURE_MAP, WannierParams, chosen_temperatures

if TYPE_CHECKING:
    from .data import WannierDataset

__all__ = [
    "Quantity",
    "auto_title",
    "components",
    "draw_mu",
    "mu_axis",
    "surface_notes",
    "transport_of",
]

DASHED = "--"
GAP_ALPHA = 0.35  # on white ≈ the script's 0.85 gray at 0.7; on a dark background, not a glare
FROZEN_ALPHA = 0.10  # the script's shading of the frozen window


@dataclass(frozen=True)
class Quantity:
    """What a transport figure draws: a ``TransportSet`` field (``zt`` is computed with κ_L)."""

    key: str
    symbol: str  # mathtext, without the subscript
    unit: str
    csv: str  # the CSV column's name (file data: not translated)
    scale: float = 1.0
    tensor: bool = True  # (nμ, nT, n, n); False: the diagonal only, (nμ, nT, n)
    symmetric: bool = True  # the off-diagonal panel shows i < j only
    tau: bool = True  # ∝ τ: the title says τ
    sub: str = ""  # the subscript's prefix: "e," in κ_{e,xx}

    def label(self, component: str) -> str:
        return rf"${self.symbol}_{{{self.sub}{component}}}$"

    @property
    def axis_label(self) -> str:
        sub = f"_{{{self.sub.rstrip(',')}}}" if self.sub else ""
        return self._with_unit(f"${self.symbol}{sub}$")

    @property
    def along_label(self) -> str:
        """The Y axis along a direction: ``$PF_{n}$ (W/(m·K²))``."""
        return self._with_unit(self.label("n"))

    def _with_unit(self, text: str) -> str:
        return f"{text} ({self.unit})" if self.unit else text

    def values(
        self, transport: TransportSet | Along, kappa: np.ndarray | None
    ) -> np.ndarray | None:
        """``(nμ, nT, n, n)`` (``tensor``) or ``(nμ, nT, n)`` of a ``TransportSet``, ``(nμ, nT)``
        along a direction."""
        if self.key == "zt":
            return None if kappa is None else transport.zt(kappa)
        return np.asarray(getattr(transport, self.key)) * self.scale


def transport_of(ds: WannierDataset, params: WannierParams, per_volume: bool) -> TransportSet:
    """The transport tensors, times the surface factor when the correction is on and there is one."""
    if per_volume and params.surface_correction and ds.surface is not None:
        return ds.transport.scaled(ds.surface.factor)
    return ds.transport


def surface_notes(ds: WannierDataset, params: WannierParams, zt: bool = False) -> list[str]:
    """What the "Correção de superfície" did (spec 114 R2.3, R2.4)."""
    notes = []
    if params.surface_correction and ds.surface is None:
        notes.append(
            _("Sem a estrutura do bulk: sem correção de superfície (Pastas do Wannier90…)")
        )
    elif params.surface_correction and ds.surface is not None:
        notes.append(
            _("Correção de superfície: ×{factor} ({n} átomos do bulk)").format(
                factor=f"{ds.surface.factor:.3f}", n=ds.surface.n_material
            )
        )
    if zt and ds.is_surface and not params.surface_correction:
        notes.append(
            _(
                "Sem a correção, κ_e e σ estão diluídos pelo vácuo e o ZT total mistura grandezas "
                "da supercélula com o κ_L do bulk"
            )
        )
    return notes


def mu_axis(ds: WannierDataset) -> tuple[np.ndarray, str, bool]:
    """μ relative to E_F (absolute without one), its axis label and whether E_F is known."""
    if ds.fermi is None:
        return ds.transport.mu, r"$\mu$ (eV)", False
    return ds.transport.mu - ds.fermi, r"$\mu - E_F$ (eV)", True


def components(axes: str, quantity: Quantity) -> tuple[list[tuple[int, int, str]], ...]:
    """``(i, j, "xy")`` of the diagonal and of the off-diagonal components."""
    n = len(axes)
    diagonal = [(i, i, axes[i] * 2) for i in range(n)]
    if not quantity.tensor:
        return diagonal, []
    off = [
        (i, j, axes[i] + axes[j])
        for i in range(n)
        for j in range(n)
        if i != j and (not quantity.symmetric or i < j)
    ]
    return diagonal, off


def column(values: np.ndarray, quantity: Quantity, i: int, j: int, t: int) -> np.ndarray:
    return values[:, t, i, j] if quantity.tensor else values[:, t, i]


def auto_title(
    text: str,
    ds: WannierDataset,
    temperatures: list[float],
    tau: bool,
    direction: Direction | None = None,
) -> str:
    """The title when the user typed none: the quantity, the temperature when there is one, τ for
    a quantity that depends on it (the script's ``tit``) and the direction drawn along (spec 124)."""
    parts = []
    if len(temperatures) == 1:
        parts.append(f"T = {temperatures[0]:g} K")
    if tau:
        parts.append(f"τ = {ds.tau_fs:g} fs")
    if direction is not None:
        parts.append(f"n = {direction.text}")
    return f"{text} — {', '.join(parts)}" if parts else text


def ramp(n: int) -> list[str]:
    """The script's colors of ``n`` temperatures (``cm.Reds`` from 0.40 to 0.95)."""
    from matplotlib.colors import to_hex

    name, lo, hi = TEMPERATURE_MAP
    return [to_hex(c) for c in colormaps[name](np.linspace(lo, hi, max(n, 1)))]


def row_axes(figure: FigureBase, style: PlotStyle, columns: int) -> list[Axes]:
    """``columns`` panels side by side sharing μ, each with its own Y (log and linear differ)."""
    figure.clear()
    figure.set_facecolor(style.figure_bg)
    axes = figure.subplots(1, columns, sharex=True, squeeze=False)[0]
    for ax in axes:
        ax.set_facecolor(style.axes_bg)
    return list(axes)


def decorate_mu(
    ax: Axes,
    ds: WannierDataset,
    params: WannierParams,
    style: PlotStyle,
    mu: np.ndarray,
    known: bool,
) -> None:
    """The script's ``decorate_mu``: the gaps, the line μ = E_F and the μ window."""
    if known and params.shade_gaps:
        for n, (a, b) in enumerate(ds.gaps):
            label = _("gap DFT") if n == 0 else None
            ax.axvspan(a, b, color=params.gap_color, alpha=GAP_ALPHA, lw=0, zorder=0, label=label)
    if known:
        ax.axvline(0.0, color=style.guide, ls=DASHED, lw=1.0, zorder=1)
    lo = params.mu_min if params.mu_min is not None else float(mu[0])
    hi = params.mu_max if params.mu_max is not None else float(mu[-1])
    if hi > lo:
        ax.set_xlim(lo, hi)
    style_axes(ax, style)


def log_bottom(curves: Sequence[Curve], floor: float | None) -> float | None:
    """The lower limit of a log panel: ``floor``, else a decade under its smallest positive value
    (``None`` when it has none)."""
    if floor is not None:
        return floor
    positive = [c.values[c.values > 0] for c in curves]
    found = [float(v.min()) for v in positive if v.size]
    return min(found) / 10.0 if found else None


def panel_values(values: np.ndarray, log: bool, bottom: float | None = None) -> np.ndarray:
    """What a curve draws. A log axis cannot show zero: a zero (the gap, where BoltzWann's values
    are zero) runs along ``bottom``, the axis's lower edge, so the curve does not break there; a
    negative value is left out (NaN)."""
    if not log:
        return values
    shown = np.array(values, dtype=float)
    zero = shown == 0.0
    shown[~(shown > 0)] = np.nan
    if bottom is not None:
        shown[zero] = bottom
    return shown


@dataclass(frozen=True)
class Curve:
    values: np.ndarray
    label: str
    color: str
    component: str  # "xy": the CSV names its column by it and ``where``
    where: str  # the CSV column's suffix: "300 K" (spec 127: "μ−E_F=0 eV")
    dashed: bool = False


@dataclass(frozen=True)
class Panel:
    curves: tuple[Curve, ...]
    title: str
    log: bool
    ylabel: str = ""  # "": the quantity's ``axis_label``


def along_panel(
    quantity: Quantity,
    values: np.ndarray,
    ds: WannierDataset,
    params: WannierParams,
    direction: Direction,
    temperatures: list[int],
) -> Panel:
    """One panel along ``direction`` (``values``: ``(nμ, nT)``), a curve per temperature on the
    ramp; its CSV column is ``PF_n(1 0 1) 300 K``."""
    grid = ds.transport.temperature
    curves = tuple(
        Curve(values[:, t], f"{grid[t]:g} K", shade, direction.csv, f"{grid[t]:g} K")
        for t, shade in zip(temperatures, ramp(len(temperatures)), strict=True)
    )
    return Panel(curves, "", params.y_log, quantity.along_label)


def mu_panels(
    quantity: Quantity,
    values: np.ndarray,
    ds: WannierDataset,
    params: WannierParams,
    colors: dict[str, str],
    temperatures: list[int],
) -> tuple[list[Panel], list[str]]:
    """What each panel draws and the notes; the CSV (``table.py``) takes the same curves."""
    direction, notes = chosen_direction(params, ds.transport.axes)
    if direction is not None:
        return [along_panel(quantity, values, ds, params, direction, temperatures)], notes
    diagonal, off = components(ds.transport.axes, quantity)
    hidden = set(params.hidden_series)
    grid = ds.transport.temperature
    if len(temperatures) == 1:
        t = temperatures[0]
        diag = tuple(
            Curve(
                column(values, quantity, i, j, t), quantity.label(c), colors[c], c, f"{grid[t]:g} K"
            )
            for i, j, c in diagonal
            if c not in hidden
        )
        panels = [Panel(diag, _("diagonais"), params.y_log)]
        if off and params.panels == "both":
            curves = tuple(
                Curve(
                    column(values, quantity, i, j, t),
                    quantity.label(c),
                    colors[c],
                    c,
                    f"{grid[t]:g} K",
                    True,
                )
                for i, j, c in off
                if c not in hidden
            )
            panels.append(Panel(curves, _("fora da diagonal"), False))
        return [p for p in panels if p.curves], notes
    if off and params.panels == "both":
        notes.append(_("Várias temperaturas: só as componentes diagonais"))
    shades = ramp(len(temperatures))
    panels = []
    for i, j, c in diagonal:
        if c in hidden:
            continue
        curves = tuple(
            Curve(column(values, quantity, i, j, t), f"{grid[t]:g} K", shade, c, f"{grid[t]:g} K")
            for t, shade in zip(temperatures, shades, strict=True)
        )
        panels.append(Panel(curves, quantity.label(c), params.y_log))
    return panels, notes


def draw_mu(
    figure: FigureBase,
    quantity: Quantity,
    values: np.ndarray | None,
    ds: WannierDataset,
    params: WannierParams,
    style: PlotStyle,
    colors: dict[str, str],
    title: str,
    floor: float | None = None,
) -> tuple[list[Axes], list[str]]:
    """Draw the figure under ``title`` (the typed one or ``auto_title``); the axes and the notes."""
    temperatures, notes = chosen_temperatures(params.temperatures, ds.transport.temperature)
    if values is None:
        ax = row_axes(figure, style, 1)[0]
        empty_panel(ax, _("Sem κ_L (thermo_pw e bulk): sem ZT total"), style)
        figure.suptitle(title, fontsize=params.font_size * 1.1)
        return [ax], notes
    panels, more = mu_panels(quantity, values, ds, params, colors, temperatures)
    notes += more
    if not panels:
        ax = row_axes(figure, style, 1)[0]
        empty_panel(ax, _("Todas as componentes estão ocultas"), style)
        return [ax], notes
    mu, xlabel, known = mu_axis(ds)
    axes = row_axes(figure, style, len(panels))
    for ax, panel in zip(axes, panels, strict=True):
        bottom = log_bottom(panel.curves, floor) if panel.log else None
        for curve in panel.curves:
            ax.plot(
                mu,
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
            # SI values of a slab run from 1e-5 (PF) to 1e5 (σ): ×10ⁿ over the axis, not 0.00014.
            ax.ticklabel_format(axis="y", style="sci", scilimits=(-3, 4), useMathText=True)
        ax.set_ylabel(panel.ylabel or quantity.axis_label)
        ax.set_xlabel(xlabel)
        ax.set_title(panel.title, fontsize=params.font_size)
        decorate_mu(ax, ds, params, style, mu, known)
    finish_row(figure, axes, params, title)
    return axes, notes


def finish_row(figure: FigureBase, axes: list[Axes], params: WannierParams, title: str) -> None:
    """Text sizes, the title over the panels and a legend in each (each has its own curves)."""
    apply_text_sizes(figure, params)
    if title:
        figure.suptitle(title, fontsize=params.font_size * 1.1)
    for ax in axes:
        add_legend(ax, params)
    tight(figure)
