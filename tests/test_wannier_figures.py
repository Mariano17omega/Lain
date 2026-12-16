"""The figures of a Wannier90 run (spec 114 R1, R2): what each draws with its defaults, the
temperatures, the CSV, the surface correction and which figures can open. No Qt.

The tree is the user's illite slab with MeHg and its bands, PDOS and thermo_pw runs
(``wannier_helpers``), with the ``fingerprint.md`` "Criar cálculo" writes; its BoltzWann grid has
T = 50, 100, 200, …, 900 K and the plane block ``xy``.
"""

from __future__ import annotations

import csv
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from matplotlib.figure import Figure

from qe_studio.core.calculations import module_for
from qe_studio.core.calculations.params import ordered_sections
from qe_studio.core.calculations.wannier90.figure_sources import (
    available_figures,
    skipped_message,
)
from qe_studio.core.config import AppConfig
from qe_studio.core.detection import FigureTarget
from qe_studio.core.plotting.export import export_files
from qe_studio.core.plotting.session import load_plot
from qe_studio.core.plotting.style import figure_style
from qe_studio.core.qe.wannier90.sources import Sources
from qe_studio.core.sniff import SniffCache

from wannier_helpers import SLAB_FACTOR, wannier_project, write_fingerprint

FIGURES = module_for("wannier90").figures


@pytest.fixture
def project(tmp_path):
    proj = wannier_project(tmp_path / "raiz")
    write_fingerprint(proj / "7_w90")
    return proj


def load(project: Path, kind: str, sources: Sources | None = None):
    sniff = SniffCache().sniff
    result, dataset = load_plot(FigureTarget(project / "7_w90", kind, sources, sniff), sniff)
    module = result.module
    return module, dataset, module.default_params(AppConfig(), dataset)


def draw(module, dataset, params):
    figure = Figure()
    info = module.render(figure, dataset, params, figure_style(params.background))
    return figure, info


def labels(ax) -> list[str]:
    """The curves of a panel, without the shading (the DFT gaps, the windows with their values)."""
    shades = ("gap DFT", "janela congelada", "janela externa")
    return [label for label in ax.get_legend_handles_labels()[1] if not label.startswith(shades)]


# -- what each figure draws ---------------------------------------------------------------------
@pytest.mark.parametrize(
    "kind, panels",
    [
        ("w90_seebeck", [["$S_{xx}$", "$S_{yy}$"], ["$S_{xy}$", "$S_{yx}$"]]),
        ("w90_sigma", [[r"$\sigma_{xx}$", r"$\sigma_{yy}$"], [r"$\sigma_{xy}$"]]),
        ("w90_sigma_s", [[r"$(\sigma S)_{xx}$", r"$(\sigma S)_{yy}$"], [r"$(\sigma S)_{xy}$"]]),
        ("w90_k", [["$K_{xx}$", "$K_{yy}$"], ["$K_{xy}$"]]),
        ("w90_kappa_e", [[r"$\kappa_{e,xx}$", r"$\kappa_{e,yy}$"], [r"$\kappa_{e,xy}$"]]),
        ("w90_pf", [["$PF_{xx}$", "$PF_{yy}$"]]),
        ("w90_zte", [["$ZT_{e,xx}$", "$ZT_{e,yy}$"]]),
        ("w90_zt", [["$ZT_{xx}$", "$ZT_{yy}$"]]),
    ],
)
def test_each_transport_figure_draws_its_panels_at_300_k(project, kind, panels):
    module, dataset, params = load(project, kind)
    figure, info = draw(module, dataset, params)
    assert [labels(ax) for ax in figure.axes] == panels
    for ax in figure.axes:
        assert ax.get_xlabel() == r"$\mu - E_F$ (eV)"
        assert ax.get_xlim() == pytest.approx((dataset.transport.mu[0] + 0.533, 2.5), abs=1e-3)
    assert "T = 300 K" in figure.get_suptitle() and "T = 300 K" in info.summary
    assert ("τ = 1 fs" in figure.get_suptitle()) is module.quantity.tau


def test_the_log_scales_follow_the_script(project):
    sigma, dataset, params = load(project, "w90_sigma")
    figure, __ = draw(sigma, dataset, params)
    assert [ax.get_yscale() for ax in figure.axes] == ["log", "linear"]  # σ diagonal only
    zte, dataset, params = load(project, "w90_zte")
    figure, __ = draw(zte, dataset, params)
    assert figure.axes[0].get_yscale() == "log" and figure.axes[0].get_ylim()[0] == 1e-4


def _with_a_gap(dataset, rows: slice):
    """The dataset with BoltzWann's values in ``rows`` of μ zeroed, as in a gap at low T."""
    t = dataset.transport
    zeroed = {}
    for name in ("seebeck", "sigma", "sigma_s", "k", "kappa_e", "power", "zte"):
        values = np.array(getattr(t, name))
        values[rows] = 0.0
        zeroed[name] = values
    return replace(dataset, transport=replace(t, **zeroed))


