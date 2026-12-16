"""The convergence test as a plot (spec 148): which folder is one, its points, the figure, the line of
convergence and what the plot keeps. The series are the user's montmorillonite runs (QE 7.1)."""

from __future__ import annotations

import math
import os
import shutil
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from qe_studio.core.calculations import REGISTRY, module_for
from qe_studio.core.calculations.base import LoadError
from qe_studio.core.calculations.convergence.criterion import (
    converged_index,
    mesh_labels,
    mesh_order,
    plain_number,
    steps,
)
from qe_studio.core.calculations.stamps import changed
from qe_studio.core.config import AppConfig
from qe_studio.core.detection import FolderTarget, detect_folder
from qe_studio.core.plotting.plot_file import apply_stored, read_plot_file, write_plot_file
from qe_studio.core.plotting.session import PlotSession, load_plot
from qe_studio.core.plotting.style import figure_style
from qe_studio.core.plotting.table import to_csv
from qe_studio.core.qe.pw_header import read_pw_header
from qe_studio.core.sniff import SniffCache
from qe_studio.ui.files.detection_service import DetectionService
from reference_helpers import CONVERGENCE, needs_convergence

from conftest import FIXTURES, copy_fixture

SERIES = "qe71_montmorillonite_conv"
MESHES = ["2 1 1", "3 2 1", "4 2 1", "5 3 2", "6 4 3", "8 5 2"]


@pytest.fixture
def ecut(tmp_path) -> Path:
    return copy_fixture(SERIES, tmp_path) / "ecutwfc"


@pytest.fixture
def kpoints(tmp_path) -> Path:
    return copy_fixture(SERIES, tmp_path) / "kpoints"


def kinds(folder: Path) -> list[str]:
    return [r.kind for r in detect_folder(folder, SniffCache().sniff)]


def session_of(folder: Path, **changes) -> PlotSession:
    sniff = SniffCache().sniff
    result, dataset = load_plot(FolderTarget(folder, "convergence", sniff), sniff)
    params = result.module.default_params(AppConfig(), dataset)
    for name, value in changes.items():
        assert hasattr(params, name), name
        setattr(params, name, value)
    return PlotSession(result, dataset, params)


def draw(session: PlotSession) -> Figure:
    figure = Figure(figsize=session.params.figure_size, dpi=60)
    FigureCanvasAgg(figure)
    session.render(figure, figure_style(session.params.background))
    figure.canvas.draw()
    return figure


def legend(ax) -> list[str]:
    found = ax.get_legend()
    return [text.get_text() for text in found.get_texts()] if found else []


def flat_lines(ax) -> list[float]:
    """The height of each horizontal line across the panel."""
    return [line.get_ydata()[0] for line in ax.lines if list(line.get_xdata()) == [0, 1]]


def edit(path: Path, *changes: tuple[str, str]) -> None:
    text = path.read_text()
    for old, new in changes:
        assert old in text, old
        text = text.replace(old, new)
    path.write_text(text)


# -- R1: which folder is one -------------------------------------------------------------------------
@pytest.mark.parametrize("name, count", [("ecutwfc", 10), ("kpoints", 6)])
def test_a_series_is_recognized_with_its_points(name, count):
    folder = FIXTURES / SERIES / name
    (result,) = detect_folder(folder, SniffCache().sniff)
    assert (result.kind, result.badge, result.plottable) == ("convergence", "CONV", True)
    assert len(result.files["outputs"]) == count and result.plot_target == folder
    dataset = session_of(folder).dataset
    assert len(dataset.points) == count and dataset.warnings == []


@needs_convergence
@pytest.mark.parametrize("name, count", [("1_energia_corte", 10), ("2_k-point", 6)])
def test_the_folders_of_the_user_are_recognized(name, count):
    assert kinds(CONVERGENCE / name) == ["convergence"]
    assert len(session_of(CONVERGENCE / name).dataset.points) == count


def test_no_other_folder_changes_its_detection():
    others = [module for module in REGISTRY if module.kind != "convergence"]
    folders = [path for path in FIXTURES.rglob("*") if path.is_dir()]
    sniff = SniffCache().sniff
    found = set()
    for folder in folders:
        before = detect_folder(folder, sniff, modules=others)
        now = detect_folder(folder, sniff)
        if [r.kind for r in now] == ["convergence"]:
            assert before == []
            found.add(folder.relative_to(FIXTURES).as_posix())
        else:
            assert [(r.kind, r.files, r.warnings) for r in now] == [
                (r.kind, r.files, r.warnings) for r in before
            ], folder
    assert found == {f"{SERIES}/ecutwfc", f"{SERIES}/kpoints"}


