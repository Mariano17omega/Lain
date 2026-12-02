"""The review of the Wannier90 figures (spec 121), without Qt: whole DFT gaps, the windows as
Wannier90 reads them and drawn with their edges and values, the comparison along the whole path,
the curves of the bands figure, the automatic values the panel shows and the figure "Gerar Plot"
makes.

The tree is the user's illite slab with MeHg (``wannier_helpers``): E_F = −0.533 eV, outer window
[−10, +5], frozen [−5.011, +1.0], DFT gaps [−0.567, −0.339] and [+0.005, +1.499] eV, and the
MeHg band inside the second, with no DFT partner.
"""

from __future__ import annotations

import numpy as np
import pytest
from matplotlib.figure import Figure

from qe_studio.core.analysis.band_match import path_mismatches
from qe_studio.core.calculations import module_for
from qe_studio.core.calculations.params import CommonParams, common_automatic
from qe_studio.core.calculations.wannier90.data import energy_windows, gaps_reaching
from qe_studio.core.calculations.wannier90.figure_sources import chosen_figures, figure_rows
from qe_studio.core.config import AppConfig
from qe_studio.core.detection import FigureTarget, detect_folder
from qe_studio.core.plotting.session import load_plot
from qe_studio.core.plotting.style import figure_style
from qe_studio.core.project.folder_memory import FolderMemory
from qe_studio.core.qe.wannier90.win import read_win
from qe_studio.core.sniff import SniffCache

from wannier_helpers import wannier_project, write_fingerprint

FIGURES = module_for("wannier90").figures


@pytest.fixture
def project(tmp_path):
    proj = wannier_project(tmp_path / "raiz")
    write_fingerprint(proj / "7_w90")
    return proj


def load(project, kind: str):
    sniff = SniffCache().sniff
    result, dataset = load_plot(FigureTarget(project / "7_w90", kind, None, sniff), sniff)
    module = result.module
    return module, dataset, module.default_params(AppConfig(), dataset)


def draw(module, dataset, params) -> Figure:
    figure = Figure()
    module.render(figure, dataset, params, figure_style(params.background))
    return figure


def legend(ax) -> list[str]:
    return ax.get_legend_handles_labels()[1]


# -- gaps -----------------------------------------------------------------------------------------
def test_a_gap_past_the_scripts_3_ev_is_kept_whole():
    # The 010 slab: bands up to +0.432 eV, the conduction band from +4.196 eV.
    ranges = [(-20.0, -18.0), (-12.0, 0.2), (0.35, 0.432), (4.196, 9.0)]
    assert gaps_reaching(ranges, (-10.0, 8.5)) == ((0.2, 0.35), (0.432, 4.196))
    # A gap that crosses an end of the span is whole too; one outside it is left out.
    assert gaps_reaching(ranges, (-11.0, 0.25)) == ((0.2, 0.35),)
    assert gaps_reaching(ranges, (-25.0, -11.0)) == ((-18.0, -12.0),)


def test_every_figure_shades_the_gaps_of_the_dataset(project):
    for kind in ("w90_bands", "w90_dos", "w90_seebeck"):
        module, dataset, params = load(project, kind)
        params.show_frozen = False
        figure = draw(module, dataset, params)
        spans = figure.axes[0].patches
        vertical = kind == "w90_bands"
        found = sorted(
            (p.get_y(), p.get_y() + p.get_height())
            if vertical
            else (p.get_x(), p.get_x() + p.get_width())
            for p in spans
        )
        assert found == pytest.approx(sorted(dataset.gaps)), kind


def test_the_diagnostics_list_the_gaps_without_a_range(project):
    __, dataset, __ = load(project, "w90_bands")
    text = "\n".join(dataset.diagnostics)
    assert "Gaps DFT (E − E_F, eV): [-0.567, -0.339], [+0.005, +1.499]" in text


# -- the windows ----------------------------------------------------------------------------------
WIN = """num_wann = 4
dis_win_min = -10.533
dis_win_max = 4.467
dis_froz_max = 0.467
"""


def test_the_windows_are_read_as_wannier90_does():
    eig = np.array([[-20.0, 3.0], [-19.0, 9.0]])
    outer, frozen = energy_windows(read_win(WIN), -0.533, eig)
    assert outer == pytest.approx((-10.0, 5.0))
    assert frozen == pytest.approx((-10.0, 1.0))  # no dis_froz_min: the outer window's bottom
    outer, frozen = energy_windows(read_win("dis_froz_max = 0.467\n"), -0.533, eig)
    assert outer == pytest.approx((-19.467, 9.533))  # no dis_win_*: the .eig's extremes
    assert frozen == pytest.approx((-19.467, 1.0))
    assert energy_windows(read_win("dis_win_max = 4.467\n"), -0.533, eig)[1] is None
    assert energy_windows(read_win(WIN), None, eig) == (None, None)