@pytest.mark.parametrize("kind", ["w90_seebeck", "w90_sigma", "w90_kappa_e", "w90_zte"])
def test_the_curves_cross_a_gap_at_zero_without_a_break(project, kind):
    """A NaN breaks a matplotlib line: the gap's zeros are drawn, on a log axis at its lower edge."""
    module, dataset, params = load(project, kind)
    gapped = _with_a_gap(dataset, slice(10, 20))
    figure, __ = draw(module, gapped, params)
    checked = 0
    for ax in figure.axes:
        for line in ax.get_lines():
            y = np.asarray(line.get_ydata(), dtype=float)
            if y.size != dataset.transport.mu.size:
                continue  # a guide (the zero line, E_F)
            assert np.isfinite(y[10:20]).all(), line.get_label()
            if ax.get_yscale() == "log":
                assert (y[10:20] == ax.get_ylim()[0]).all()
            else:
                assert (y[10:20] == 0).all()
            checked += 1
    assert checked >= 2


def test_the_bands_figure_compares_wannier90_with_dft(project):
    module, dataset, params = load(project, "w90_bands")
    figure, info = draw(module, dataset, params)
    (ax,) = figure.axes
    assert labels(ax)[:2] == ["Wannier90", "DFT (bands.x)"]
    assert any("sem par DFT" in label for label in labels(ax))  # the MeHg states fill the gap
    assert [t.get_text() for t in ax.get_xticklabels()][0] == r"$\Gamma$"
    assert (params.emin, params.emax) == pytest.approx(
        (dataset.window("dis_win_min"), dataset.window("dis_win_max")), abs=1e-3
    )
    assert ax.get_ylim() == pytest.approx((params.emin, params.emax))
    assert "E_F = -0.5330 eV" in info.summary


def test_the_dos_figure_broadens_boltzwann_to_projwfc(project):
    module, dataset, params = load(project, "w90_dos")
    figure, __ = draw(module, dataset, params)
    curves = labels(figure.axes[0])
    assert curves[0] == "BoltzWann (gauss 0.03 eV)"
    assert curves[1] == "projwfc (DOS total)" and curves[2].startswith("BoltzWann alargada (σ = ")
    params.show_projwfc = False
    figure, __ = draw(module, dataset, params)
    assert labels(figure.axes[0]) == ["BoltzWann (gauss 0.03 eV)"]


def test_the_kappa_l_figure_is_slack_from_the_lowest_temperature_or_50_k(project):
    module, dataset, params = load(project, "w90_kappa_l")
    figure, __ = draw(module, dataset, params)
    (ax,) = figure.axes
    line = ax.get_lines()[0]  # then the line at θ_a (spec 122)
    temperatures, values = line.get_data()
    assert (temperatures[0], temperatures[-1], len(temperatures)) == (50.0, 900.0, 200)
    # The directional average of thermo_pw, the default since spec 122 (Hill gave 3.723).
    assert np.interp(300.0, temperatures, values) == pytest.approx(2.643, abs=0.01)
    assert ax.get_xlabel() == "T (K)" and "n = 19" in figure.get_suptitle()


def test_a_typed_title_replaces_the_automatic_one(project):
    module, dataset, params = load(project, "w90_seebeck")
    params.title = "Ilita (001) pura"
    figure, __ = draw(module, dataset, params)
    assert figure.get_suptitle() == "Ilita (001) pura"


# -- temperatures ----------------------------------------------------------------------------------
def test_two_temperatures_give_a_curve_each_in_a_panel_per_diagonal(project):
    module, dataset, params = load(project, "w90_seebeck")
    params.temperatures = "100, 300"
    figure, info = draw(module, dataset, params)
    assert [labels(ax) for ax in figure.axes] == [["100 K", "300 K"], ["100 K", "300 K"]]
    assert [ax.get_title() for ax in figure.axes] == ["$S_{xx}$", "$S_{yy}$"]
    assert "Várias temperaturas: só as componentes diagonais" in info.notes
    colors = [line.get_color() for line in figure.axes[0].get_lines()[:2]]
    assert colors[0] != colors[1]  # the script's sequential ramp


def test_a_temperature_off_the_grid_uses_the_nearest_with_a_note(project):
    module, dataset, params = load(project, "w90_pf")
    params.temperatures = "310; abc"
    figure, info = draw(module, dataset, params)
    assert "T = 310 K não está na grade do BoltzWann: usada 300 K" in info.notes
    assert "Temperaturas ignoradas: abc" in info.notes
    assert "T = 300 K" in figure.get_suptitle()


