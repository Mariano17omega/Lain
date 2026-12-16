"""The bands DFT × Wannier90 and the DOS figures (spec 114 R1), as the user's script drew them
(``plot_wannier_pure.py:483-560``):

- bands: the Wannier90 bands as lines and the DFT ones (bands.x) as open circles on the same path
  (the Wannier90 path, in Å⁻¹, times alat/2π is the bands.x one), the frozen window shaded, the DFT
  gaps, and the spurious Wannier90 states (no DFT state within ``TOL_SPURIOUS``) marked with ×;
- DOS: the BoltzWann DOS and, with the PDOS folder, the total DOS of projwfc.x and the BoltzWann one
  broadened to the same width (``analysis/dos_compare.py``).

The script's zoom (±2 eV) is the energy window of the panel (``emin``, ``emax``), not another figure.

Spec 121: each window (the frozen one and, on request, the outer one) has its edges drawn and its
values in the legend; either set of bands can be hidden, Wannier90 drawn as a line, markers or
both; and, when the two paths agree, the marks come from the whole DFT path (``ds.path_check``):
× on a Wannier90 state with no DFT partner, a square on a frozen DFT state Wannier90 lacks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import FigureBase

from ....i18n import _
from ...analysis.dos_compare import broaden, gaussian_sigmas
from ...plotting.draw import empty_panel, new_axes, style_axes
from ...qe.pw_input import format_kpoint_label
from .data import TOL_SPURIOUS
from .diagnostics import DEFAULT_DEGAUSS
from .params import WannierParams
from .render_mu import DASHED, FROZEN_ALPHA, GAP_ALPHA

if TYPE_CHECKING:
    from ...plotting.style import PlotStyle
    from .data import WannierDataset

__all__ = [
    "DosCurves",
    "PathAxis",
    "dft_reference",
    "dos_curves",
    "draw_bands",
    "draw_dos",
    "path_axis",
]


@dataclass(frozen=True)
class PathAxis:
    """The x of both band sets in one unit (2π/alat with the DFT bands, else Å⁻¹) and the ticks."""

    w90: np.ndarray | None
    dft: np.ndarray | None
    ticks: list[float]
    labels: list[str]
    unit: str


def path_axis(ds: WannierDataset) -> PathAxis:
    scale = ds.x_scale or 1.0
    unit = "2π/alat" if ds.x_scale is not None else "Å⁻¹"
    w90 = ds.w90_bands.x * scale if ds.w90_bands is not None else None
    dft = ds.dft.x if ds.dft is not None and ds.x_scale is not None else None
    names = [label.label for label in ds.labels]
    ticks = [label.x * scale for label in ds.labels]
    if ds.dft is not None and dft is not None and len(ds.dft.ticks):
        ticks = [float(x) for x in ds.dft.ticks]
        if len(names) != len(ticks):  # the Wannier90 path differs: the DFT names, when it has them
            names = list(ds.dft.tick_labels)
    labels = [format_kpoint_label(name) for name in names]
    labels = (labels + [""] * len(ticks))[: len(ticks)]
    return PathAxis(w90, dft, ticks, labels, unit)


OUTER_ALPHA = 0.08  # under the frozen window's 0.10
EDGE_WIDTH = 1.1
EDGE_ZORDER = 4  # over the ~200 bands (2, 3), under the marks (5): the edges must show
SPURIOUS_SIZE = 5.0  # pt: the marks along the whole path are many, smaller than the script's 7
DOTTED = ":"


def window_label(name: str, window: tuple[float, float]) -> str:
    """ "janela congelada [-10.00, +7.02] eV": the values the shading and its edges stand for."""
    lo, hi = window
    return _("{name} [{lo}, {hi}] eV").format(name=name, lo=f"{lo:+.2f}", hi=f"{hi:+.2f}")


def _shade(ax: Axes, ds: WannierDataset, params: WannierParams, vertical: bool) -> None:
    """The windows (outer below, frozen above), each shaded with its edges, and the DFT gaps, as
    bands (``axhspan``, ``axhline``) or along x (``axvspan``, ``axvline``)."""
    span = ax.axhspan if vertical else ax.axvspan
    edge = ax.axhline if vertical else ax.axvline
    windows = (
        (params.show_outer, ds.outer_window, params.outer_color, OUTER_ALPHA, DOTTED,
         _("janela externa")),
        (params.show_frozen, ds.frozen_window, params.frozen_color, FROZEN_ALPHA, DASHED,
         _("janela congelada")),
    )  # fmt: skip
    for shown, window, color, alpha, style, name in windows:
        if not shown or window is None:
            continue
        span(*window, color=color, alpha=alpha, lw=0, zorder=0.5, label=window_label(name, window))
        for value in window:
            edge(value, color=color, ls=style, lw=EDGE_WIDTH, zorder=EDGE_ZORDER)
    if params.shade_gaps and ds.fermi is not None:
        for n, (a, b) in enumerate(ds.gaps):
            label = _("gap DFT") if n == 0 else None
            span(a, b, color=params.gap_color, alpha=GAP_ALPHA, lw=0, zorder=0, label=label)


def _w90_style(params: WannierParams) -> dict[str, object]:
    """The keywords of a Wannier90 band: a line, markers or both (spec 121)."""
    trace = params.w90_trace
    style: dict[str, object] = {"color": params.w90_color, "lw": params.line_width}
    if trace == "markers":
        style["ls"] = "None"
    if trace in ("markers", "both"):
        style.update(marker=params.w90_marker, ms=params.w90_marker_size, mec=params.w90_color)
    return style


def _marks(ds: WannierDataset, params: WannierParams) -> list[tuple[list, dict[str, object]]]:
    """The points to mark and how: the whole path's (``ds.path_check``) or, without it, the
    high-symmetry points' (``ds.spurious``, the script's)."""
    tol = f"{TOL_SPURIOUS * 1000:.0f}"
    found = []
    check = ds.path_check
    w90 = list(check.w90) if check is not None else [m for c in ds.spurious for m in c.marks]
    if params.mark_spurious and w90:
        found.append(
            (
                w90,
                dict(
                    marker="x",
                    ms=SPURIOUS_SIZE if check is not None else 7,
                    mew=1.6,
                    color=params.spurious_color,
                    zorder=5,
                    label=_("Wannier90 sem par DFT (> {tol} meV)").format(tol=tol),
                ),
            )
        )
    if params.mark_unmatched and check is not None and check.dft:
        found.append(
            (
                list(check.dft),
                dict(
                    marker="s",
                    ms=SPURIOUS_SIZE,
                    mew=1.2,
                    mfc="none",
                    mec=params.unmatched_color,
                    zorder=5,
                    label=_("DFT sem par Wannier90 (> {tol} meV)").format(tol=tol),
                ),
            )
        )
    return found


def dft_reference(ds: WannierDataset) -> float:
    """The E_F (eV) subtracted from the bands.x energies: its own, else the Wannier90 run's. Zero
    without the Wannier90 run's E_F, where every set stays absolute (and the axis says so)."""
    if ds.fermi is None:
        return 0.0
    return ds.dft.fermi if ds.dft is not None and ds.dft.fermi is not None else ds.fermi