def test_outputs_opened_alone_is_still_an_scf(ecut):
    assert kinds(ecut / "outputs") == ["scf"]


def test_the_outputs_never_reach_the_other_types(ecut):
    """Next to a run of its own, the folder has both types, each with its own files."""
    shutil.copy(FIXTURES / "si_relax" / "si.rel.out", ecut / "relax.out")
    results = {r.kind: r for r in detect_folder(ecut, SniffCache().sniff)}
    assert set(results) == {"relax", "convergence"}
    assert results["relax"].files == {"relax_out": [ecut / "relax.out"]}


def test_the_base_input_of_the_root_is_not_a_point(kpoints):
    shutil.copy(kpoints / "inputs" / ".kpt2_1_1_0_0_0.in", kpoints / "scf_base.in")
    assert kinds(kpoints) == ["convergence"]
    assert len(session_of(kpoints).dataset.points) == 6


def test_scfs_of_other_systems_are_not_a_test(ecut):
    shutil.copy(FIXTURES / "al_bands" / "al.scf.out", ecut / "outputs" / "al.out")
    assert kinds(ecut) == []


@pytest.mark.parametrize(
    "old, new",
    [
        ("unit-cell volume          =    4708", "unit-cell volume          =    4808"),
        ("width (Ry)=  0.0100", "width (Ry)=  0.0200"),
        ("number of electrons       =       208.00", "number of electrons       =       207.00"),
    ],
)
def test_another_cell_smearing_or_charge_is_not_the_same_system(ecut, old, new):
    edit(ecut / "outputs" / "ecutwfc80.out", (old, new))
    assert kinds(ecut) == []


def test_both_changing_is_not_a_test(kpoints):
    edit(kpoints / "outputs" / ".kpt2_1_1_0_0_0.out", ("80.0000  Ry", "60.0000  Ry"))
    assert kinds(kpoints) == []


def test_neither_changing_is_not_a_test(kpoints):
    for path in (kpoints / "inputs").iterdir():
        shutil.copy(FIXTURES / SERIES / "kpoints/inputs/.kpt2_1_1_0_0_0.in", path)
    assert kinds(kpoints) == []


def test_only_ecutrho_changing_is_not_a_test(kpoints):
    shutil.rmtree(kpoints / "inputs")
    edit(kpoints / "outputs" / ".kpt2_1_1_0_0_0.out", ("640.0000  Ry", "320.0000  Ry"))
    assert kinds(kpoints) == []


def test_without_inputs_the_number_of_kpoints_tells_the_mesh_changed(ecut):
    assert not (ecut / "inputs").exists()
    edit(ecut / "outputs" / "ecutwfc80.out", ("k points=    16", "k points=    20"))
    assert kinds(ecut) == []


def test_the_inputs_win_over_the_number_of_kpoints(ecut):
    """pw.x drops the symmetries the FFT grid does not fit, so the cutoff may change the number."""
    (ecut / "inputs").mkdir()
    source = FIXTURES / SERIES / "kpoints/inputs/.kpt5_3_2_0_0_0.in"
    for output in (ecut / "outputs").iterdir():
        shutil.copy(source, ecut / "inputs" / f"{output.stem}.in")
    edit(ecut / "outputs" / "ecutwfc80.out", ("k points=    16", "k points=    20"))
    assert kinds(ecut) == ["convergence"]
    edit(ecut / "inputs" / "ecutwfc80.in", ("5 3 2 0 0 0", "4 2 1 0 0 0"))
    assert kinds(ecut) == []


def test_one_finished_scf_is_not_enough(ecut):
    for path in (ecut / "outputs").iterdir():
        if path.name not in ("ecutwfc40.out", "ecutwfc50.out"):
            path.unlink()
    assert kinds(ecut) == ["convergence"]
    edit(ecut / "outputs" / "ecutwfc50.out", ("JOB DONE.", ""))
    assert kinds(ecut) == []


def test_the_header_is_read_up_to_the_kpoints():
    header = read_pw_header(FIXTURES / SERIES / "ecutwfc/outputs/ecutwfc90.out")
    assert header is not None
    assert (header.ecutwfc, header.ecutrho, header.n_kpoints) == (90, 720, 16)
    assert dict(header.species) == {"Al": 4, "Ca": 2, "O": 24, "Si": 8}
    assert (header.volume, header.electrons) == (4708.6234, 208)
    assert header.smearing == "Gaussian smearing, width (Ry)= 0.0100"
    assert read_pw_header(Path("/no/such/file.out")) is None


