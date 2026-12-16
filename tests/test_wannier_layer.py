"""κ_L of the 2D layer in the Wannier90 figures (specs 123, 149): "Usar aproximação 2D", the layer
taken from the bulk's C_ij or from the thermo_pw of its own supercell, its κ_L in the κ_L and ZT total
figures, the diagnostics and "Salvar grandezas". No Qt.

The tree is the user's illite slab (``wannier_helpers``) with the real thermo_pw of the illite bulk.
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

from qe_studio.core.analysis.layer2d import LayerFacts, LayerModuli, other_frame
from qe_studio.core.calculations import module_for
from qe_studio.core.calculations.base import Stores
from qe_studio.core.calculations.wannier90.data import load_wannier
from qe_studio.core.calculations.wannier90.diagnostics import diagnostic_groups
from qe_studio.core.calculations.wannier90.figure_sources import (
    Resolved,
    SourcePlan,
    check_source,
    is_layer_run,
    plan_sources,
)
from qe_studio.core.calculations.wannier90.kappa_layer import (
    layer_model,
    no_bulk_thickness,
    only_2d,
    recommend_2d,
    unavailable_note,
)
from qe_studio.core.calculations.wannier90.kappa_slack import figure_kappa, slack_notes
from qe_studio.core.calculations.wannier90.other_folders import layer_off_surface
from qe_studio.core.calculations.wannier90.quantities import quantities_markdown
from qe_studio.core.calculations.wannier90.render_kappa import kappa_l_title
from qe_studio.core.config import AppConfig
from qe_studio.core.detection import FigureTarget, detect_folder
from qe_studio.core.plotting.session import build_session
from qe_studio.core.plotting.style import figure_style
from qe_studio.core.project.compounds import CompoundStore
from qe_studio.core.project.folder_memory import FolderMemory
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


def detection(project: Path, thermo: Path | None = None, name: str = "7_w90"):
    sniff = SniffCache()
    (result,) = [r for r in detect_folder(project / name, sniff.sniff) if r.kind == "wannier90"]
    result.sources = {
        "bands": project / "5_bands",
        "pdos": project / "3_pdos",
        "thermo_pw": thermo or project / "thermo",
    }
    return result, sniff.sniff


def dataset(project: Path, thermo: Path | None = None, name: str = "7_w90"):
    return load_wannier(*detection(project, thermo, name))


def with_layer(ds):
    """The dataset with the spec's layer on the slab's cell (the R3 numbers)."""
    text = (ds.folder / "scf.in").read_text(encoding="utf-8")
    elastic = tuple(tuple(1.0 if i == j else 0.0 for j in range(6)) for i in range(6))
    read = LayerFacts.from_input(text, elastic)
    moduli = LayerModuli("xy", C_PLANE, H, read.moduli.area)
    return replace(ds, layer=LayerFacts(moduli, read.structure), layer_reason="")


def figure_of(kind: str, ds, two_d: bool = False):
    module = module_for(kind)
    params = module.default_params(AppConfig(), ds)
    params.layer_2d = two_d or params.layer_2d
    return module, params


def draw(module, ds, params):
    figure = Figure()
    info = module.render(figure, ds, params, figure_style(params.background))
    return figure, info


def names(module, ds) -> list[str]:
    return [f.name for f in module.param_schema(ds)]


# -- the box -------------------------------------------------------------------------------------
def test_the_box_is_off_and_recommended_on_a_surface(project):
    ds = dataset(project)  # the .win has boltz_2d_dir = z: it does not turn the box on
    module, params = figure_of("w90_kappa_l", ds)
    assert not params.layer_2d and "layer_2d" in names(module, ds)
    assert recommend_2d() in draw(module, ds, params)[1].notes
    assert kappa_l_title(module.title_text, ds, params).startswith("κ_L de Slack do bulk, média")
    params.layer_2d = True
    assert recommend_2d() not in draw(module, ds, params)[1].notes


def test_the_box_is_the_folders_choice_not_the_plot_files(project, tmp_path):
    found, sniff = detection(project)
    memory = FolderMemory(tmp_path / "folders.json", root=project.parent)
    stores = Stores(CompoundStore(), memory=memory)
    sources = Sources.from_mapping(found.sources)
    result = FigureTarget(found.folder, "w90_kappa_l", sources, sniff, memory).build()
    ds = load_wannier(result, sniff)
    module = module_for("w90_kappa_l")

    def session(stored=None):
        found, __ = build_session(result, ds, AppConfig(), (stored, []), memory, None, stores)
        return found

    assert not session().params.layer_2d
    assert not session({"layer_2d": True}).params.layer_2d  # an old .plot
    memory.set_use_2d(ds.folder, True)
    assert session().params.layer_2d
    restarted = FolderMemory(tmp_path / "folders.json", root=project.parent)
    assert restarted.use_2d(ds.folder) is True
    one, two = session(), session()
    one.params.layer_2d = False
    assert one.persist("layer_2d", stores) and memory.use_2d(ds.folder) is False
    assert not one.edited  # neither a .plot edit nor undone by "Restaurar padrões"
    two.reload_stored(stores)  # the other figures of the folder
    assert not two.params.layer_2d and not two.edited
    assert module.stored_params(ds, Stores(CompoundStore())) == {}


# -- the layer from the bulk's C_ij (spec 149) ----------------------------------------------------
def test_the_layer_from_the_bulk_in_the_xy_plane(project):
    ds = dataset(project)
    layer = ds.layer
    assert layer is not None and layer.from_bulk and not ds.layer_run and ds.thermo is not None
    moduli = layer.moduli
    elastic = ds.thermo.elastic
    assert elastic is not None and ds.bulk is not None and ds.surface is not None
    c11, c22, c12, c66 = elastic[0][0], elastic[1][1], elastic[0][1], elastic[5][5]
    assert moduli.plane == "xy" and moduli.c == (c11, c22, c12, c66)
    t = ds.surface.n_material * ds.bulk.v_atom / moduli.area
    assert moduli.h == pytest.approx(t)
    assert moduli.k2d == pytest.approx(t * 0.01 * (c11 + c22 + 2 * c12) / 4)
    assert moduli.g2d == pytest.approx(t * 0.01 * c66)
    # The slab's atoms and masses: the bulk's for its elements, the standard ones of MeHg's.
    assert layer.structure.nat == 81 and layer.structure.masses["Hg"] == pytest.approx(200.59, 0.01)
    assert layer.structure.masses["O"] == ds.bulk.masses["O"]
    # C2D grows with t, the mass per area does not: the velocities go as √t.
    assert layer.at(2 * t).v_l == pytest.approx(np.sqrt(2) * layer.v_l)

    module, params = figure_of("w90_kappa_l", ds, two_d=True)
    found = figure_kappa(ds, params)
    assert found is not None and found.source == "layer"
    assert found.info.kt == pytest.approx(layer.slack(t).kt)
    assert draw(module, ds, params)[0].get_suptitle().startswith("κ_L de Slack da camada 2D")
    zt, zt_on = figure_of("w90_zt", ds, two_d=True)
    assert not np.allclose(
        zt.values(ds, zt_on), zt.values(ds, replace(zt_on, layer_2d=False)), equal_nan=True
    )
    (line,) = [line for line in diagnostic_groups(ds)["thermo"] if line.startswith("Slack 2D")]
    assert line.startswith("Slack 2D (do bulk): K2D = ")
    text = quantities_markdown(ds, params, datetime(2026, 12, 16, 9, 30))
    assert "Pasta do thermo_pw do bulk (C2D = t·C)" in text and "| C11·t (C2D) |" in text
    assert "h (altura da célula" not in text and "`C2D = t·C`" in text


def test_the_layer_from_the_bulk_in_the_xz_plane(project, tmp_path):
    copy_fixture("qe71_ilite010_wannier", tmp_path).rename(project / "8_w90")
    ds = dataset(project, name="8_w90")
    layer = ds.layer
    assert layer is not None and ds.thermo is not None and ds.thermo.elastic is not None
    elastic = ds.thermo.elastic
    assert layer.moduli.plane == "xz"
    assert layer.moduli.c == (elastic[0][0], elastic[2][2], elastic[0][2], elastic[4][4])
    # This plane holds the stacking direction: ν2D is past 2/3, so there is no 2D κ_L.
    module, params = figure_of("w90_kappa_l", ds, two_d=True)
    assert layer.moduli.nu2d > 2 / 3
    found = figure_kappa(ds, params)
    assert found is not None and found.source == "directional"
    assert any(
        note.startswith("Aproximação 2D indisponível: ν = ") and note.endswith("do bulk (3D).")
        for note in draw(module, ds, params)[1].notes
    )
    params.layer_2d = False  # a layer that cannot be computed is not recommended
    assert recommend_2d() not in draw(module, ds, params)[1].notes


def test_a_rotated_slab_is_refused(project):
    win = project / "7_w90" / "ilite.win"
    text = win.read_text(encoding="utf-8")
    head, rest = text.split("begin unit_cell_cart")
    cell, tail = rest.split("end unit_cell_cart")
    atoms_head, atoms_rest = tail.split("begin atoms_cart")
    atoms, atoms_tail = atoms_rest.split("end atoms_cart")

    def turned(block: str, first: int) -> str:
        lines = []
        for line in block.splitlines():
            tokens = line.split()
            if len(tokens) == first + 3:  # (x, y, z) → (−y, x, z): 90° about the vacuum
                x, y, z = tokens[first:]
                line = " ".join([*tokens[:first], str(-float(y)), x, z])
            lines.append(line)
        return "\n".join(lines) + "\n"

    win.write_text(
        f"{head}begin unit_cell_cart{turned(cell, 0)}end unit_cell_cart{atoms_head}"
        f"begin atoms_cart{turned(atoms, 1)}end atoms_cart{atoms_tail}",
        encoding="utf-8",
    )
    ds = dataset(project)
    assert ds.layer is None and ds.layer_reason == other_frame()
    module, params = figure_of("w90_kappa_l", ds, two_d=True)
    assert unavailable_note(other_frame()) in draw(module, ds, params)[1].notes


# -- the layer's own thermo_pw --------------------------------------------------------------------
def test_one_row_and_when_the_dialog_opens_for_the_box(project, tmp_path):
    folder = project / "7_w90"
    resolved = Resolved(Sources(thermo_pw=project / "thermo"))
    bulk = SourcePlan(folder, resolved, is_surface=False)
    assert [row.key for row in bulk.rows] == ["bands", "pdos", "thermo_pw"]
    assert not bulk.must_ask_2d
    surface = SourcePlan(folder, resolved, is_surface=True)
    assert [row.key for row in surface.rows][-1] == "bulk_scf"
    assert surface.asking == ("bands", "pdos") and surface.must_ask_2d
    assert not SourcePlan(folder, resolved, True, use_2d=False).must_ask_2d
    assert not SourcePlan(folder, Resolved(Sources()), True).must_ask_2d  # no thermo_pw
    run = SourcePlan(folder, resolved, True, layer_run=True)
    assert run.asking == ("bands", "pdos", "bulk_scf") and not run.must_ask_2d
    result, __ = detection(project)
    memory = FolderMemory(tmp_path / "folders.json", root=project.parent)
    memory.set_sources(folder, {"thermo_pw": project / "thermo"})
    assert plan_sources(result, memory).must_ask_2d
    memory.set_use_2d(folder, False)
    assert not plan_sources(result, memory).must_ask_2d
    memory.set_sources(folder, {"thermo_pw": layer_folder(project)})
    assert plan_sources(result, memory).layer_run


def test_the_vacuum_tells_a_layers_thermo_pw_from_the_bulks(project):
    assert not is_layer_run(project / "thermo") and not is_layer_run(project / "5_bands")
    folder = layer_folder(project)
    assert is_layer_run(folder) and check_source("thermo_pw", folder) == ""


def test_a_layers_thermo_pw_is_only_2d(project, tmp_path):
    folder = layer_folder(project)
    ds = dataset(project, thermo=folder)
    layer = ds.layer
    assert ds.layer_run and layer is not None and not layer.from_bulk
    assert layer.moduli.plane == "xy" and layer.structure.nat == 81
    assert ds.layer_input == folder / "scf.in" and ds.slack is None and ds.bulk is None
    module, params = figure_of("w90_kappa_l", ds)
    assert params.layer_2d
    (box,) = [f for f in module.param_schema(ds) if f.name == "layer_2d"]
    assert box.locked == only_2d()
    stores = Stores(CompoundStore(), memory=FolderMemory(tmp_path / "f.json", root=project.parent))
    assert module.stored_params(ds, stores) == {}
    notes = draw(module, ds, params)[1].notes
    assert recommend_2d() not in notes
    assert unavailable_note(no_bulk_thickness(), bulk=False) in notes
    params.layer_thickness = 8.0
    found = figure_kappa(ds, params)
    assert found is not None and found.source == "layer" and slack_notes(ds, params) == []
    text = quantities_markdown(ds, params, datetime(2026, 12, 16))
    assert "Pasta do thermo_pw da camada (C2D = h·C)" in text
    assert "## Entradas" not in text and "κ_L do bulk" not in text


def test_a_layers_thermo_pw_off_a_surface_gives_no_kappa(project):
    win = project / "7_w90" / "ilite.win"
    lines = win.read_text(encoding="utf-8").splitlines(keepends=True)
    lines = [line for line in lines if "boltz_2d_dir" not in line]
    # The vacuum taken out of the cell too: the run is no longer a surface.
    start = lines.index("begin unit_cell_cart\n")
    lines[start + 4] = "  -1.960106735   0.000000000   9.913584681\n"
    win.write_text("".join(lines), encoding="utf-8")
    ds = dataset(project, thermo=layer_folder(project))
    assert not ds.is_surface and ds.layer is None and not ds.has_kappa
    assert layer_off_surface() in ds.groups["read"]


# -- R3, R4: the figures with the layer ----------------------------------------------------------
def test_the_kappa_l_figure_uses_the_layer(project):
    ds = with_layer(dataset(project))
    module, params = figure_of("w90_kappa_l", ds, two_d=True)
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
    module, params = figure_of("w90_kappa_l", ds, two_d=True)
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
    module, params = figure_of("w90_zt", ds, two_d=True)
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
    assert average.disabled_hint == "Na aproximação 2D as velocidades vêm de K2D e G2D da camada"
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


def test_the_file_has_the_layer_section_with_the_spec_numbers(project):
    ds = with_layer(dataset(project))
    __, params = figure_of("w90_kappa_l", ds, two_d=True)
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
    assert "A figura usa o κ_L do bulk (3D): aproximação 2D desmarcada." in text
    assert "| t (digitada) | 12.5000 Å |" in text
    assert "| Grandeza | Direcional (thermo_pw) — usada | Hill (isotrópica) |" in text


def test_without_a_layer_the_file_has_no_layer_section(project):
    ds = replace(dataset(project), layer=None)
    __, params = figure_of("w90_kappa_l", ds)
    assert "Camada (2D)" not in quantities_markdown(ds, params, datetime(2026, 12, 1))
