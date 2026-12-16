"""The κ_L of Slack a Wannier90 figure uses (spec 122), without matplotlib.

The dataset holds the model by both averages of the sound velocities (``analysis/slack.py``); a
figure takes the one its panel chose (``WannierParams.slack_average``), Hill when thermo_pw printed
no directional one, with a note. Here also what the figures and the diagnostics say about it: the
temperatures drawn below θ_a, where the law 1/T is an extrapolation (Slack, 1979; Morelli & Slack,
2006), the lines of both averages and the check of the bulk's density against thermo_pw's.

With "Usar aproximação 2D" on (specs 123, 149), a figure takes the layer's κ_L instead
(``kappa_layer.py``), and the bulk's with a note when the layer's cannot be computed; off on a surface,
the note recommends it when the layer's can be computed. ``figure_kappa`` is the one a figure draws.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from ....i18n import _
from ...analysis.slack import SlackInfo
from .data import T_REF
from .kappa_layer import layer_model, recommend_2d, unavailable_note
from .params import chosen_temperatures

if TYPE_CHECKING:
    from .data import WannierDataset
    from .params import WannierParams

__all__ = [
    "DENSITY_TOL",
    "FigureKappa",
    "average_name",
    "below_theta_notes",
    "density_lines",
    "figure_kappa",
    "figure_kappa_on_grid",
    "kappa_on_grid",
    "missing_directional",
    "no_kappa",
    "reference_temperature",
    "slack_lines",
    "slack_notes",
    "used_slack",
]

DENSITY_TOL = 0.005  # relative: past it the elastic constants are of another structure (R3)


def no_kappa() -> str:
    """Why there is no κ_L: the empty figure and the "Salvar grandezas" button."""
    return _("Sem κ_L: faltam o thermo_pw (V_P, V_G, ν) ou o bulk")


def missing_directional() -> str:
    return _("O thermo_pw não imprimiu a velocidade média de Debye: usada a média de Hill")


def average_name(average: str) -> str:
    """The name of ``average`` in the title and the diagnostics ("média direcional")."""
    return _("média direcional") if average == "directional" else _("média de Hill")


def used_slack(ds: WannierDataset, average: str) -> tuple[str, SlackInfo] | None:
    """The average used for ``average`` (Hill when the directional one is missing) and its model;
    None without κ_L."""
    return None if ds.slack is None else ds.slack.used(average)


def kappa_on_grid(ds: WannierDataset, average: str) -> np.ndarray | None:
    """The bulk's κ_L (W/(m·K)) at each temperature of the BoltzWann grid, by ``average``."""
    used = used_slack(ds, average)
    return None if used is None else used[1].at(ds.transport.temperature)


@dataclass(frozen=True)
class FigureKappa:
    """The κ_L a figure draws: ``source`` is "layer" (spec 123) or the bulk's average used."""

    source: str  # "layer" | "directional" | "hill"
    info: SlackInfo
    n: int  # the atoms of the primitive cell, the layer's or the bulk's


def figure_kappa(ds: WannierDataset, params: WannierParams) -> FigureKappa | None:
    """The layer's κ_L when the 2D approximation is on and it can be computed, else the bulk's by the
    panel's average; None without either."""
    if params.layer_2d and ds.layer is not None:
        info, __ = layer_model(ds, params)
        if info is not None:
            return FigureKappa("layer", info, ds.layer.structure.n_prim)
    used = used_slack(ds, params.slack_average)
    if used is None or ds.bulk is None:
        return None
    return FigureKappa(used[0], used[1], ds.bulk.n_prim)


def figure_kappa_on_grid(ds: WannierDataset, params: WannierParams) -> np.ndarray | None:
    """``figure_kappa`` (W/(m·K)) at each temperature of the BoltzWann grid: the ZT total's."""
    found = figure_kappa(ds, params)
    return None if found is None else found.info.at(ds.transport.temperature)