# -- R2: the points ------------------------------------------------------------------------------------
IGNORED = "SCF não terminou ou não convergiu; ponto ignorado"


def test_a_cut_output_is_left_out_with_a_warning(ecut):
    path = ecut / "outputs" / "ecutwfc100.out"
    text = path.read_text()
    path.write_text(text[: text.index("iteration # ", text.index("iteration #  1") + 20)])
    (ecut / "outputs" / "ecutwfc140.out").write_text(text[: text.index("bravais-lattice")])
    dataset = session_of(ecut).dataset
    assert [p.ecutwfc for p in dataset.points] == [40, 50, 60, 70, 80, 90, 110, 120, 130]
    assert dataset.warnings == [f"ecutwfc100.out: {IGNORED}", f"ecutwfc140.out: {IGNORED}"]


def test_an_scf_that_did_not_converge_is_left_out(ecut):
    edit(
        ecut / "outputs" / "ecutwfc130.out",
        ("convergence has been achieved in", "convergence NOT achieved after"),
    )
    dataset = session_of(ecut).dataset
    assert len(dataset.points) == 9 and dataset.warnings == [f"ecutwfc130.out: {IGNORED}"]


def test_a_mesh_without_its_input_is_left_out(kpoints):
    (kpoints / "inputs" / ".kpt8_5_2_0_0_0.in").unlink()
    edit(
        kpoints / "inputs" / ".kpt6_4_3_0_0_0.in",
        ("K_POINTS automatic\n6 4 3 0 0 0", "K_POINTS gamma"),
    )
    dataset = session_of(kpoints).dataset
    assert dataset.labels == MESHES[:4]
    assert [w.split(":")[0] for w in dataset.warnings] == [
        ".kpt6_4_3_0_0_0.out",
        ".kpt8_5_2_0_0_0.out",
    ]
    assert all("ponto ignorado" in w and IGNORED not in w for w in dataset.warnings)


EARLIER = "saída de uma série anterior, guardada em previous_series_N/; ponto ignorado"


def test_an_output_the_job_moved_aside_is_left_out(ecut):
    """A pull deletes nothing: the old outputs stay here beside the copy in ``previous_series_1/``."""
    kept = ecut / "previous_series_1" / "outputs"
    kept.mkdir(parents=True)
    for name in ("ecutwfc120.out", "ecutwfc130.out"):
        shutil.copy2(ecut / "outputs" / name, kept / name)
    (result,) = detect_folder(ecut, SniffCache().sniff)
    assert len(result.files["outputs"]) == 8
    dataset = session_of(ecut).dataset
    assert [p.ecutwfc for p in dataset.points] == [40, 50, 60, 70, 80, 90, 100, 110]
    assert dataset.warnings == [f"ecutwfc120.out: {EARLIER}", f"ecutwfc130.out: {EARLIER}"]
    # The new series ran 120 Ry again: another output, so its point is back.
    with (ecut / "outputs" / "ecutwfc120.out").open("a") as again:
        again.write("\n")
    assert [p.ecutwfc for p in session_of(ecut).dataset.points][-1] == 120
    # The earlier series is a test of its own.
    assert kinds(ecut / "previous_series_1") == ["convergence"]


def test_a_single_point_is_drawn_and_none_is_an_error(ecut):
    for path in (ecut / "outputs").iterdir():
        if path.name not in ("ecutwfc40.out", "ecutwfc50.out"):
            path.unlink()
    broken = ("convergence has been achieved in", "convergence NOT achieved after")
    edit(ecut / "outputs" / "ecutwfc50.out", broken)
    session = session_of(ecut)
    figure = draw(session)
    assert legend(figure.axes[0]) == ["Não convergiu com |ΔE| ≤ 0.001 Ry"]
    assert "dois pontos" in figure.axes[1].texts[0].get_text()
    assert session.info is not None and session.info.summary == "1 ponto"
    edit(ecut / "outputs" / "ecutwfc40.out", broken)
    with pytest.raises(LoadError):
        session_of(ecut)


