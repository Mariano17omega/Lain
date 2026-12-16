"""The κ_L of the 2D layer a Wannier90 figure uses (specs 123, 149), without matplotlib.

The dataset holds the layer (``analysis/layer2d.py:LayerFacts``): read from the thermo_pw of its own
supercell or built from the slab of the ``.win`` and the bulk's C_ij (``other_folders.py``). Its κ_L depends on the layer's thickness t, the one typed in the panel or else the
automatic one (the surface correction's: the layer's atoms of elements of the bulk × the bulk's volume
per atom, over the area). Here: t, the layer's model or why there is none, the notes of "Usar
aproximação 2D" and the diagnostics' lines. ``kappa_slack.py`` decides which κ_L a figure draws.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ....i18n import _
from ...analysis.slack import SlackInfo
from .data import T_REF

if TYPE_CHECKING:
    from .data import WannierDataset
    from .params import WannierParams

__all__ = [
    "automatic_thickness",
    "layer_automatic",
    "layer_lines",
    "layer_locked",
    "layer_model",
    "no_bulk_thickness",
    "only_2d",
    "recommend_2d",
    "thickness",
    "unavailable_note",
]


def no_bulk_thickness() -> str:
    return _("Sem o bulk: digite a espessura t da camada")


def recommend_2d() -> str:
    """On a surface with "Usar aproximação 2D" off (the figure and the dialog)."""
    return _(
        "Este cálculo é de uma superfície: recomendamos a aproximação 2D para o κ_L e o ZT total. "
        "Você pode continuar sem ela."
    )


def only_2d() -> str:
    """Why "Usar aproximação 2D" is checked and off."""
    return _("thermo_pw de camada: só a conta 2D")


def layer_locked(ds: WannierDataset) -> str:
    """Why "Usar aproximação 2D" cannot be changed: a surface with the thermo_pw of a layer has no
    3D κ_L; "" otherwise."""
    return only_2d() if ds.is_surface and ds.layer_run else ""


def unavailable_note(reason: str, bulk: bool = True) -> str:
    """The note of a κ_L or ZT total figure with the 2D approximation on and no layer: the bulk's κ_L
    is drawn when there is one (``bulk``)."""
    if bulk:
        return _("Aproximação 2D indisponível: {reason}. κ_L do bulk (3D).").format(reason=reason)
    return _("Aproximação 2D indisponível: {reason}. Sem κ_L.").format(reason=reason)


def _automatic(ds: WannierDataset) -> tuple[float | None, str]:
    """The automatic t (Å) and why there is none."""
    if ds.layer is None:
        return None, ds.layer_reason
    if ds.bulk is None:
        return None, no_bulk_thickness()
    try:
        return ds.layer.auto_thickness(ds.bulk), ""
    except ValueError as exc:
        return None, str(exc)


def automatic_thickness(ds: WannierDataset) -> float | None:
    """t (Å) by the surface correction; None without the layer or the bulk."""
    return _automatic(ds)[0]


def thickness(ds: WannierDataset, params: WannierParams) -> tuple[float | None, str]:
    """t (Å): the one typed, else the automatic one; and why there is none."""
    typed = params.layer_thickness
    if typed is not None and typed > 0:
        return float(typed), ""
    return _automatic(ds)


def layer_model(ds: WannierDataset, params: WannierParams) -> tuple[SlackInfo | None, str]:
    """The layer's Slack model with the figure's t, or None and why: no layer (the thermo_pw, a
    vacuum, the plane, the bulk), no t, or a ν2D outside (−1, 2/3)."""
    layer = ds.layer
    if layer is None:
        return None, ds.layer_reason
    t, reason = thickness(ds, params)
    if t is None:
        return None, reason
    try:
        return layer.slack(t), ""
    except ValueError as exc:
        return None, str(exc)


def layer_automatic(ds: WannierDataset, params: WannierParams) -> dict[str, Any]:
    """The automatic t the panel shows in its field while it is empty (spec 121)."""
    if params.layer_thickness is not None:
        return {}
    t = automatic_thickness(ds)
    return {} if t is None else {"layer_thickness": round(t, 3)}


def layer_lines(ds: WannierDataset) -> list[str]:
    """The diagnostics of the layer (R5), with the automatic t: the 2D moduli, t, θ_a and κ_L at
    ``T_REF``, then the "almost 3D" moduli K3D, Y3D, G3D (eqs. 34–36). With the bulk's C_ij, at the
    automatic t."""
    layer = ds.layer
    if layer is None:
        return []
    moduli = layer.moduli
    values = {
        "k": f"{moduli.k2d:.2f}",
        "y": f"{moduli.y2d:.2f}",
        "g": f"{moduli.g2d:.2f}",
        "nu": f"{moduli.nu2d:.4f}",
    }
    t, reason = _automatic(ds)
    info = None
    if t is not None:
        try:
            info = layer.slack(t)
        except ValueError as exc:
            reason = str(exc)
    source = _("do bulk") if layer.from_bulk else _("camada")
    if t is None or info is None:
        line = _("Slack 2D ({source}): K2D = {k}, Y2D = {y}, G2D = {g} N/m, ν2D = {nu}; {reason}")
        return [line.format(**values, source=source, reason=reason)]
    transport = ds.transport
    t_ref = float(transport.temperature[transport.nearest_temperature(T_REF)])
    line = _(
        "Slack 2D ({source}): K2D = {k}, Y2D = {y}, G2D = {g} N/m, ν2D = {nu}, t = {t} Å, "
        "θ_a = {theta} K, κ_L({t_ref} K) = {kappa} W/(m·K)"
    )
    k3d, y3d, g3d = moduli.moduli_3d(t)
    return [
        line.format(
            **values,
            source=source,
            t=f"{t:.3f}",
            theta=f"{info.theta_a:.1f}",
            t_ref=f"{t_ref:g}",
            kappa=f"{float(info.at(t_ref)):.3f}",
        ),
        _("Camada em 3D (t = {t} Å): K3D = {k}, Y3D = {y}, G3D = {g} GPa").format(
            t=f"{t:.3f}", k=f"{k3d:.2f}", y=f"{y3d:.2f}", g=f"{g3d:.2f}"
        ),
    ]
