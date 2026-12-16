"""κ_L of Slack in the Wannier90 figures (spec 122): the directional average of thermo_pw by default and
Hill as a choice, the range T < θ_a, the diagnostics of both averages and "Salvar grandezas". No Qt.

The tree is the user's illite slab with its thermo_pw run (``wannier_helpers``); the BoltzWann grid
has T = 50, 100, 200, …, 900 K. thermo_pw prints "Average Debye sound velocity = 3544.333 m/s" and
"Debye temperature = 457.482 K"; the Hill V_P and V_G give v_a = 3973.4 m/s.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest
from matplotlib.figure import Figure

from qe_studio.core.analysis.slack import slack_models
from qe_studio.core.calculations import module_for
from qe_studio.core.calculations.params import ordered_sections
from qe_studio.core.calculations.wannier90.diagnostics import diagnostic_groups
from qe_studio.core.calculations.wannier90.kappa_slack import (
    missing_directional,
    no_kappa,
    used_slack,
)
from qe_studio.core.calculations.wannier90.params import WannierParams
from qe_studio.core.calculations.wannier90.quantities import (
    quantities_markdown,
    save_quantities,
)
from qe_studio.core.config import AppConfig
from qe_studio.core.detection import FigureTarget
from qe_studio.core.plotting.plot_file import apply_stored
from qe_studio.core.plotting.session import load_plot
from qe_studio.core.plotting.style import figure_style
from qe_studio.core.sniff import SniffCache

from wannier_helpers import wannier_project, write_fingerprint

FIGURES = module_for("wannier90").figures

THERMO_OUT = "thermo/scf-thermo.out"
EXTRAPOLATION = "T < θ_a: extrapolação"


@pytest.fixture
def project(tmp_path):
    proj = wannier_project(tmp_path / "raiz")
    write_fingerprint(proj / "7_w90")
    return proj


def without_directional(project: Path) -> None:
    """The thermo_pw output without its "Average Debye sound velocity" line (a copy in tmp)."""
    path = project / THERMO_OUT
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    path.write_text(
        "".join(line for line in lines if "Average Debye sound velocity" not in line),
        encoding="utf-8",
    )


def load(project: Path, kind: str):
    sniff = SniffCache().sniff
    result, dataset = load_plot(FigureTarget(project / "7_w90", kind, None, sniff), sniff)
    module = result.module
    return module, dataset, module.default_params(AppConfig(), dataset)


def draw(module, dataset, params):
    figure = Figure()
    info = module.render(figure, dataset, params, figure_style(params.background))
    return figure, info


# -- R1: the average ------------------------------------------------------------------------------
def test_the_directional_average_is_the_default_and_hill_a_choice(project):
    module, dataset, params = load(project, "w90_kappa_l")
    assert params.slack_average == "directional"
    average, info = used_slack(dataset, params.slack_average)
    assert average == "directional" and info.v_a == 3544.333
    assert float(info.at(300.0)) == pytest.approx(2.643, abs=5e-4)
    assert dataset.thermo is not None and dataset.thermo.debye == 457.482
    assert info.theta_d == pytest.approx(dataset.thermo.debye, abs=0.01)  # thermo_pw's own
    assert module.automatic_title(dataset, params) == (
        "κ_L de Slack do bulk, média direcional (n = 19, θ_a = 171 K, γ = 1.61)"
    )

    params.slack_average = "hill"
    average, info = used_slack(dataset, params.slack_average)
    assert average == "hill" and info.v_a == pytest.approx(3973.4, abs=0.05)
    assert float(info.at(300.0)) == pytest.approx(3.723, abs=5e-4)
    assert info.theta_d == pytest.approx(512.9, abs=0.05)
    assert module.automatic_title(dataset, params) == (
        "κ_L de Slack do bulk, média de Hill (n = 19, θ_a = 192 K, γ = 1.61)"
    )


def test_without_the_directional_velocity_hill_is_used_with_a_note(project):
    without_directional(project)
    module, dataset, params = load(project, "w90_kappa_l")
    assert dataset.slack is not None and dataset.slack.directional is None
    assert params.slack_average == "directional"  # asked for, not there
    figure, info = draw(module, dataset, params)
    assert missing_directional() in info.notes
    assert missing_directional() == (
        "O thermo_pw não imprimiu a velocidade média de Debye: usada a média de Hill"
    )
    assert "média de Hill" in figure.get_suptitle()
    temperatures, values = figure.axes[0].get_lines()[0].get_data()
    assert float(values[0] * temperatures[0] / 300.0) == pytest.approx(3.723, abs=5e-4)

    zt, dataset, params = load(project, "w90_zt")
    __, info = draw(zt, dataset, params)
    assert missing_directional() in info.notes


def test_the_average_changes_the_zt_total_and_its_csv(project):
    module, dataset, params = load(project, "w90_zt")
    directional = module.values(dataset, params)
    table = module.table(dataset, params)
    params.slack_average = "hill"
    hill = module.values(dataset, params)
    other = module.table(dataset, params)
    assert (directional > hill).any()  # a lower κ_L, a higher ZT
    assert [c.name for c in table.columns] == [c.name for c in other.columns]
    assert any(
        (a.values != b.values).any()
        for a, b in zip(table.columns[1:], other.columns[1:], strict=True)
    )


def test_the_kappa_l_csv_follows_the_average(project):
    module, dataset, params = load(project, "w90_kappa_l")
    directional = module.table(dataset, params).columns[1].values
    params.slack_average = "hill"
    hill = module.table(dataset, params).columns[1].values
    assert hill / directional == pytest.approx((3973.374 / 3544.333) ** 3, rel=1e-4)


def test_a_plot_file_of_before_opens_with_the_directional_average():
    """Decision 1 of the spec: a ``.plot`` written before has no ``slack_average``."""
    fresh = WannierParams()
    assert apply_stored(fresh, {"title": "old", "show_legend": False}) == []
    assert fresh.slack_average == "directional" and fresh.mark_theta_a
    assert apply_stored(fresh, {"slack_average": "voigt"}) == ["slack_average"]
    assert fresh.slack_average == "directional"


# -- R2: where the model holds --------------------------------------------------------------------
def spans(ax) -> list[tuple[float, float]]:
    return [(p.get_x(), p.get_x() + p.get_width()) for p in ax.patches]


def vertical_lines(ax) -> list[float]:
    found = []
    for line in ax.get_lines():
        xs = list(line.get_xdata())
        if len(xs) == 2 and xs[0] == xs[1]:
            found.append(float(xs[0]))
    return found


def test_the_kappa_l_figure_marks_the_range_below_theta_a(project):
    module, dataset, params = load(project, "w90_kappa_l")
    figure, __ = draw(module, dataset, params)
    (ax,) = figure.axes
    ((start, end),) = spans(ax)
    assert start == 50.0 and end == pytest.approx(171.44, abs=0.01)
    assert vertical_lines(ax) == [pytest.approx(171.44, abs=0.01)]
    legend = ax.get_legend()
    assert legend is not None and [t.get_text() for t in legend.get_texts()] == [EXTRAPOLATION]
    curve = ax.get_lines()[0].get_ydata()

    params.mark_theta_a = False
    figure, __ = draw(module, dataset, params)
    (ax,) = figure.axes
    assert spans(ax) == [] and vertical_lines(ax) == [] and ax.get_legend() is None
    assert list(ax.get_lines()[0].get_ydata()) == list(curve)  # the curve does not change


def test_theta_a_below_the_first_temperature_marks_nothing(project):
    module, dataset, params = load(project, "w90_kappa_l")
    bulk, thermo = dataset.bulk, dataset.thermo
    assert bulk is not None and thermo is not None and thermo.sound is not None
    slow = slack_models(
        bulk.m_avg, bulk.v_atom, bulk.n_prim, 6391.53, 3569.0, 0.27139, v_debye=500.0
    )
    assert slow.directional is not None and slow.directional.theta_a < 50.0
    figure, __ = draw(module, replace(dataset, slack=slow), params)
    assert spans(figure.axes[0]) == [] and figure.axes[0].get_legend() is None


def test_the_zt_total_notes_each_temperature_drawn_below_theta_a(project):
    module, dataset, params = load(project, "w90_zt")
    params.temperatures = "100, 300"
    __, info = draw(module, dataset, params)
    below = [note for note in info.notes if "abaixo de θ_a" in note]
    assert below == [
        "T = 100 K está abaixo de θ_a = 171 K: κ_L de Slack extrapolado (superestimado), "
        "ZT subestimado"
    ]
    params.temperatures = "300"
    __, info = draw(module, dataset, params)
    assert not any("abaixo de θ_a" in note for note in info.notes)


# -- R3: the diagnostics --------------------------------------------------------------------------
def test_the_diagnostics_show_both_averages(project):
    __, dataset, __ = load(project, "w90_kappa_l")
    lines = diagnostic_groups(dataset)["thermo"]
    assert (
        "Slack (média direcional): v_a = 3544.3 m/s, θ_D = 457.5 K, θ_a = 171.4 K, "
        "κ_L(300 K) = 2.643 W/(m·K)"
    ) in lines
    assert (
        "Slack (média de Hill): v_a = 3973.4 m/s, θ_D = 512.9 K, θ_a = 192.2 K, "
        "κ_L(300 K) = 3.723 W/(m·K)"
    ) in lines
    assert "Slack: n_prim = 19, γ = 1.608, A = 3.161e-06" in lines
    assert not any(line.startswith("Densidade") for line in lines)


def test_a_bulk_of_another_density_is_reported(project):
    __, dataset, __ = load(project, "w90_kappa_l")
    thermo = dataset.thermo
    assert thermo is not None and thermo.density == 2829.98
    other = replace(dataset, thermo=replace(thermo, density=thermo.density * 1.01))
    lines = diagnostic_groups(other)["thermo"]
    assert (
        "Densidade do bulk 2829.98 kg/m³ e do thermo_pw 2858.28 kg/m³ (-0.99 %): as constantes "
        "elásticas são de outra estrutura"
    ) in lines
    close = replace(dataset, thermo=replace(thermo, density=thermo.density * 1.004))
    assert not any(line.startswith("Densidade") for line in diagnostic_groups(close)["thermo"])


# -- the panel ------------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", FIGURES)
def test_only_kappa_l_and_zt_have_the_slack_section(project, kind):
    module, dataset, __ = load(project, kind)
    fields = [f.name for f in module.param_schema(dataset) if f.section == "slack"]
    layer = ["layer_2d", "layer_thickness"]  # the slab: the 2D correction (spec 123)
    expected = {
        "w90_kappa_l": ["slack_average", "mark_theta_a", *layer, "save_quantities"],
        "w90_zt": ["slack_average", *layer, "save_quantities"],
        "w90_zt_t": ["slack_average", "mark_theta_a", *layer, "save_quantities"],  # spec 127
    }
    assert fields == expected.get(kind, [])
    sections = [s.id for s in ordered_sections(module)]
    assert ("slack" in sections) == (kind in expected)
    if kind in expected:
        assert sections.index("slack") == sections.index("style") - 1


# -- R4: "Salvar grandezas" -----------------------------------------------------------------------
def test_saving_twice_keeps_the_first_file_and_writes_a_second(project):
    module, dataset, params = load(project, "w90_zt")
    folder = project / "7_w90"
    first = module.run_action("save_quantities", dataset, params, folder)
    assert first == folder / "plots" / "ilite_grandezas.md"
    text = first.read_text(encoding="utf-8")
    second = save_quantities(dataset, params, folder)
    assert second == folder / "plots" / "ilite_grandezas_2.md"
    assert first.read_text(encoding="utf-8") == text
    assert "| Grandeza | Direcional (thermo_pw) — usada | Hill (isotrópica) |" in text
    assert "| κ_L a 300 K (W/(m·K)) | 2.643 | 3.723 |" in text
    assert "| κ_L a 100 K (W/(m·K)) | 7.928 (T < θ_a) | 11.170 (T < θ_a) |" in text
    for value in ("3544.333 m/s", "6391.530 m/s", "3568.997 m/s", "0.27139", "457.482 K"):
        assert value in text
    assert "| Densidade do thermo_pw | 2829.98 kg/m³ | scf-thermo.out |" in text
    assert "Anderson" in text and "Morelli" in text and str(folder) in text


def test_the_file_marks_hill_when_it_is_the_one_used(project):
    without_directional(project)
    __, dataset, params = load(project, "w90_kappa_l")
    text = quantities_markdown(dataset, params, datetime(2026, 12, 1, 9, 30))
    assert "| Grandeza | Direcional (thermo_pw) | Hill (isotrópica) — usada |" in text
    assert missing_directional() in text and "2026-12-01 09:30" in text


def test_without_kappa_l_the_button_is_off_with_the_reason(project):
    module, dataset, params = load(project, "w90_kappa_l")
    (enabled,) = [f for f in module.param_schema(dataset) if f.kind == "action"]
    assert enabled.action is not None and enabled.action.unavailable == ""
    empty = replace(dataset, slack=None, layer=None)  # neither the bulk's κ_L nor a layer's
    (button,) = [f for f in module.param_schema(empty) if f.kind == "action"]
    assert button.action is not None and button.action.unavailable == no_kappa()
    assert no_kappa() == "Sem κ_L: faltam o thermo_pw (V_P, V_G, ν) ou o bulk"
    with pytest.raises(ValueError, match="Sem κ_L"):
        save_quantities(empty, params, project / "7_w90")
    assert not (project / "7_w90" / "plots" / "ilite_grandezas.md").exists()