# -- R3: the figure --------------------------------------------------------------------------------------
def test_the_cutoffs_are_a_numeric_axis():
    figure = draw(session_of(FIXTURES / SERIES / "ecutwfc"))
    energy, delta = figure.axes
    assert list(energy.lines[0].get_xdata()) == [*range(40, 140, 10)]
    assert list(delta.lines[0].get_xdata()) == [*range(50, 140, 10)]
    assert (energy.get_ylabel(), delta.get_ylabel()) == ("Energia total (Ry)", "|ΔE| (Ry)")
    assert delta.get_xlabel() == "ecutwfc (Ry)" and delta.get_yscale() == "log"
    assert energy.yaxis.get_offset_text().get_text() == ""  # the energies written out
    assert all("1802." in t.get_text() for t in energy.get_yticklabels())


def test_the_meshes_are_texts_ordered_by_their_product():
    figure = draw(session_of(FIXTURES / SERIES / "kpoints"))
    bottom = figure.axes[1]
    assert [t.get_text() for t in bottom.get_xticklabels()] == MESHES
    assert list(bottom.get_xticks()) == [0, 1, 2, 3, 4, 5]
    assert bottom.get_xlabel() == "Malha de k-points"


def test_a_tie_of_the_product_goes_by_n1_n2_n3():
    meshes = [(4, 1, 1, 0, 0, 0), (2, 2, 1, 0, 0, 0), (1, 2, 2, 0, 0, 0), (3, 1, 1, 0, 0, 0)]
    ordered = sorted(meshes, key=mesh_order)
    assert mesh_labels(ordered) == ["3 1 1", "1 2 2", "2 2 1", "4 1 1"]


def test_the_shifts_are_shown_when_one_has_them(kpoints):
    edit(kpoints / "inputs" / ".kpt5_3_2_0_0_0.in", ("5 3 2 0 0 0", "5 3 2 1 1 1"))
    labels = session_of(kpoints).dataset.labels
    assert labels[2:4] == ["4 2 1 0 0 0", "5 3 2 1 1 1"]


def test_a_difference_of_zero_is_drawn(ecut):
    edit(ecut / "outputs" / "ecutwfc130.out", ("-1802.34881732", "-1802.34830861"))
    session = session_of(ecut)
    assert session.dataset.deltas[-1] == 0
    drawn = draw(session).axes[1].lines[0].get_ydata()
    assert all(value > 0 for value in drawn)
    assert session.format_coordinates(130, 0, 1).endswith("|ΔE| = 0.0e+00 Ry")


def test_the_cursor_tells_the_nearest_point():
    session = session_of(FIXTURES / SERIES / "ecutwfc")
    text = "90 Ry · E = −1802.346268 Ry · |ΔE| = 1.1e-03 Ry"
    assert session.format_coordinates(88, 0, 0) == session.format_coordinates(93, 1, 1) == text
    assert session.format_coordinates(-5, 0, 0) == "40 Ry · E = −1802.236482 Ry"
    meshes = session_of(FIXTURES / SERIES / "kpoints")
    assert meshes.format_coordinates(4.3, 0, 0).startswith("6 4 3 · E = ")


# -- R4: the line of convergence ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "name, label, energy",
    [("ecutwfc", "90 Ry", -1802.34626809), ("kpoints", "6 4 3", -1802.34267550)],
)
def test_the_series_converge_with_the_default_tolerance(name, label, energy):
    session = session_of(FIXTURES / SERIES / name)
    top, bottom = draw(session).axes
    assert legend(top) == [f"Convergido em {label}"] and flat_lines(top) == [energy]
    assert flat_lines(bottom) == [0.001]
    if name == "kpoints":  # a small step with a larger one after it proves nothing
        assert abs(session.dataset.deltas[MESHES.index("5 3 2") - 1]) < 0.001


@pytest.mark.parametrize("name", ["ecutwfc", "kpoints"])
def test_a_tighter_tolerance_has_no_converged_point(name):
    top, bottom = draw(session_of(FIXTURES / SERIES / name, tolerance=1e-5)).axes
    assert flat_lines(top) == [] and flat_lines(bottom) == [1e-5]
    assert legend(top) == ["Não convergiu com |ΔE| ≤ 0.00001 Ry"]


def test_a_step_equal_to_the_tolerance_passes():
    assert converged_index(steps([-1802.345, -1802.346, -1802.347]), 0.001) == 0


@given(st.lists(st.floats(-1, 1), max_size=12), st.floats(1e-6, 1))
def test_the_converged_point_is_the_first_one_that_holds(deltas, tolerance):
    holds = [i for i in range(len(deltas)) if all(abs(delta) <= tolerance for delta in deltas[i:])]
    assert converged_index(deltas, tolerance) == (holds[0] if holds else None)


