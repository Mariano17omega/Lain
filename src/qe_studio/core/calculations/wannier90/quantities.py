""" "Salvar grandezas" of the κ_L and ZT total figures (spec 122 R4): every quantity of the Slack model
in a Markdown file, to check later without opening the original files.

``<seed>_grandezas.md`` goes where the figure's exports go (``plots/``; ``plots_remote/`` in the scratch
copy of a remote plot), never over a file (``_2``, ``_3``…), in the interface language, like "Salvar
resumo" (spec 110): the folder, the date and the files read; the inputs; both averages side by side,
the one in use marked; the 2D layer when there is one (specs 123, 149, ``quantities_layer.py``); the
formulas with their sources. With the thermo_pw of a layer there is no 3D κ_L: only its section. Numbers with a decimal point.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from ....i18n import _
from ...analysis.slack import SlackInfo
from ...files.unique_names import write_new
from ...plotting.names import plots_folder
from .data import T_REF
from .kappa_slack import figure_kappa, missing_directional, no_kappa
from .quantities_layer import layer_section

if TYPE_CHECKING:
    from .data import WannierDataset
    from .params import WannierParams

__all__ = ["SUFFIX", "quantities_markdown", "save_quantities"]

SUFFIX = "_grandezas.md"  # file data: the same name in every language
MISSING = "—"
SOURCES = (
    "G. A. Slack, *The thermal conductivity of nonmetallic crystals*, Solid State Phys. 34, 1 (1979).",
    "D. T. Morelli, G. A. Slack, *High lattice thermal conductivity solids*, in *High Thermal "
    "Conductivity Materials* (Springer, 2006), pp. 37–68.",
    "C. L. Julian, *Theory of heat conduction in rare-gas crystals*, Phys. Rev. 137, A128 (1965).",
    "O. L. Anderson, *A simplified method for calculating the Debye temperature from elastic "
    "constants*, J. Phys. Chem. Solids 24, 909 (1963).",
    "V. N. Belomestnykh, E. P. Tesleva, Tech. Phys. 49, 1098 (2004).",
    "thermo_pw, `lib/debye_module.f90` (`compute_average_sound`).",
)


def _number(value: float | None, spec: str, unit: str = "") -> str:
    if value is None:
        return MISSING
    text = format(value, spec)
    return f"{text} {unit}" if unit else text


def _table(header: Iterable[str], rows: Iterable[Iterable[str]]) -> list[str]:
    header = list(header)
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return lines + ["| " + " | ".join(row) + " |" for row in rows]


def _inputs(ds: WannierDataset) -> list[str]:
    bulk, thermo = ds.bulk, ds.thermo
    assert bulk is not None and thermo is not None
    from_bulk = ds.bulk_file.name if ds.bulk_file is not None else "bulk"
    from_thermo = ds.thermo_file.name if ds.thermo_file is not None else "thermo_pw"
    hill, sound = thermo.hill, thermo.sound
    rows = [
        (_("M̄ (massa atômica média)"), _number(bulk.m_avg, ".4f", "u"), from_bulk),
        (_("Volume por átomo"), _number(bulk.v_atom, ".4f", "Å³"), from_bulk),
        (_("δ = (V/átomo)^(1/3)"), _number(bulk.v_atom ** (1 / 3), ".4f", "Å"), from_bulk),
        (_("n (átomos da célula primitiva)"), str(bulk.n_prim), from_bulk),
        (_("Átomos da célula do bulk"), str(bulk.nat), from_bulk),
        (
            _("Densidade do bulk (M̄ / volume por átomo)"),
            _number(bulk.density, ".2f", "kg/m³"),
            from_bulk,
        ),
        (_("Densidade do thermo_pw"), _number(thermo.density, ".2f", "kg/m³"), from_thermo),
        ("B (Hill)", _number(hill.bulk if hill else None, ".3f", "kbar"), from_thermo),
        ("Y (Hill)", _number(hill.young if hill else None, ".3f", "kbar"), from_thermo),
        ("G (Hill)", _number(hill.shear if hill else None, ".3f", "kbar"), from_thermo),
        ("ν (Hill)", _number(hill.poisson if hill else None, ".5f"), from_thermo),
        ("V_P (Hill)", _number(sound.vp if sound else None, ".3f", "m/s"), from_thermo),
        ("V_G (Hill)", _number(sound.vg if sound else None, ".3f", "m/s"), from_thermo),
        (
            _("Velocidade média de Debye (direcional)"),
            _number(thermo.debye_velocity, ".3f", "m/s"),
            from_thermo,
        ),
        (_("θ_D impresso pelo thermo_pw"), _number(thermo.debye, ".3f", "K"), from_thermo),
    ]
    return _table((_("Grandeza"), _("Valor"), _("Origem")), rows)


def _kappa(info: SlackInfo | None, temperature: float) -> str:
    if info is None:
        return MISSING
    text = f"{float(info.at(temperature)):.3f}"
    return f"{text} (T < θ_a)" if temperature < info.theta_a else text


def _averages(ds: WannierDataset, used: str) -> list[str]:
    models = ds.slack
    assert models is not None
    columns = (("directional", _("Direcional (thermo_pw)")), ("hill", _("Hill (isotrópica)")))
    header = [_("Grandeza")]
    for average, name in columns:
        header.append(_("{name} — usada").format(name=name) if average == used else name)
    infos = (models.directional, models.hill)

    def row(label: str, value: str, spec: str) -> list[str]:
        cells = [_number(getattr(i, value), spec) if i is not None else MISSING for i in infos]
        return [label, *cells]

    rows = [
        row("v_a (m/s)", "v_a", ".3f"),
        row("θ_D (K)", "theta_d", ".3f"),
        row("θ_a (K)", "theta_a", ".3f"),
        row("γ", "gamma", ".4f"),
        row(_("A (M̄ em u, δ em Å)"), "a", ".4e"),
        row("κ_L·T (W/m)", "kt", ".2f"),
    ]
    grid = {float(t) for t in ds.transport.temperature}
    for t in sorted(grid | {T_REF}):
        label = _("κ_L a {t} K (W/(m·K))").format(t=f"{t:g}")
        rows.append([label, *(_kappa(info, t) for info in infos)])
    lines = _table(header, rows)
    if models.directional is None:
        lines += ["", missing_directional()]
    return lines


def _formulas() -> list[str]:
    items = (
        (
            "v_a = [(1/V_P³ + 2/V_G³)/3]^(−1/3)",
            _("média de Hill, o agregado isotrópico (Anderson, 1963)"),
        ),
        (
            "v_a = ⟨1/v³⟩^(−1/3)",
            _(
                "média direcional dos três modos acústicos sobre as direções, da equação de "
                "Christoffel com o tensor elástico inteiro (thermo_pw)"
            ),
        ),
        ("θ_D = (ħ/k_B)·(6π²·N/V)^(1/3)·v_a", _("N/V = 1 / volume por átomo")),
        ("θ_a = θ_D·n^(−1/3)", _("n = átomos da célula primitiva")),
        (
            "γ = (3/2)·(1 + ν)/(2 − 3ν)",
            _("Grüneisen pelo ν de Hill (Belomestnykh & Tesleva, 2004)"),
        ),
        ("A = 2.43·10⁻⁶ / (1 − 0.514/γ + 0.228/γ²)", _("M̄ em u e δ em Å (Julian, 1965)")),
        (
            "κ_L = A·M̄·δ·n^(1/3)·θ_a³ / (γ²·T)",
            _(
                "vale para T ≳ θ_a, o regime de Umklapp; abaixo de θ_a é uma extrapolação, que "
                "superestima κ_L e subestima o ZT (Slack, 1979; Morelli & Slack, 2006)"
            ),
        ),
    )
    return [f"- `{formula}`: {text}" for formula, text in items]


def quantities_markdown(ds: WannierDataset, params: WannierParams, now: datetime) -> str:
    """The file's text. Raises ``ValueError`` without κ_L."""
    found = figure_kappa(ds, params)
    if ds.slack is None and found is None:
        raise ValueError(no_kappa())
    bulk: list[str] = []  # the sections of the bulk's κ_L (none with the thermo_pw of a layer)
    if ds.slack is not None:
        used, __ = ds.slack.used(params.slack_average)
        if found is not None and found.source == "layer":
            used = ""  # the figure uses the layer's κ_L (spec 123): no average is in use
        bulk = [
            "## " + _("Entradas"),
            "",
            *_inputs(ds),
            "",
            "## " + _("As duas médias das velocidades do som"),
            "",
            *_averages(ds, used),
            "",
        ]
    files = (ds.bulk_file, ds.thermo_file, ds.layer_input)
    read = [path for path in files if path is not None]
    lines = [
        "# " + _("Grandezas do κ_L de Slack: {seed}").format(seed=ds.seed),
        "",
        "- " + _("Pasta: {path}").format(path=f"`{ds.folder}`"),
        "- " + _("Data: {date}").format(date=f"{now:%Y-%m-%d %H:%M}"),
        "- " + _("Arquivos lidos: {files}").format(files=", ".join(f"`{p}`" for p in read)),
        "",
        *bulk,
        *layer_section(ds, params),
        "## " + _("Fórmulas"),
        "",
        *_formulas(),
        "",
        "## " + _("Fontes"),
        "",
        *(f"- {source}" for source in SOURCES),
    ]
    return "\n".join(lines) + "\n"


def save_quantities(ds: WannierDataset, params: WannierParams, folder: Path) -> Path:
    """Worker: write ``<seed>_grandezas.md`` in ``folder``'s ``plots/`` (made if missing, never
    ``folder`` itself) or its first free ``_2``, ``_3``… Raises ``ValueError`` without κ_L and
    ``OSError`` when it cannot be written."""
    text = quantities_markdown(ds, params, datetime.now())
    plots = plots_folder(Path(folder))
    plots.mkdir(exist_ok=True)
    return write_new(plots / f"{ds.seed}{SUFFIX}", text, first=2)
