"""The transport figures along a chosen direction n (spec 124 R2, R3), and the titles of R1. No Qt.

The tree is the user's illite slab (``wannier_helpers``): ``boltz_2d_dir = z``, the plane block ``xy``,
the BoltzWann grid at T = 50, 100, 200, …, 900 K.
"""

from __future__ import annotations

import warnings

import numpy as np
import pytest

from qe_studio.core.analysis.transport_direction import along
from qe_studio.core.calculations.wannier90.direction import (
    chosen_direction,
    direction_fields,
    start_direction,
)
from qe_studio.core.calculations.wannier90.params import WannierParams
from qe_studio.core.config import AppConfig
from qe_studio.core.plotting.export import render_figure
from qe_studio.core.plotting.plot_file import apply_stored, stored_params
from qe_studio.core.plotting.style import figure_style
from test_wannier_figures import draw, labels, load

from wannier_helpers import SLAB_FACTOR, wannier_project, write_fingerprint

TRANSPORT = (
    "w90_seebeck",
    "w90_sigma",
    "w90_sigma_s",
    "w90_k",
    "w90_kappa_e",
    "w90_pf",
    "w90_zte",
    "w90_zt",
)


@pytest.fixture
def project(tmp_path):
    proj = wannier_project(tmp_path / "raiz")
    write_fingerprint(proj / "7_w90")
    return proj


def along_n(params: WannierParams, n_x: float, n_y: float) -> None:
    params.direction, params.n_x, params.n_y = True, n_x, n_y


# -- R2: the fields -------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", TRANSPORT)
def test_a_new_figure_opens_on_the_diagonals_with_the_slab_plane_fields(project, kind):
    module, dataset, params = load(project, kind)
    assert params.direction is False and (params.n_x, params.n_y, params.n_z) == (1.0, 0.0, 0.0)
    schema = {field.name: field for field in module.param_schema(dataset)}
    assert schema["direction"].label == "Outra direção" and schema["direction"].kind == "bool"
    assert "n_x" in schema and "n_y" in schema and "n_z" not in schema
    assert schema["n_x"].requires == schema["n_y"].requires == "direction"
    names = list(schema)
    assert names.index("direction") == names.index("temperatures") + 1
    assert schema["hidden_series"].disabled_by == "direction"
    if "panels" in schema:
        assert schema["panels"].disabled_by == "direction"


def reopen(module, dataset, stored: dict) -> WannierParams:
    """What the session does with a ``.plot``: the defaults, then the stored values over them."""
    params = module.default_params(AppConfig(), dataset)
    assert apply_stored(params, stored, module.param_schema(dataset), module.view_fields) == []
    return params


def test_a_plot_file_of_before_opens_on_the_diagonals(project):
    module, dataset, params = load(project, "w90_pf")
    params.temperatures = "500"
    old = stored_params(params)
    for name in ("direction", "n_x", "n_y", "n_z"):
        del old[name]
    reopened = reopen(module, dataset, old)
    assert reopened.direction is False and reopened.temperatures == "500"
    figure, __ = draw(module, dataset, reopened)
    assert [labels(ax) for ax in figure.axes] == [["$PF_{xx}$", "$PF_{yy}$"]]


def test_the_plot_file_keeps_the_figures_direction(project):
    module, dataset, params = load(project, "w90_pf")
    along_n(params, -1.0, 2.5)
    reopened = reopen(module, dataset, stored_params(params))
    assert (reopened.direction, reopened.n_x, reopened.n_y) == (True, -1.0, 2.5)
    __, __, defaults = load(project, "w90_sigma")  # each figure has its own .plot
    assert defaults.direction is False


def test_a_slab_with_the_normal_x_starts_on_y():
    params = WannierParams()
    start_direction(params, "yz")
    assert (params.n_x, params.n_y, params.n_z) == (0.0, 1.0, 0.0)
    assert [field.name for field in direction_fields("yz")] == ["direction", "n_y", "n_z"]
    params.direction, params.n_x, params.n_z = True, 7.0, 0.5
    direction, notes = chosen_direction(params, "yz")
    assert direction is not None and notes == []
    assert direction.text == "(0, 1, 0.5)" and direction.csv == "n(0 1 0.5)"
    assert direction.block == (1.0, 0.5)


