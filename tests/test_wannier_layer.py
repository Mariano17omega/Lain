"""κ_L of the 2D layer in the Wannier90 figures (spec 123): the layer's thermo_pw folder, the box
"Correção 2D (camada)" and its fallback to the bulk, the layer's κ_L in the κ_L and ZT total figures,
the diagnostics and "Salvar grandezas". No Qt.

The tree is the user's illite slab (``wannier_helpers``), whose ``.win`` has ``boltz_2d_dir = z``.
There is no real thermo_pw run of a layer: the figures get one built from the spec's C_ij (C11 = C22 =
2000, C12 = 600, C66 = 700 kbar, h = 30 Å) on the slab's own cell, and the reading is checked with a
copy of the bulk's thermo_pw folder whose pw.x input is the slab's (the bulk's C_ij: no physics).
"""

from __future__ import annotations

import shutil
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
from matplotlib.figure import Figure

from qe_studio.core.analysis.layer2d import LayerFacts, LayerModuli, no_vacuum
from qe_studio.core.calculations import module_for
from qe_studio.core.calculations.wannier90.data import load_wannier
from qe_studio.core.calculations.wannier90.diagnostics import diagnostic_groups
from qe_studio.core.calculations.wannier90.figure_sources import (
    Resolved,
    SourcePlan,
    check_source,
    plan_sources,
)
from qe_studio.core.calculations.wannier90.kappa_layer import (
    layer_model,
    no_bulk_thickness,
    unavailable_note,
)
from qe_studio.core.calculations.wannier90.kappa_slack import figure_kappa, slack_notes
from qe_studio.core.calculations.wannier90.other_folders import no_layer_folder
from qe_studio.core.calculations.wannier90.quantities import quantities_markdown
from qe_studio.core.calculations.wannier90.render_kappa import kappa_l_title, slack_curve
from qe_studio.core.config import AppConfig
from qe_studio.core.detection import detect_folder
from qe_studio.core.plotting.style import figure_style
from qe_studio.core.plotting.table import to_csv
from qe_studio.core.qe.wannier90.sources import Sources
from qe_studio.core.sniff import SniffCache

from conftest import copy_fixture
from wannier_helpers import wannier_project

SLAB_INPUT = "7_w90/scf.in"
C_PLANE = (2000.0, 2000.0, 600.0, 700.0)  # kbar
H = 30.0  # Å


@pytest.fixture
def project(tmp_path):
    return wannier_project(tmp_path / "raiz")


def layer_folder(project: Path) -> Path:
    """A thermo_pw folder whose pw.x input is the slab's: the bulk's output beside a layer's cell."""
    folder = copy_fixture("qe71_ilite_thermo", project.parent / "copies").rename(
        project / "thermo_layer"
    )
    (folder / "scf-base.in").unlink()
    shutil.copy(project / SLAB_INPUT, folder / "scf.in")
    return folder


def dataset(project: Path, layer: Path | None = None):
    sniff = SniffCache()
    folder = project / "7_w90"
    (result,) = [r for r in detect_folder(folder, sniff.sniff) if r.kind == "wannier90"]
    result.sources = {
        "bands": project / "5_bands",
        "pdos": project / "3_pdos",
        "thermo_pw": project / "thermo",
    }
    if layer is not None:
        result.sources["thermo_layer"] = layer
    return load_wannier(result, sniff.sniff)


def with_layer(ds):
    """The dataset with the spec's layer on the slab's cell (the R3 numbers)."""
    text = (ds.folder / "scf.in").read_text(encoding="utf-8")
    elastic = tuple(tuple(1.0 if i == j else 0.0 for j in range(6)) for i in range(6))
    read = LayerFacts.from_input(text, elastic)
    moduli = LayerModuli("xy", C_PLANE, H, read.moduli.area)
    return replace(ds, layer=LayerFacts(moduli, read.structure), layer_reason="")


def figure_of(kind: str, ds):
    module = module_for(kind)
    return module, module.default_params(AppConfig(), ds)


def draw(module, ds, params):
    figure = Figure()
    info = module.render(figure, ds, params, figure_style(params.background))
    return figure, info


# -- R2: the box ----------------------------------------------------------------------------------
def test_boltz_2d_dir_turns_the_box_on(project):
    __, params = figure_of("w90_kappa_l", dataset(project))
    assert params.layer_2d and params.layer_thickness is None


@pytest.mark.parametrize("line", ["boltz_2d_dir = no\n", ""])
def test_no_direction_leaves_the_box_off(project, line):
    win = project / "7_w90" / "ilite.win"
    lines = win.read_text(encoding="utf-8").splitlines(keepends=True)
    win.write_text("".join(line if "boltz_2d_dir" in t else t for t in lines), encoding="utf-8")
    ds = dataset(project)
    module, params = figure_of("w90_kappa_l", ds)
    assert ds.is_surface and not params.layer_2d  # a slab by its vacuum: the box is shown
    names = [f.name for f in module.param_schema(ds)]
    assert "layer_2d" in names and "layer_thickness" in names