def test_each_window_has_its_edges_and_values(project):
    module, dataset, params = load(project, "w90_bands")
    params.show_outer, params.shade_gaps = True, False
    (ax,) = draw(module, dataset, params).axes
    labels = legend(ax)
    assert "janela externa [-10.00, +5.00] eV" in labels
    assert "janela congelada [-5.01, +1.00] eV" in labels
    edges = sorted(
        round(float(line.get_ydata()[0]), 3)
        for line in ax.get_lines()
        if line.get_linestyle() in ("--", ":") and len(set(line.get_ydata())) == 1
    )
    assert -5.011 in edges and 1.0 in edges and -10.0 in edges and 5.0 in edges
    params.show_outer = params.show_frozen = False
    (ax,) = draw(module, dataset, params).axes
    assert not [label for label in legend(ax) if label.startswith("janela")]


# -- the whole path -------------------------------------------------------------------------------
def test_path_mismatches_mark_both_ways():
    x = np.linspace(0.0, 1.0, 11)
    dft = np.array([np.full(11, -1.0), np.full(11, 0.5), np.full(11, 3.0)])
    w90 = np.array([np.full(11, -1.01), np.full(11, 2.0), np.full(11, 3.02)])  # 0.5 → 2.0
    found = path_mismatches(x, w90, x, dft, (-2.0, 1.0), (-2.0, 2.5), 0.05)
    assert [e for __, e in found.w90] == [2.0] * 11  # the extra Wannier90 band
    assert [e for __, e in found.dft] == [0.5] * 11  # the frozen DFT state it lacks
    # A DFT state within ``tol`` of the frozen window's edge is not judged.
    edge = path_mismatches(x, w90, x, dft, (-2.0, 0.52), (-2.0, 1.9), 0.05)
    assert edge.dft == ()
    # Above the last DFT band there is nothing to compare with.
    assert path_mismatches(x, w90 + 5.0, x, dft, None, (-10.0, 10.0), 0.05).w90 == ()


def test_the_meh_g_band_in_the_gap_is_marked_along_the_path(project):
    module, dataset, params = load(project, "w90_bands")
    check = dataset.path_check
    assert check is not None and check.dft == ()
    in_gap = [(x, e) for x, e in check.w90 if 0.1 < e < 1.4]
    ticks = set(np.round(dataset.dft.ticks, 4))
    assert len({round(x, 4) for x, __ in in_gap} - ticks) > 40  # not only the 5 points
    (ax,) = draw(module, dataset, params).axes
    assert "Wannier90 sem par DFT (> 50 meV)" in legend(ax)
    text = "\n".join(dataset.diagnostics)
    assert "Ao longo do caminho DFT (81 pontos k): 109 estados do Wannier90 sem par DFT" in text


def test_without_the_bands_folder_the_points_are_marked(project):
    (project / "7_w90" / "fingerprint.md").unlink()
    module, dataset, params = load(project, "w90_bands")
    assert dataset.path_check is None and dataset.spurious
    (ax,) = draw(module, dataset, params).axes
    assert "Wannier90 sem par DFT (> 50 meV)" in legend(ax)


# -- the curves -----------------------------------------------------------------------------------
def test_either_set_of_bands_can_be_hidden(project):
    module, dataset, params = load(project, "w90_bands")
    params.show_dft = False
    (ax,) = draw(module, dataset, params).axes
    assert "Wannier90" in legend(ax) and "DFT (bands.x)" not in legend(ax)
    params.show_dft, params.show_w90 = True, False
    (ax,) = draw(module, dataset, params).axes
    assert "Wannier90" not in legend(ax) and "DFT (bands.x)" in legend(ax)
    table = module.table(dataset, params)
    assert table is not None
    names = [column.name for column in table.columns]
    assert names[0].startswith("k DFT") and not any("Wannier90" in n for n in names)


@pytest.mark.parametrize(
    "trace, style, marker", [("line", "-", "None"), ("markers", "None", "s"), ("both", "-", "s")]
)
def test_wannier90_is_a_line_markers_or_both(project, trace, style, marker):
    module, dataset, params = load(project, "w90_bands")
    params.w90_trace, params.w90_marker, params.w90_marker_size = trace, "s", 4.5
    (ax,) = draw(module, dataset, params).axes
    (line,) = [line for line in ax.get_lines() if line.get_label() == "Wannier90"]
    assert (line.get_linestyle(), line.get_marker()) == (style, marker)
    if marker != "None":
        assert line.get_markersize() == 4.5