def draw_bands(
    figure: FigureBase, ds: WannierDataset, params: WannierParams, style: PlotStyle
) -> tuple[Axes, list[str]]:
    ax = new_axes(figure, style)
    notes: list[str] = []
    bands = ds.w90_bands
    if bands is None:
        empty_panel(
            ax, _("Sem as bandas do Wannier90 ({name})").format(name=f"{ds.seed}_band.dat"), style
        )
        return ax, notes
    path = path_axis(ds)
    if ds.dft is not None and path.dft is None:
        notes.append(_("Sem o alat das bandas DFT: só as bandas do Wannier90"))
    ref = ds.fermi or 0.0
    _shade(ax, ds, params, vertical=True)
    assert path.w90 is not None
    if params.show_w90:
        w90_style = _w90_style(params)
        for n, energies in enumerate(bands.energies - ref):
            label = "Wannier90" if n == 0 else None
            ax.plot(path.w90, energies, zorder=2, label=label, **w90_style)  # type: ignore[arg-type]
    if params.show_dft and ds.dft is not None and path.dft is not None:
        dft_ref = dft_reference(ds)
        color = params.dft_color or style.text
        for n, energies in enumerate(ds.dft.energies - dft_ref):
            label = _("DFT (bands.x)") if n == 0 else None
            ax.plot(
                path.dft,
                energies,
                ls="None",
                marker="o",
                ms=2.2,
                mfc="none",
                mec=color,
                mew=0.8,
                zorder=3,
                label=label,
            )
    for points, kwargs in _marks(ds, params):
        xs, ys = zip(*points, strict=True)
        ax.plot(xs, ys, ls="None", **kwargs)  # type: ignore[arg-type]
    if ds.fermi is not None:
        ax.axhline(0.0, color=style.guide, ls=DASHED, lw=1.0)
    for x in path.ticks:
        ax.axvline(x, color=style.guide, lw=0.8, alpha=0.6)
    if path.ticks:
        ax.set_xticks(path.ticks)
        ax.set_xticklabels(path.labels)
        ax.set_xlim(path.ticks[0], path.ticks[-1])
    else:
        ax.set_xlim(float(path.w90[0]), float(path.w90[-1]))
        ax.set_xlabel(f"k ({path.unit})")
    if params.emax > params.emin:
        ax.set_ylim(params.emin, params.emax)
    ax.set_ylabel(r"$E - E_F$ (eV)" if ds.fermi is not None else "E (eV)")
    return ax, notes