# -- R3: the figure along n -----------------------------------------------------------------------
def test_along_n_one_panel_a_curve_per_temperature(project):
    module, dataset, params = load(project, "w90_pf")
    along_n(params, 1.0, 1.0)
    params.temperatures = "100, 300"
    figure, info = draw(module, dataset, params)
    (ax,) = figure.axes
    assert labels(ax) == ["100 K", "300 K"]
    assert ax.get_ylabel() == "$PF_{n}$ (W/(m·K²))"
    title = r"Fator de potência $PF = S^{T}\sigma S$ — τ = 1 fs, n = (1, 1, 0)"
    assert figure.get_suptitle() == title
    assert not any("Várias temperaturas" in note for note in info.notes)
    colors = [line.get_color() for line in ax.get_lines()[:2]]
    assert colors[0] != colors[1]  # the ramp of several temperatures
    # The curve is n̂ᵀ(Sᵀσ S)n̂ with the surface correction the slab opens with.
    assert params.surface_correction and dataset.surface.factor == pytest.approx(SLAB_FACTOR, 1e-4)
    j = dataset.transport.nearest_temperature(300.0)
    expected = along(dataset.transport.scaled(dataset.surface.factor), (1.0, 1.0)).pf[:, j]
    np.testing.assert_allclose(ax.get_lines()[1].get_ydata(), expected, rtol=1e-12)


@pytest.mark.parametrize(
    "kind, ylabel",
    [
        ("w90_seebeck", "$S_{n}$ (μV/K)"),
        ("w90_sigma", r"$\sigma_{n}$ (S/m)"),
        ("w90_kappa_e", r"$\kappa_{e,n}$ (W/(m·K))"),
        ("w90_zte", "$ZT_{e,n}$"),
        ("w90_zt", "$ZT_{n}$"),
    ],
)
def test_each_figure_along_n_has_the_subscript_n(project, kind, ylabel):
    module, dataset, params = load(project, kind)
    along_n(params, 1.0, 1.0)
    figure, __ = draw(module, dataset, params)
    (ax,) = figure.axes
    assert ax.get_ylabel() == ylabel and labels(ax) == ["300 K"]
    assert figure.get_suptitle().endswith("n = (1, 1, 0)")


def test_n_along_x_is_the_xx_curve(project):
    module, dataset, params = load(project, "w90_seebeck")
    along_n(params, 2.0, 0.0)
    figure, __ = draw(module, dataset, params)
    j = dataset.transport.nearest_temperature(300.0)
    xx = dataset.transport.seebeck[:, j, 0, 0] * 1e6
    np.testing.assert_array_equal(figure.axes[0].get_lines()[0].get_ydata(), xx)


def test_the_csv_names_the_direction(project):
    module, dataset, params = load(project, "w90_pf")
    along_n(params, 1.0, 0.5)
    params.temperatures = "100 300"
    names = [column.name for column in module.table(dataset, params).columns]
    assert names == [
        "μ − E_F (eV)",
        "PF_n(1 0.5 0) 100 K (W/(m·K²))",
        "PF_n(1 0.5 0) 300 K (W/(m·K²))",
    ]
    # T·PF_n + κ_e,n = K_n on the columns of the three figures.
    kappa, __, __ = load(project, "w90_kappa_e")
    k, __, __ = load(project, "w90_k")
    t = np.array([100.0, 300.0])
    pf = np.array([c.values for c in module.table(dataset, params).columns[1:]])
    ke = np.array([c.values for c in kappa.table(dataset, params).columns[1:]])
    kk = np.array([c.values for c in k.table(dataset, params).columns[1:]])
    valid = np.isfinite(ke)
    assert float(np.max(np.abs(t[:, None] * pf + ke - kk)[valid] / np.abs(kk[valid]))) < 1e-12


def test_a_zero_vector_draws_the_diagonals_with_a_note(project):
    module, dataset, params = load(project, "w90_sigma")
    along_n(params, 0.0, 0.0)
    figure, info = draw(module, dataset, params)
    assert len(figure.axes) == 2  # the diagonal and the off-diagonal panels
    assert "Direção n = (0, 0, 0): usadas as diagonais" in info.notes
    assert "n =" not in figure.get_suptitle()
    assert module.automatic_title(dataset, params).endswith("τ = 1 fs")


# -- R1: the titles -------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "kind, title",
    [
        ("w90_pf", r"Fator de potência $PF = S^{T}\sigma S$"),
        ("w90_zte", r"$ZT_e = T\,S^{T}\sigma S/\kappa_e$ (sem κ_L)"),
        ("w90_zt", r"$ZT = T\,S^{T}\sigma S/(\kappa_e + \kappa_L)$"),
    ],
)
def test_the_titles_say_st_sigma_s(project, kind, title):
    """In mathtext: the figure's font has no "ᵀ" (the descriptions, in the window, keep it)."""
    module, dataset, params = load(project, kind)
    assert module.automatic_title(dataset, params).startswith(title + " — T = 300 K")
    assert "Sᵀσ S" in module.description
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # a missing glyph would warn
        render_figure(module, dataset, params, figure_style(params.background), 50)
