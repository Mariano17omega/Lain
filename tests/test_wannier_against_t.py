"""The Wannier90 figures against T at a fixed energy (spec 127): the eight sisters of the transport
figures, their energies, the T window, the gaps, ZT total × T with κ_L(T) and T < θ_a, and the CSV.
No Qt.

The tree is ``wannier_helpers``' illite slab with MeHg: μ − E_F from −1.5 to +2.5 eV every 0.1 eV
(the fixture's subgrid of the run's 0.01 eV), T = 50, 100, 200, …, 900 K and the plane block ``xy``.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from matplotlib.figure import Figure

from qe_studio.core.calculations import module_for
from qe_studio.core.calculations.wannier90.kappa_slack import figure_kappa_on_grid
from qe_studio.core.config import AppConfig
from qe_studio.core.detection import FigureTarget
from qe_studio.core.plotting.session import load_plot
from qe_studio.core.plotting.style import figure_style
from qe_studio.core.qe.wannier90.sources import Sources
from qe_studio.core.sniff import SniffCache

from wannier_helpers import SLAB_FACTOR, wannier_project, write_fingerprint

FIGURES = module_for("wannier90").figures
T_KINDS = [
    "w90_seebeck_t",
    "w90_sigma_t",
    "w90_sigma_s_t",
    "w90_k_t",
    "w90_kappa_e_t",
    "w90_pf_t",
    "w90_zte_t",
    "w90_zt_t",
]
GRID_T = [50.0, 100.0, *range(200, 1000, 100)]
THETA_LABEL = "T < θ_a: extrapolação"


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


def curves(ax) -> list[str]:
    return [line.get_label() for line in ax.get_lines() if not line.get_label().startswith("_")]


def at_fermi(dataset) -> int:
    return int(np.argmin(np.abs(dataset.transport.mu - dataset.fermi)))


# -- R1: the eight figures ---------------------------------------------------------------------
def test_the_eight_sisters_come_after_the_eleven_figures():
    assert len(FIGURES) == 19 and list(FIGURES[11:]) == T_KINDS
    names = {kind: module_for(kind).display_name for kind in T_KINDS}
    assert names["w90_seebeck_t"] == "Seebeck (S) × T"
    assert names["w90_sigma_s_t"] == "σS × T"
    assert names["w90_zt_t"] == "ZT total × T"
    assert module_for("w90_zt_t").needs == ("thermo_pw",)


@pytest.mark.parametrize("kind", T_KINDS)
def test_each_sister_has_the_quantity_and_sections_of_its_figure(project, kind):
    module, dataset, params = load(project, kind)
    sister = module_for(kind.removesuffix("_t"))
    assert module.quantity == sister.quantity and module.per_volume == sister.per_volume
    names = [f.name for f in module.param_schema(dataset)]
    assert "energies" in names and "t_min" in names and "t_max" in names
    assert not {"temperatures", "mu_min", "mu_max", "shade_gaps", "gap_color"} & set(names)
    figure, __ = draw(module, dataset, params)
    for ax in figure.axes:
        assert ax.get_xlabel() == "T (K)"
        assert ax.get_xlim() == pytest.approx((50.0, 900.0))
    assert "μ − E_F = 0 eV" in figure.get_suptitle()
    assert ("τ = 1 fs" in figure.get_suptitle()) is module.quantity.tau


# -- R2: the fixed energy -----------------------------------------------------------------------
def test_sigma_against_t_at_the_fermi_level(project):
    module, dataset, params = load(project, "w90_sigma_t")
    assert params.surface_correction  # the slab opens with the correction on
    figure, info = draw(module, dataset, params)
    assert [curves(ax) for ax in figure.axes] == [
        [r"$\sigma_{xx}$", r"$\sigma_{yy}$"],
        [r"$\sigma_{xy}$"],
    ]
    xx = figure.axes[0].get_lines()[0]
    assert list(xx.get_xdata()) == GRID_T
    corrected = float(xx.get_ydata()[0])
    params.surface_correction = False
    figure, __ = draw(module, dataset, params)
    plain = float(figure.axes[0].get_lines()[0].get_ydata()[0])
    assert plain == pytest.approx(1.28e3, rel=0.01)
    assert corrected == pytest.approx(plain * SLAB_FACTOR, rel=1e-3)
    assert "μ − E_F = 0 eV" in info.summary and "T = " not in info.summary


def test_two_energies_give_a_curve_each_in_a_panel_per_diagonal(project):
    module, dataset, params = load(project, "w90_sigma_t")
    params.energies = "0, 0.5"
    figure, info = draw(module, dataset, params)
    assert [curves(ax) for ax in figure.axes] == [["0 eV", "0.5 eV"], ["0 eV", "0.5 eV"]]
    assert "Várias energias: só as componentes diagonais" in info.notes
    assert "μ − E_F" not in figure.get_suptitle()


def test_an_energy_off_the_grid_uses_the_nearest_with_a_note(project):
    module, dataset, params = load(project, "w90_seebeck_t")
    params.energies = "0.123"
    __, info = draw(module, dataset, params)
    assert "μ − E_F = 0.123 eV não está na grade do BoltzWann: usado 0.1 eV" in info.notes
    params.energies = "abc, 0"
    __, info = draw(module, dataset, params)
    assert "Energias ignoradas: abc" in info.notes


def test_nothing_valid_is_the_fermi_level(project):
    module, dataset, params = load(project, "w90_seebeck_t")
    params.energies = "x"
    figure, __ = draw(module, dataset, params)
    e = at_fermi(dataset)
    seebeck = figure.axes[0].get_lines()[0].get_ydata()
    assert np.allclose(seebeck, dataset.transport.seebeck[e, :, 0, 0] * 1e6)


def test_along_a_direction_one_panel_a_curve_per_energy(project):
    module, dataset, params = load(project, "w90_pf_t")
    params.direction, params.n_x, params.n_y = True, 1.0, 1.0
    params.energies = "0 0.5"
    figure, __ = draw(module, dataset, params)
    assert len(figure.axes) == 1 and curves(figure.axes[0]) == ["0 eV", "0.5 eV"]
    assert figure.axes[0].get_ylabel() == "$PF_{n}$ (W/(m·K²))"
    table = module.table(dataset, params)
    assert [c.name for c in table.columns] == [
        "T (K)",
        "PF_n(1 1 0) μ−E_F=0 eV (W/(m·K²))",
        "PF_n(1 1 0) μ−E_F=0.5 eV (W/(m·K²))",
    ]


def test_the_t_window_and_the_zoom(project):
    module, dataset, params = load(project, "w90_kappa_e_t")
    style = figure_style(params.background)
    found = module.automatic_values(dataset, params, style)
    assert (found["t_min"], found["t_max"]) == (50.0, 900.0)
    module.apply_limits(dataset, params, [((100.0, 500.0), (0.0, 1.0))])
    assert (params.t_min, params.t_max) == (100.0, 500.0)
    figure, __ = draw(module, dataset, params)
    assert figure.axes[0].get_xlim() == pytest.approx((100.0, 500.0))
    assert "t_min" not in module.automatic_values(dataset, params, style)


# -- R3: the gap and ZT total × T ---------------------------------------------------------------
def _zeroed_at_low_t(dataset, e: int, temperatures: slice):
    """The dataset with BoltzWann's values at the ``e``-th μ and ``temperatures`` zeroed, as in a
    gap at low T (no point of the example is masked: its MeHg states fill the gap)."""
    t = dataset.transport
    zeroed = {}
    for name in ("seebeck", "sigma", "sigma_s", "k", "kappa_e", "power", "zte"):
        values = np.array(getattr(t, name))
        values[e, temperatures] = 0.0
        zeroed[name] = values
    return replace(dataset, transport=replace(t, **zeroed))


@pytest.mark.parametrize("kind", ["w90_seebeck_t", "w90_sigma_t"])
def test_an_energy_inside_a_dft_gap_is_zero_where_boltzwann_is(project, kind):
    module, dataset, params = load(project, kind)
    a, b = dataset.gaps[0]
    grid = dataset.transport.mu - dataset.fermi
    e = int(np.argmin(np.abs(grid - (a + b) / 2)))
    assert a < grid[e] < b
    params.energies = f"{grid[e]:.3f}"
    gapped = _zeroed_at_low_t(dataset, e, slice(0, 3))  # 50, 100 and 200 K
    figure, info = draw(module, gapped, params)
    gap = [n for n in info.notes if "está dentro de um gap DFT" in n]
    assert gap == [
        f"μ − E_F = {round(grid[e], 3) + 0.0:g} eV está dentro de um gap DFT: a curva é zero onde "
        "o BoltzWann não tem estados"
    ]
    ax = figure.axes[0]
    drawn = np.asarray(ax.get_lines()[0].get_ydata(), dtype=float)
    assert np.isfinite(drawn).all()  # a NaN would break the line
    floor = ax.get_ylim()[0] if ax.get_yscale() == "log" else 0.0
    assert (drawn[:3] == floor).all()
    assert (drawn[3:] != floor).any()


def test_zt_against_t_uses_kappa_l_of_each_t_and_shades_below_theta_a(project):
    module, dataset, params = load(project, "w90_zt_t")
    names = [f.name for f in module.param_schema(dataset)]
    assert {"slack_average", "mark_theta_a", "theta_a_color", "save_quantities"} <= set(names)
    assert params.mark_theta_a
    figure, info = draw(module, dataset, params)
    kappa = figure_kappa_on_grid(dataset, params)
    assert kappa is not None
    e = at_fermi(dataset)
    expected = module.values(dataset, params)[e, :, 0]
    assert np.allclose(figure.axes[0].get_lines()[0].get_ydata(), expected)
    transport = dataset.transport.scaled(dataset.surface.factor)
    assert np.allclose(expected, transport.zt(kappa)[e, :, 0])
    assert all(THETA_LABEL in ax.get_legend_handles_labels()[1] for ax in figure.axes)
    assert not [n for n in info.notes if "abaixo de θ_a" in n]  # shaded, not a note per T
    params.mark_theta_a = False
    figure, __ = draw(module, dataset, params)
    assert all(THETA_LABEL not in ax.get_legend_handles_labels()[1] for ax in figure.axes)


# -- R4: the CSV --------------------------------------------------------------------------------
def test_the_table_has_t_and_the_drawn_columns(project):
    module, dataset, params = load(project, "w90_seebeck_t")
    table = module.table(dataset, params)
    assert [c.name for c in table.columns] == [
        "T (K)",
        "S_xx μ−E_F=0 eV (μV/K)",
        "S_yy μ−E_F=0 eV (μV/K)",
        "S_xy μ−E_F=0 eV (μV/K)",
        "S_yx μ−E_F=0 eV (μV/K)",
    ]
    assert list(table.columns[0].values) == GRID_T
    params.energies = "0, 0.5"
    params.hidden_series = ["yy"]
    table = module.table(dataset, params)
    assert [c.name for c in table.columns] == [
        "T (K)",
        "S_xx μ−E_F=0 eV (μV/K)",
        "S_xx μ−E_F=0.5 eV (μV/K)",
    ]


def test_the_table_has_the_surface_correction(project):
    module, dataset, params = load(project, "w90_sigma_t")
    corrected = module.table(dataset, params).columns[1].values
    params.surface_correction = False
    plain = module.table(dataset, params).columns[1].values
    assert np.allclose(np.asarray(corrected), np.asarray(plain) * SLAB_FACTOR, rtol=1e-3)