def reference_temperature(ds: WannierDataset) -> float:
    """``T_REF`` or its nearest on the grid (K), where the maxima and κ_L are reported."""
    transport = ds.transport
    return float(transport.temperature[transport.nearest_temperature(T_REF)])


def slack_notes(ds: WannierDataset, params: WannierParams) -> list[str]:
    """Why the 2D approximation asked for is not used (spec 123 R2) or, off on a surface whose layer
    can be computed, that it is recommended (spec 149); and the note of the directional average asked for and Hill used (spec 122
    R1) when the bulk's κ_L is drawn."""
    notes = []
    used = used_slack(ds, params.slack_average)
    if params.layer_2d:
        info, reason = layer_model(ds, params)
        if info is not None:
            return []
        notes.append(unavailable_note(reason, bulk=used is not None))
    elif ds.is_surface and used is not None and layer_model(ds, params)[0] is not None:
        notes.append(recommend_2d())
    if used is not None and used[0] != params.slack_average:
        notes.append(missing_directional())
    return notes


def below_theta_notes(ds: WannierDataset, params: WannierParams) -> list[str]:
    """One note per temperature drawn below θ_a (the ZT total, R2): the layer's θ_a in 2D."""
    found = figure_kappa(ds, params)
    if found is None:
        return []
    theta = found.info.theta_a
    grid = ds.transport.temperature
    indices, __ = chosen_temperatures(params.temperatures, grid)
    message = _(
        "T = {t} K está abaixo de θ_a = {theta} K: κ_L de Slack extrapolado (superestimado), "
        "ZT subestimado"
    )
    return [
        message.format(t=f"{grid[j]:g}", theta=f"{theta:.0f}") for j in indices if grid[j] < theta
    ]


def slack_lines(ds: WannierDataset) -> list[str]:
    """The diagnostics of the model (R3): each average with v_a, θ_D, θ_a and κ_L at ``T_REF``, then
    what they share (n, γ, A)."""
    models, bulk = ds.slack, ds.bulk
    if models is None or bulk is None:
        return []
    t = reference_temperature(ds)
    line = _(
        "Slack ({average}): v_a = {v_a} m/s, θ_D = {theta_d} K, θ_a = {theta_a} K, "
        "κ_L({t} K) = {kappa} W/(m·K)"
    )
    lines = []
    for average, info in (("directional", models.directional), ("hill", models.hill)):
        if info is None:
            lines.append(missing_directional())
            continue
        lines.append(
            line.format(
                average=average_name(average),
                v_a=f"{info.v_a:.1f}",
                theta_d=f"{info.theta_d:.1f}",
                theta_a=f"{info.theta_a:.1f}",
                t=f"{t:g}",
                kappa=f"{float(info.at(t)):.3f}",
            )
        )
    hill = models.hill
    lines.append(
        _("Slack: n_prim = {n}, γ = {gamma}, A = {a}").format(
            n=bulk.n_prim, gamma=f"{hill.gamma:.3f}", a=f"{hill.a:.3e}"
        )
    )
    return lines


def density_lines(ds: WannierDataset) -> list[str]:
    """The bulk's density (M̄ / volume per atom) against thermo_pw's "Density of this solid", when
    they differ by more than ``DENSITY_TOL`` (R3)."""
    bulk, thermo = ds.bulk, ds.thermo
    if ds.layer_run or bulk is None or thermo is None:  # a layer's density has its vacuum
        return []
    if thermo.density is None or thermo.density <= 0:
        return []
    difference = bulk.density / thermo.density - 1.0
    if abs(difference) <= DENSITY_TOL:
        return []
    return [
        _(
            "Densidade do bulk {bulk} kg/m³ e do thermo_pw {thermo} kg/m³ ({difference} %): as "
            "constantes elásticas são de outra estrutura"
        ).format(
            bulk=f"{bulk.density:.2f}",
            thermo=f"{thermo.density:.2f}",
            difference=f"{100 * difference:+.2f}",
        )
    ]