# -- the CSV ------------------------------------------------------------------------------------------
def test_the_table_has_the_drawn_columns(project):
    module, dataset, params = load(project, "w90_seebeck")
    names = [column.name for column in module.table(dataset, params).columns]
    assert names == [
        "μ − E_F (eV)",
        "S_xx 300 K (μV/K)",
        "S_yy 300 K (μV/K)",
        "S_xy 300 K (μV/K)",
        "S_yx 300 K (μV/K)",
    ]
    column = module.table(dataset, params).columns[1].values
    j = int(np.argmin(np.abs(dataset.transport.temperature - 300)))
    np.testing.assert_allclose(column, dataset.transport.seebeck[:, j, 0, 0] * 1e6)
    params.temperatures, params.panels = "100 500", "diagonal"
    names = [column.name for column in module.table(dataset, params).columns]
    assert names[1:] == [
        "S_xx 100 K (μV/K)",
        "S_xx 500 K (μV/K)",
        "S_yy 100 K (μV/K)",
        "S_yy 500 K (μV/K)",
    ]


@pytest.mark.parametrize("kind", FIGURES)
def test_every_figure_exports_with_a_csv(project, kind, tmp_path):
    module, dataset, params = load(project, kind)
    style = figure_style(params.background)
    written = export_files(module, dataset, params, style, tmp_path, kind, ["png"])
    assert [path.suffix for path in written] == [".png", ".csv"]
    with open(written[-1], encoding="utf-8-sig", newline="") as handle:
        header = next(csv.reader(handle, delimiter=";"))
    assert len(header) >= 2 and all(header)


# -- the surface correction ------------------------------------------------------------------------
def test_the_slab_opens_with_the_correction_on(project):
    module, dataset, params = load(project, "w90_sigma")
    assert dataset.is_surface and params.surface_correction
    corrected = module.values(dataset, params)
    np.testing.assert_allclose(corrected, dataset.transport.sigma * SLAB_FACTOR, rtol=1e-4)
    __, info = draw(module, dataset, params)
    assert "Correção de superfície: ×3.018 (76 átomos do bulk)" in info.notes
    params.surface_correction = False
    np.testing.assert_array_equal(module.values(dataset, params), dataset.transport.sigma)
    __, info = draw(module, dataset, params)
    assert not any(note.startswith("Correção de superfície: ×") for note in info.notes)


def test_a_bulk_opens_with_the_correction_off(project):
    module, dataset, __ = load(project, "w90_sigma")
    bulk = replace(dataset, is_surface=False)
    assert not module.default_params(AppConfig(), bulk).surface_correction


def test_the_correction_without_a_bulk_says_so(project):
    module, dataset, params = load(project, "w90_k", Sources())
    assert dataset.surface is None and not params.surface_correction
    params.surface_correction = True
    __, info = draw(module, dataset, params)
    assert (
        "Sem a estrutura do bulk: sem correção de superfície (Pastas do Wannier90…)" in info.notes
    )
    np.testing.assert_array_equal(module.values(dataset, params), dataset.transport.k)


def test_zt_without_the_correction_on_a_surface_warns(project):
    module, dataset, params = load(project, "w90_zt")
    params.surface_correction = False
    __, info = draw(module, dataset, params)
    assert any(note.startswith("Sem a correção, κ_e e σ estão diluídos") for note in info.notes)


@pytest.mark.parametrize("kind", FIGURES)
def test_only_the_quantities_per_volume_have_the_surface_section(project, kind):
    module, dataset, __ = load(project, kind)
    fields = [f.name for f in module.param_schema(dataset) if f.section == "surface"]
    per_volume = kind.removesuffix("_t") in (
        "w90_sigma",
        "w90_sigma_s",
        "w90_k",
        "w90_kappa_e",
        "w90_pf",
        "w90_zt",
    )
    assert fields == (["surface_correction"] if per_volume else [])
    sections = {s.id for s in ordered_sections(module)}
    assert {f.section for f in module.param_schema(dataset)} <= sections


# -- the dataset, the sources ----------------------------------------------------------------------
def test_every_figure_shares_one_dataset(project):
    datasets = {id(load(project, kind)[1]) for kind in FIGURES}
    assert len(datasets) == 1


def test_without_the_other_folders_every_figure_says_what_is_missing(project):
    module, dataset, params = load(project, "w90_seebeck", Sources())
    __, info = draw(module, dataset, params)
    assert "Sem a pasta de bandas: sem a comparação DFT × Wannier90" in info.notes
    bands, dataset, params = load(project, "w90_bands", Sources())
    figure, __ = draw(bands, dataset, params)
    assert "DFT (bands.x)" not in labels(figure.axes[0])


def test_without_thermo_pw_kappa_l_and_zt_do_not_open(project):
    parent = module_for("wannier90")
    full = available_figures(parent, Sources(bands=project / "5_bands", thermo_pw=project))
    assert all(not reason for __, reason in full)
    found = available_figures(parent, Sources(bands=project / "5_bands"))
    skipped = [(kind, reason) for kind, reason in found if reason]
    assert [kind for kind, __ in skipped] == ["w90_kappa_l", "w90_zt", "w90_zt_t"]
    assert skipped_message(skipped) == (
        "Sem a pasta do thermo_pw: κ_L (Slack), ZT total e ZT total × T não foram gerados"
    )