def test_on_without_the_layer_folder_the_bulk_is_used_with_a_note(project):
    ds = dataset(project)
    assert ds.layer is None and ds.layer_reason == no_layer_folder()
    module, on = figure_of("w90_kappa_l", ds)
    off = replace(on, layer_2d=False)
    __, curve_on = slack_curve(ds, on) or (None, None)
    __, curve_off = slack_curve(ds, off) or (None, None)
    assert curve_on is not None and np.array_equal(curve_on, curve_off)
    note = "Correção 2D indisponível: sem a pasta do thermo_pw da camada. κ_L do bulk (3D)."
    assert unavailable_note(no_layer_folder()) == note
    __, info = draw(module, ds, on)
    assert note in info.notes
    __, info = draw(module, ds, off)
    assert note not in info.notes
    assert kappa_l_title(module.title_text, ds, on).startswith("κ_L de Slack do bulk, média")
    zt, zt_on = figure_of("w90_zt", ds)
    zt_off = replace(zt_on, layer_2d=False)
    assert np.array_equal(zt.values(ds, zt_on), zt.values(ds, zt_off), equal_nan=True)
    assert to_csv(zt.table(ds, zt_on)) == to_csv(zt.table(ds, zt_off))
    assert note in draw(zt, ds, zt_on)[1].notes


# -- R1: the layer's folder ------------------------------------------------------------------------
def test_the_layer_row_and_when_the_dialog_asks_for_it(project):
    folder = project / "7_w90"
    resolved = Resolved(Sources(thermo_pw=project / "thermo"))
    bulk = SourcePlan(folder, resolved, is_surface=False)
    assert "thermo_layer" not in [row.key for row in bulk.rows]
    surface = SourcePlan(folder, resolved, is_surface=True)
    assert "thermo_layer" in [row.key for row in surface.rows] and surface.asking == (
        "bands",
        "pdos",
    )
    with_dir = SourcePlan(folder, resolved, is_surface=True, layer_2d=True)
    assert with_dir.asking == ("bands", "pdos", "thermo_layer")
    declined = Resolved(resolved.sources, declined=frozenset({"thermo_layer"}))
    assert "thermo_layer" not in SourcePlan(folder, declined, True, True).asking
    (result,) = [r for r in detect_folder(folder, SniffCache().sniff) if r.kind == "wannier90"]
    assert plan_sources(result, None).layer_2d  # boltz_2d_dir = z


def test_a_thermo_pw_without_vacuum_is_not_a_layer(project):
    assert check_source("thermo_layer", project / "thermo") == no_vacuum()
    assert check_source("thermo_layer", project / "5_bands") == "5_bands não tem thermo_control"
    ds = dataset(project, layer=project / "thermo")
    assert ds.layer is None and ds.layer_reason == no_vacuum()
    module, params = figure_of("w90_kappa_l", ds)
    assert unavailable_note(no_vacuum()) in draw(module, ds, params)[1].notes


def test_the_layer_is_read_from_its_thermo_pw_folder(project):
    folder = layer_folder(project)
    assert check_source("thermo_layer", folder) == ""
    ds = dataset(project, layer=folder)
    assert ds.layer is not None and ds.layer_reason == ""
    assert ds.layer.moduli.plane == "xy" and ds.layer.structure.nat == 81
    assert ds.layer_file == folder / "scf-thermo.out" and ds.layer_input == folder / "scf.in"
    assert ds.thermo_file == project / "thermo" / "scf-thermo.out"  # the bulk's stays


# -- R3, R4: the figures with the layer ----------------------------------------------------------
def test_the_kappa_l_figure_uses_the_layer(project):
    ds = with_layer(dataset(project))
    module, params = figure_of("w90_kappa_l", ds)
    found = figure_kappa(ds, params)
    assert found is not None and found.source == "layer"
    assert found.n == ds.layer.structure.n_prim
    assert found.info.gamma == pytest.approx(1.5 * 1.3 / 1.1)
    assert ds.bulk is not None
    t = ds.layer.auto_thickness(ds.bulk)
    assert found.info.kt == pytest.approx(ds.layer.slack(t).kt)
    title = kappa_l_title(module.title_text, ds, params)
    assert title == (
        f"κ_L de Slack da camada 2D (n = {found.n}, θ_a = {found.info.theta_a:.0f} K, γ = 1.77)"
    )
    figure, info = draw(module, ds, params)
    assert figure.get_suptitle() == title
    assert not any("indisponível" in note for note in info.notes)
    assert module.automatic_values(ds, params, figure_style("#ffffff"))[
        "layer_thickness"
    ] == pytest.approx(round(t, 3))


def test_a_typed_thickness_wins_and_kappa_goes_as_t_to_minus_two_thirds(project):
    ds = with_layer(dataset(project))
    module, params = figure_of("w90_kappa_l", ds)
    params.layer_thickness = 5.0
    thin = figure_kappa(ds, params)
    params.layer_thickness = 10.0
    thick = figure_kappa(ds, params)
    assert thin is not None and thick is not None
    assert thin.info.kt / thick.info.kt == pytest.approx(2 ** (2 / 3))
    assert "layer_thickness" not in module.automatic_values(ds, params, figure_style("#ffffff"))