def test_numbers_are_written_out():
    assert [plain_number(v) for v in (0.001, 1e-5, 2.0)] == ["0.001", "0.00001", "2"]


# -- R5: the panel, the .plot and the CSV ------------------------------------------------------------------
def test_the_switches_take_away_the_lines_and_the_panel():
    folder = FIXTURES / SERIES / "ecutwfc"
    top, bottom = draw(session_of(folder, show_line=False)).axes
    assert flat_lines(top) == flat_lines(bottom) == [] and legend(top) == legend(bottom) == []
    (only,) = draw(session_of(folder, show_delta=False)).axes
    assert only.get_xlabel() == "ecutwfc (Ry)" and legend(only) == ["Convergido em 90 Ry"]


def test_the_tolerance_is_remembered(ecut):
    session = session_of(ecut, tolerance=0.0005)
    write_plot_file(ecut, "convergence", session.params)
    stored, warnings = read_plot_file(ecut, "convergence")
    assert stored is not None and warnings == []
    fresh = session_of(ecut)
    schema = fresh.module.param_schema(fresh.dataset)
    assert apply_stored(fresh.params, stored, schema, fresh.module.view_fields) == []
    assert fresh.params.tolerance == 0.0005
    for junk in (0, -1, "x", math.nan):
        assert apply_stored(fresh.params, {"tolerance": junk}, schema) == ["tolerance"]


def test_the_csv_has_the_value_the_energy_and_the_signed_step():
    def csv(name: str) -> list[str]:
        session = session_of(FIXTURES / SERIES / name)
        table = session.module.table(session.dataset, session.params)
        assert table is not None
        return to_csv(table).split("\n")

    assert csv("ecutwfc")[:3] == [
        "ecutwfc (Ry);Energia total (Ry);ΔE (Ry)",
        "40;-1802,23648214;",
        "50;-1802,30845825;-0,07197611",
    ]
    meshes = csv("kpoints")
    assert meshes[0].startswith("Malha de k-points;")
    assert meshes[3] == "4 2 1;-1802,34423269;0,00335426"


def test_zoom_is_kept_and_undone():
    session = session_of(FIXTURES / SERIES / "kpoints")
    session.apply_limits([((2.5, 5.5), (0, 1)), ((2.5, 5.5), (0, 1))])
    assert draw(session).axes[1].get_xlim() == (2.5, 5.5)
    session.reset_view()
    assert draw(session).axes[1].get_xlim() == (-0.5, 5.5)


# -- a job still running ---------------------------------------------------------------------------------------
def test_a_new_output_marks_the_figure_and_joins_it_when_made_again(ecut):
    """ "Regenerar" loads the result it has: the folder is listed again by the load."""
    late = ecut / "outputs" / "ecutwfc130.out"
    text = late.read_text()
    late.unlink()
    session = session_of(ecut)
    assert len(session.dataset.points) == 9 and not changed(session.result.stamps)
    late.write_text(text)
    os.utime(ecut / "outputs", ns=(1, 1))  # whatever the clock's grain, another date
    assert changed(session.result.stamps)
    again = module_for("convergence").load(session.result, SniffCache().sniff)
    assert len(again.points) == 10


def test_a_folder_that_is_no_longer_a_test_says_so(ecut):
    session = session_of(ecut)
    shutil.rmtree(ecut / "outputs")
    with pytest.raises(LoadError):
        session.module.load(session.result, SniffCache().sniff)


def test_a_change_in_outputs_detects_the_folder_again(qtbot, ecut):
    service = DetectionService()
    assert [r.kind for r in service.detect_now(ecut)] == ["convergence"]
    service.invalidate(ecut / "outputs")
    assert service.peek_results(ecut) is None
    assert service.wait()


def test_the_figure_flows_through_the_window(qtbot, main_window, ecut):
    window = main_window
    sniff = window.service.sniff_cache.sniff
    with qtbot.waitSignal(window.plot_ready, timeout=20_000):
        window.plot_workflow.load(FolderTarget(ecut, "convergence", sniff), auto_export=False)
    view = window.current_plot()
    assert view.session.kind == "convergence"
    window.params.set_param("tolerance", 0.0005)
    qtbot.waitUntil(lambda: view.session.info.summary.split(" · ")[1].startswith("Não"))
    window.plot_settings.flush_now()
    stored, _warnings = read_plot_file(ecut, "convergence")
    assert stored is not None and stored["tolerance"] == 0.0005