def test_the_bands_figure_has_the_new_fields_and_its_legend_beside_the_axes(project):
    module, dataset, params = load(project, "w90_bands")
    names = {field.name for field in module.param_schema(dataset)}
    assert {"show_outer", "mark_unmatched", "dft_color", "outer_color", "unmatched_color"} <= names
    assert {"show_dft", "show_w90", "w90_trace", "w90_marker", "w90_marker_size"} <= names
    assert (params.legend_loc, params.legend_frame, params.figure_width) == ("outside", True, 9.0)
    __, __, dos = load(project, "w90_dos")
    assert dos.legend_loc != "outside" and dos.figure_width == 6.0


# -- what the panel shows -------------------------------------------------------------------------
@pytest.mark.parametrize("kind", FIGURES)
def test_the_automatic_title_is_the_drawn_one(project, kind):
    module, dataset, params = load(project, kind)
    figure = draw(module, dataset, params)
    auto = module.automatic_values(dataset, params, figure_style(params.background))
    drawn = figure.get_suptitle() or figure.axes[0].get_title()
    assert auto["title"] == drawn and drawn


def test_the_transport_title_follows_the_temperatures_and_a_typed_one_wins(project):
    module, dataset, params = load(project, "w90_sigma")
    style = figure_style(params.background)
    assert module.automatic_values(dataset, params, style)["title"].endswith("T = 300 K, τ = 1 fs")
    params.temperatures = "100, 300"
    assert module.automatic_values(dataset, params, style)["title"].endswith("— τ = 1 fs")
    params.title = "Ilita (001)"
    auto = module.automatic_values(dataset, params, style)
    assert "title" not in auto and draw(module, dataset, params).get_suptitle() == "Ilita (001)"


def test_the_mu_window_and_the_text_sizes_left_automatic(project):
    module, dataset, params = load(project, "w90_seebeck")
    auto = module.automatic_values(dataset, params, figure_style(params.background))
    assert (auto["mu_min"], auto["mu_max"]) == pytest.approx((-1.5, 2.5), abs=1e-3)
    params.mu_min = -1.0
    assert "mu_min" not in module.automatic_values(dataset, params, figure_style("#ffffff"))
    common = CommonParams(font_size=12.0, tick_size=8.0)
    assert common_automatic(common) == {"legend_size": pytest.approx(10.2), "label_size": 12.0}


def test_the_dft_color_left_empty_is_the_texts(project):
    module, dataset, params = load(project, "w90_bands")
    style = figure_style("#000000")
    assert module.automatic_values(dataset, params, style)["dft_color"] == style.text


# -- the figure "Gerar Plot" makes ----------------------------------------------------------------
def test_one_chosen_figure_opens_alone_and_one_that_cannot_says_why():
    figures = [("w90_bands", ""), ("w90_kappa_l", "Sem a pasta do thermo_pw")]
    assert chosen_figures(figures, None) == (["w90_bands"], [figures[1]])
    assert chosen_figures(figures, "w90_bands") == (["w90_bands"], [])
    assert chosen_figures(figures, "w90_kappa_l") == ([], [figures[1]])
    assert chosen_figures(figures, "gone") == (["w90_bands"], [figures[1]])  # all of them


def test_the_choice_is_kept_per_folder(project, tmp_path):
    memory = FolderMemory(tmp_path / "folders.json", root=project.parent)
    folder = project / "7_w90"
    assert memory.figure_choice(folder) is None
    memory.set_figure_choice(folder, "w90_dos")
    again = FolderMemory(tmp_path / "folders.json", root=project.parent)
    assert again.figure_choice(folder) == "w90_dos" and again.figure_choice(project) is None
    again.set_figure_choice(folder, None)
    assert again.figure_choice(folder) is None


def test_only_a_source_left_empty_disables_a_figure(project, tmp_path):
    (project / "7_w90" / "fingerprint.md").unlink()
    memory = FolderMemory(tmp_path / "folders.json", root=project.parent)
    sniff = SniffCache().sniff
    (result,) = [r for r in detect_folder(project / "7_w90", sniff) if r.kind == "wannier90"]
    assert all(not reason for __, reason in figure_rows(result, memory))  # still to be asked
    memory.set_sources(project / "7_w90", {}, {"thermo_pw", "bulk_scf"})
    rows = dict(figure_rows(result, memory))
    assert rows["w90_kappa_l"] and rows["w90_zt"] and not rows["w90_bands"]
