"""The section "Camada (2D)" of "Salvar grandezas" (specs 123 R5, 149): every quantity of the layer's
κ_L, when there is a layer (from its own thermo_pw or from the bulk's C_ij), and whether the figure
uses it or the bulk's (3D).

The C_ij keep thermo_pw's indices (C22, C33, C23, C44 for a layer in yz); the formulas name them as
those of the plane, C11, C22, C12, C66. Numbers with a decimal point.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

from ....i18n import _
from .data import T_REF
from .kappa_layer import layer_model, thickness
from .kappa_slack import average_name, figure_kappa, used_slack

if TYPE_CHECKING:
    from ...analysis.slack import SlackInfo
    from .data import WannierDataset
    from .params import WannierParams

__all__ = ["layer_section"]

MISSING = "—"


def _number(value: float | None, spec: str, unit: str = "") -> str:
    if value is None:
        return MISSING
    text = format(value, spec)
    return f"{text} {unit}" if unit else text


def _table(header: Iterable[str], rows: Iterable[Iterable[str]]) -> list[str]:
    header = list(header)
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return lines + ["| " + " | ".join(row) + " |" for row in rows]


def _usage(ds: WannierDataset, params: WannierParams) -> str:
    found = figure_kappa(ds, params)
    if found is not None and found.source == "layer":
        return _("A figura usa o κ_L da camada 2D.")
    if params.layer_2d:
        __, reason = layer_model(ds, params)
        return _("A figura usa o κ_L do bulk (3D): aproximação 2D indisponível ({reason}).").format(
            reason=reason
        )
    return _("A figura usa o κ_L do bulk (3D): aproximação 2D desmarcada.")


def _quantities(ds: WannierDataset, params: WannierParams) -> tuple[list[str], SlackInfo | None]:
    assert ds.layer is not None
    t, reason = thickness(ds, params)
    layer = ds.layer.at(t) if t is not None else ds.layer  # the bulk's C_ij: the moduli follow t
    moduli, structure = layer.moduli, layer.structure
    names = moduli.names
    rows = [
        (f"{name} (thermo_pw)", _number(c, ".3f", "kbar"))
        for name, c in zip(names, moduli.c, strict=True)
    ]
    if not layer.from_bulk:
        rows.append(
            (_("h (altura da célula ao longo da normal, V/A)"), _number(moduli.h, ".4f", "Å"))
        )
    rows.append((_("A (área da célula no plano)"), _number(moduli.area, ".4f", "Å²")))
    length = "t" if layer.from_bulk else "h"
    rows += [
        (f"{name}·{length} (C2D)", _number(c, ".3f", "N/m"))
        for name, c in zip(names, moduli.c2d, strict=True)
    ]
    rows += [
        ("K2D", _number(moduli.k2d, ".3f", "N/m")),
        ("Y2D", _number(moduli.y2d, ".3f", "N/m")),
        ("G2D", _number(moduli.g2d, ".3f", "N/m")),
        ("ν2D", _number(moduli.nu2d, ".5f")),
    ]
    typed = params.layer_thickness is not None and params.layer_thickness > 0
    label = _("t (digitada)") if typed else _("t (automática)")
    rows.append((label, _number(t, ".4f", "Å") if t is not None else f"{MISSING} ({reason})"))
    k3d = y3d = g3d = None
    if t is not None:
        k3d, y3d, g3d = moduli.moduli_3d(t)
    rows += [
        ("K3D = K2D/t", _number(k3d, ".3f", "GPa")),
        ("Y3D = Y2D/t", _number(y3d, ".3f", "GPa")),
        ("G3D = G2D/t", _number(g3d, ".3f", "GPa")),
        (_("ρ2D (massa da célula / A)"), _number(layer.rho2d, ".6e", "kg/m²")),
        (_("M̄ (massa atômica média da camada)"), _number(structure.m_avg, ".4f", "u")),
        (_("n (átomos da célula primitiva da camada)"), str(structure.n_prim)),
        (_("Átomos da célula da camada"), str(structure.nat)),
    ]
    v_atom = moduli.area * t / structure.nat if t is not None else None
    rows += [
        (_("Volume por átomo = A·t / átomos"), _number(v_atom, ".4f", "Å³")),
        ("v_L", _number(layer.v_l, ".3f", "m/s")),
        ("v_T", _number(layer.v_t, ".3f", "m/s")),
    ]
    info, __ = layer_model(ds, params)
    rows += [
        ("v_a", _number(info.v_a if info else None, ".3f", "m/s")),
        ("θ_D", _number(info.theta_d if info else None, ".3f", "K")),
        ("θ_a", _number(info.theta_a if info else None, ".3f", "K")),
        ("γ", _number(info.gamma if info else None, ".4f")),
        (_("A (M̄ em u, δ em Å)"), _number(info.a if info else None, ".4e")),
    ]
    return _table((_("Grandeza"), _("Valor")), rows), info


def _kappa(info: SlackInfo | None, temperature: float) -> str:
    if info is None:
        return MISSING
    text = f"{float(info.at(temperature)):.3f}"
    return f"{text} (T < θ_a)" if temperature < info.theta_a else text


def _temperatures(ds: WannierDataset, params: WannierParams, layer: SlackInfo | None) -> list[str]:
    """κ_L of the layer and of the bulk (by the panel's average) side by side."""
    used = used_slack(ds, params.slack_average)
    bulk = used[1] if used is not None else None
    name = average_name(used[0]) if used is not None else ""
    header = ["T (K)", _("κ_L da camada 2D (W/(m·K))")]
    if bulk is not None:
        header.append(_("κ_L do bulk, {average} (W/(m·K))").format(average=name))
    grid = {float(t) for t in ds.transport.temperature}
    rows = []
    for t in sorted(grid | {T_REF}):
        row = [f"{t:g}", _kappa(layer, t)]
        if bulk is not None:
            row.append(_kappa(bulk, t))
        rows.append(row)
    return _table(header, rows)


def _formulas(from_bulk: bool) -> list[str]:
    if from_bulk:
        first = (
            "C2D = t·C",
            _("C do thermo_pw do bulk no plano da superfície: a camada como uma fatia do bulk"),
        )
    else:
        first = (
            "C2D = h·C",
            _("h = V/A, a altura da célula da camada (vácuo e camada) ao longo da normal"),
        )
    items = (
        first,
        ("K2D = (C11 + C22 + 2·C12)/4", _("o módulo da camada; C11, C22, C12 e C66 os do plano")),
        ("Y2D = (C11·C22 − C12²)/C11", _("o módulo de Young ao longo do segundo eixo do plano")),
        ("G2D = C66", _("o módulo de cisalhamento")),
        ("ν2D = (K2D − G2D)/(K2D + G2D)", _("a razão de Poisson")),
        ("X3D = X2D/t", _("os módulos “quase 3D” da camada de espessura t")),
        (
            "t = N·v_bulk/A",
            _(
                "quando não digitada: N os átomos da camada de elementos do bulk e v_bulk o volume por "
                "átomo do bulk, a espessura da correção de superfície"
            ),
        ),
        (
            "v_L = √((K2D + G2D)/ρ2D), v_T = √(G2D/ρ2D)",
            _(
                "ρ2D = massa da célula da camada / A; numa folha isotrópica, "
                "√(Y2D/(ρ2D(1 − ν2D²))) e √(Y2D/(2ρ2D(1 + ν2D)))"
            ),
        ),
        (
            "v_a = [(1/v_L³ + 2/v_T³)/3]^(−1/3)",
            _("o modo fora do plano (ZA) entra com v_T, como o segundo modo transversal"),
        ),
        (
            "γ = (3/2)·(1 + ν2D)/(2 − 3ν2D)",
            _("a relação de Belomestnykh & Tesleva, deduzida para 3D (não verificada em 2D)"),
        ),
        (
            "κ_L = A·M̄·δ·n^(1/3)·θ_a³ / (γ²·T)",
            _("o Slack do bulk com M̄, n e volume por átomo A·t / átomos da camada, em W/(m·K)"),
        ),
    )
    return [f"- `{formula}`: {text}" for formula, text in items]


def layer_section(ds: WannierDataset, params: WannierParams) -> list[str]:
    """The lines of the section, or none without a layer."""
    if ds.layer is None:
        return []
    folder = ds.sources.thermo_pw
    where = folder if folder is not None else (ds.thermo_file.parent if ds.thermo_file else None)
    if ds.layer.from_bulk:
        source = _("Pasta do thermo_pw do bulk (C2D = t·C): {path}")
    else:
        source = _("Pasta do thermo_pw da camada (C2D = h·C): {path}")
    table, info = _quantities(ds, params)
    return [
        "## " + _("Camada (2D)"),
        "",
        "- " + source.format(path=f"`{where}`"),
        "- " + _("Plano da camada: {plane}").format(plane=ds.layer.moduli.plane),
        "- " + _usage(ds, params),
        "",
        *table,
        "",
        *_temperatures(ds, params, info),
        "",
        "### " + _("Fórmulas da camada"),
        "",
        *_formulas(ds.layer.from_bulk),
        "",
    ]