def test_without_the_bulk_t_must_be_typed(project):
    ds = replace(with_layer(dataset(project)), bulk=None)
    module, params = figure_of("w90_kappa_l", ds)
    params.layer_2d = True
    assert layer_model(ds, params) == (None, no_bulk_thickness())
    assert unavailable_note(no_bulk_thickness()) in slack_notes(ds, params)
    params.layer_thickness = 8.0
    found = figure_kappa(ds, params)
    assert found is not None and found.source == "layer" and slack_notes(ds, params) == []


def test_the_zt_total_uses_the_layers_kappa_l(project):
    ds = with_layer(dataset(project))
    module, params = figure_of("w90_zt", ds)
    assert params.layer_2d
    layer = module.values(ds, params)
    bulk = module.values(ds, replace(params, layer_2d=False))
    assert not np.allclose(layer, bulk, equal_nan=True)
    params.temperatures = "50, 300"
    found = figure_kappa(ds, params)
    assert found is not None and 50 < found.info.theta_a < 300  # 274 K: the layer's
    notes = draw(module, ds, params)[1].notes
    below = [note for note in notes if "abaixo de θ_a" in note]
    theta = f"{found.info.theta_a:.0f}"
    assert below == [
        f"T = 50 K está abaixo de θ_a = {theta} K: κ_L de Slack extrapolado (superestimado), "
        "ZT subestimado"
    ]


def test_the_layers_average_field_is_off_while_the_box_is_on(project):
    ds = dataset(project)
    module, __ = figure_of("w90_zt", ds)
    (average,) = [f for f in module.param_schema(ds) if f.name == "slack_average"]
    assert average.disabled_by == "layer_2d"
    assert average.disabled_hint == "Na correção 2D as velocidades vêm de K2D e G2D da camada"
    (thickness,) = [f for f in module.param_schema(ds) if f.name == "layer_thickness"]
    assert thickness.requires == "layer_2d" and thickness.optional


# -- R5: the diagnostics and "Salvar grandezas" ---------------------------------------------------
def test_the_diagnostics_show_the_layer(project):
    ds = with_layer(dataset(project))
    lines = diagnostic_groups(ds)["thermo"]
    (line,) = [line for line in lines if line.startswith("Slack 2D (camada)")]
    assert line.startswith(
        "Slack 2D (camada): K2D = 390.00, Y2D = 546.00, G2D = 210.00 N/m, ν2D = 0.3000, t = "
    )
    assert "κ_L(300 K) = " in line
    assert any(line.startswith("Camada em 3D (t = ") for line in lines)
    assert not any(
        line.startswith("Slack 2D") for line in diagnostic_groups(dataset(project))["thermo"]
    )


def test_the_file_has_the_layer_section_with_the_spec_numbers(project):
    ds = with_layer(dataset(project))
    __, params = figure_of("w90_kappa_l", ds)
    text = quantities_markdown(ds, params, datetime(2026, 12, 1, 9, 30))
    assert "## Camada (2D)" in text and "Plano da camada: xy" in text
    for row in (
        "| C11 (thermo_pw) | 2000.000 kbar |",
        "| C66 (thermo_pw) | 700.000 kbar |",
        "| h (altura da célula ao longo da normal, V/A) | 30.0000 Å |",
        "| C11·h (C2D) | 600.000 N/m |",
        "| C22·h (C2D) | 600.000 N/m |",
        "| C12·h (C2D) | 180.000 N/m |",
        "| C66·h (C2D) | 210.000 N/m |",
        "| K2D | 390.000 N/m |",
        "| Y2D | 546.000 N/m |",
        "| G2D | 210.000 N/m |",
        "| ν2D | 0.30000 |",
    ):
        assert row in text
    assert "A figura usa o κ_L da camada 2D." in text
    assert "| t (automática) |" in text
    assert "| Grandeza | Direcional (thermo_pw) | Hill (isotrópica) |" in text  # none in use
    (row,) = [line for line in text.splitlines() if line.startswith("| 300 |")]
    assert row.endswith("| 2.643 |")  # beside the bulk's κ_L(300 K), by its average

    params.layer_2d = False
    params.layer_thickness = 12.5
    text = quantities_markdown(ds, params, datetime(2026, 12, 1, 9, 30))
    assert "A figura usa o κ_L do bulk (3D): correção 2D desmarcada." in text
    assert "| t (digitada) | 12.5000 Å |" in text
    assert "| Grandeza | Direcional (thermo_pw) — usada | Hill (isotrópica) |" in text


def test_without_a_layer_the_file_has_no_layer_section(project):
    ds = dataset(project)
    __, params = figure_of("w90_kappa_l", ds)
    assert "Camada (2D)" not in quantities_markdown(ds, params, datetime(2026, 12, 1))