@dataclass(frozen=True)
class DosCurves:
    """The DOS curves as drawn: (energy relative to E_F, values, label) of each."""

    boltzwann: tuple[np.ndarray, np.ndarray, str] | None
    broadened: tuple[np.ndarray, np.ndarray, str] | None
    projwfc: tuple[np.ndarray, np.ndarray, str] | None


def dos_curves(ds: WannierDataset, params: WannierParams) -> DosCurves:
    dos = ds.boltz_dos
    if dos is None:
        return DosCurves(None, None, None)
    ref = ds.fermi or 0.0
    energy = dos.energy - ref
    adaptive = dos.smearing is None
    width = dos.smearing or 0.0
    name = _("BoltzWann (adaptativa)") if adaptive else _("BoltzWann (gauss {width} eV)")
    raw = (energy, dos.dos, name.format(width=f"{width:g}"))
    projwfc = ds.projwfc
    if not params.show_projwfc or projwfc is None:
        return DosCurves(raw, None, None)
    qe_ref = 0.0 if ds.fermi is None else projwfc.fermi if projwfc.fermi is not None else ref
    total = (projwfc.energy - qe_ref, projwfc.dos, _("projwfc (DOS total)"))
    if adaptive:  # no fixed width to bring to the projwfc one
        return DosCurves(raw, None, total)
    s_qe, __, s_extra = gaussian_sigmas(projwfc.degauss or DEFAULT_DEGAUSS, width)
    broadened = (
        energy,
        broaden(dos.dos, dos.step, s_extra),
        _("BoltzWann alargada (σ = {sigma} eV)").format(sigma=f"{s_qe:.3f}"),
    )
    return DosCurves(raw, broadened, total)


def draw_dos(
    figure: FigureBase, ds: WannierDataset, params: WannierParams, style: PlotStyle
) -> tuple[Axes, list[str]]:
    ax = new_axes(figure, style)
    curves = dos_curves(ds, params)
    if curves.boltzwann is None:
        empty_panel(
            ax, _("Sem a DOS do BoltzWann ({name})").format(name=f"{ds.seed}_boltzdos.dat"), style
        )
        return ax, []
    _shade(ax, ds, params, vertical=False)
    energy, values, label = curves.boltzwann
    lw = params.line_width
    ax.plot(energy, values, color=style.text, lw=lw, label=label, zorder=3)
    if curves.projwfc is not None:
        e_qe, d_qe, label_qe = curves.projwfc
        ax.plot(
            e_qe, d_qe, color=params.projwfc_color, lw=lw * 1.6, ls=DASHED, label=label_qe, zorder=3
        )
    if curves.broadened is not None:
        e_b, d_b, label_b = curves.broadened
        ax.plot(e_b, d_b, color=params.w90_color, lw=lw * 1.4, label=label_b, zorder=4)
    if ds.fermi is not None:
        ax.axvline(0.0, color=style.guide, ls=DASHED, lw=1.0)
    if params.emax > params.emin:
        ax.set_xlim(params.emin, params.emax)
    ax.set_xlabel(r"$E - E_F$ (eV)" if ds.fermi is not None else "E (eV)")
    ax.set_ylabel(_("DOS (estados/eV/célula, com spin)"))
    style_axes(ax, style)
    return ax, []
