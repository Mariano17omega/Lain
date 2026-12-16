"""One tab per Wannier90 folder, with its figures walked inside it (spec 134), in the window.

The tree is the fixtures' slab inside the window's root, with its ``fingerprint.md``
(``wannier_helpers``) and the 2D layer's folder left empty: no dialog asks for the other folders.
"""

from __future__ import annotations

import threading

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from figure_tab_helpers import FIGURES, WAIT_MS, figure_tabs, figures_open, loaded, open_figure
from qe_studio.core.calculations import module_for
from qe_studio.core.config import LoadedConfig, parse_config
from qe_studio.core.plotting.plot_file import read_plot_file
from qe_studio.ui.dialogs.overwrite import OverwriteChoice
from qe_studio.ui.plot.grids_controller import open_sessions
from qe_studio.ui.widgets.plot.figure_view import FigureSetView
from toast_helpers import told_texts

from wannier_helpers import answer_2d, wannier_project, write_fingerprint


@pytest.fixture
def proj(demo_project):
    proj = wannier_project(demo_project)
    write_fingerprint(proj / "7_w90")
    return proj


@pytest.fixture
def window(main_window, proj):
    answer_2d(main_window.memory, proj / "7_w90")  # the slab is a surface (spec 149)
    return main_window


@pytest.fixture
def questions(monkeypatch):
    """The file lists the overwrite question was asked with; it answers "Sobrescrever"."""
    asked: list[list] = []

    def ask(parent, existing, new_stem):
        asked.append(list(existing))
        return OverwriteChoice.OVERWRITE, False

    monkeypatch.setattr("qe_studio.ui.plot.plot_export.ask_overwrite", ask)
    return asked


def generate(qtbot, window, folder, auto_export: bool = False) -> FigureSetView:
    window.generate_plot_for(folder, auto_export=auto_export)
    qtbot.waitUntil(
        lambda: bool(figure_tabs(window)) and loaded(window) and not window.plot_workflow.exporting,
        timeout=WAIT_MS,
    )
    (view,) = figure_tabs(window)
    return view


def ask_for(monkeypatch, window_factory, demo_project, proj, kinds: list[str]):
    """A window whose "Quais gráficos?" answers ``kinds``."""
    monkeypatch.setattr("qe_studio.ui.plot.figure_set.ask_figures", lambda *a: list(kinds))
    config = parse_config(
        {"paths": {"local_root": str(demo_project)}, "plot": {"ask_figures": True}}
    )
    window = window_factory(loaded=LoadedConfig(config, None))
    answer_2d(window.memory, proj / "7_w90")
    return window


def settle(qtbot, window, view, kind: str) -> None:
    qtbot.waitUntil(lambda: view.session.kind == kind and loaded(window), timeout=WAIT_MS)


# -- R2: one tab per folder -----------------------------------------------------------------------
def test_generating_opens_one_tab_with_every_figure(qtbot, window, proj):
    view = generate(qtbot, window, proj / "7_w90")
    assert window.workspace.keys() == [window.workspace.keys()[0]]
    assert figures_open(window) == sorted(FIGURES)
    assert view.session.kind == "w90_bands"  # the first of the groups
    tabs = window.workspace.tabs
    assert tabs.tabText(tabs.currentIndex()) == "Wannier90 · 7_w90"
    assert window.params.session is view.session and not window.params.figure_line.isHidden()
    assert window._actions["plot.export_all"].isEnabled()


def test_a_folder_with_one_figure_opens_a_tab_as_before(qtbot, window, demo_project):
    window.generate_plot_for(demo_project / "03_bands", auto_export=False)
    qtbot.waitUntil(lambda: window.current_plot() is not None, timeout=WAIT_MS)
    assert not isinstance(window.current_plot(), FigureSetView)
    assert window.params.figure_line.isHidden()
    assert not window._actions["plot.export_all"].isEnabled()


def test_with_the_tab_open_only_the_figure_on_show_is_redone_and_exported(qtbot, window, proj):
    folder = proj / "7_w90"
    view = generate(qtbot, window, folder)
    window.plot_workflow.figure_tabs.go(view, "w90_sigma")
    settle(qtbot, window, view, "w90_sigma")
    window.params.set_param("temperatures", "100, 300")
    before = {s.kind: s for s in view.sessions}
    with qtbot.waitSignal(window.export_finished, timeout=WAIT_MS):
        window.generate_plot_for(folder)
    qtbot.waitUntil(lambda: loaded(window) and not window.plot_workflow.exporting, timeout=WAIT_MS)
    changed = [s.kind for s in view.sessions if s is not before[s.kind]]
    assert changed == ["w90_sigma"] and figure_tabs(window) == [view]
    assert view.session.params.temperatures == "100, 300"  # the edit is kept
    written = {p.stem for p in (folder / "plots").glob("*.png")}
    assert len(written) == 1 and "sigma" in written.pop()


def test_generating_over_existing_files_asks_once(qtbot, window, proj, questions, monkeypatch):
    folder = proj / "7_w90"
    generate(qtbot, window, folder, auto_export=True)
    assert questions == [] and len(list((folder / "plots").glob("*.png"))) == len(FIGURES)
    window.workspace.close_current()

    def cancel(parent, existing, new_stem):  # the question is the point: no second full export
        questions.append(list(existing))
        return OverwriteChoice.CANCEL, False

    monkeypatch.setattr("qe_studio.ui.plot.plot_export.ask_overwrite", cancel)
    generate(qtbot, window, folder, auto_export=True)
    assert len(questions) == 1 and len(questions[0]) >= len(FIGURES)


def test_closing_the_tab_discards_the_figures_and_keeps_the_plot_files(qtbot, window, proj):
    folder = proj / "7_w90"
    view = generate(qtbot, window, folder)
    window.params.set_param("emin", -3.0)
    keys = [s.key for s in view.sessions]
    window.workspace.close_current()
    window.plot_settings.flush_now()
    assert figures_open(window) == [] and window.params.session is None
    assert window.params.figure_line.isHidden()
    assert not any(key in window.params._bodies for key in keys)
    assert (read_plot_file(folder, "w90_bands")[0] or {})["emin"] == -3.0


def test_closing_the_tab_ends_a_figure_still_being_loaded(
    qtbot, window_factory, demo_project, proj, monkeypatch
):
    window = ask_for(monkeypatch, window_factory, demo_project, proj, ["w90_bands"])
    view = generate(qtbot, window, proj / "7_w90")
    window.plot_workflow.figure_tabs.go(view, "w90_dos")  # not generated: loading
    window.workspace.close_current()
    qtbot.wait(500)
    assert figure_tabs(window) == [] and loaded(window)


def test_closing_the_tab_while_a_figure_still_loads_exports_nothing(
    qtbot, window, proj, monkeypatch
):
    folder = proj / "7_w90"
    gate, dos = threading.Event(), type(module_for("w90_dos"))
    real = dos.load_cached

    def slow(self, result, sniff):
        gate.wait(10)
        return real(self, result, sniff)

    monkeypatch.setattr(dos, "load_cached", slow)
    window.generate_plot_for(folder)
    qtbot.waitUntil(lambda: len(figures_open(window)) == len(FIGURES) - 1, timeout=WAIT_MS)
    window.workspace.close_current()  # a rename of the folder closes it this way too
    gate.set()
    qtbot.wait(500)
    assert figure_tabs(window) == [] and loaded(window) and not window.plot_workflow.exporting
    assert not list((folder / "plots").glob("*.png"))


# -- R3: walking inside the tab -------------------------------------------------------------------
def test_the_arrows_and_the_ends_follow_the_groups_and_skip_what_cannot_open(qtbot, window, proj):
    folder = proj / "7_w90"
    window.memory.set_sources(folder, {}, {"thermo_pw", "bulk_scf"})
    view = generate(qtbot, window, folder)
    assert len(view.sessions) == len(FIGURES) - 3
    window.show()
    window.activateWindow()
    qtbot.waitUntil(lambda: QApplication.activeWindow() is window)
    window.plot_workflow.figure_tabs.go(view, "w90_zte")
    view.canvas.setFocus()
    assert QApplication.focusWidget() is view.canvas

    def press(key, expected: str) -> None:
        qtbot.keyClick(view.canvas, key)
        settle(qtbot, window, view, expected)

    press(Qt.Key.Key_Right, "w90_seebeck_t")
    press(Qt.Key.Key_Left, "w90_zte")
    press(Qt.Key.Key_End, "w90_zte_t")  # κ_L and ZT total cannot open
    press(Qt.Key.Key_Right, "w90_bands")
    press(Qt.Key.Key_Left, "w90_zte_t")
    press(Qt.Key.Key_Home, "w90_bands")
    window.plot_workflow.figure_tabs.go(view, "w90_kappa_l")
    assert view.session.kind == "w90_bands" and view.wanted == "w90_bands"


def test_the_list_shows_the_groups_with_the_reason_and_a_check(qtbot, window, proj):
    folder = proj / "7_w90"
    window.memory.set_sources(folder, {}, {"thermo_pw", "bulk_scf"})
    view = generate(qtbot, window, folder)
    assert view.nav.name.text() == "Janela › Bandas DFT × Wannier90"
    view.nav.fill_menu()
    actions = view.nav.menu_of_figures.actions()
    headers = [a.text() for a in actions if a.data() is None]
    assert headers == [
        "Janela",
        "Transporte × μ − E_F",
        "Transporte × T",
        "Rede e ZT total · precisa do thermo_pw",
    ]
    figures = {a.data(): a for a in actions if a.data() is not None}
    assert len(figures) == len(FIGURES)
    assert not figures["w90_kappa_l"].isEnabled() and figures["w90_dos"].isEnabled()
    assert [k for k, a in figures.items() if not a.icon().isNull()] == ["w90_bands"]
    figures["w90_dos"].trigger()
    settle(qtbot, window, view, "w90_dos")


def test_a_figure_not_generated_yet_is_generated_without_exporting(
    qtbot, window_factory, demo_project, proj, monkeypatch
):
    window = ask_for(monkeypatch, window_factory, demo_project, proj, ["w90_bands"])
    folder = proj / "7_w90"
    view = generate(qtbot, window, folder)
    assert figures_open(window) == ["w90_bands"]
    view.nav.next.click()
    settle(qtbot, window, view, "w90_dos")
    assert figures_open(window) == ["w90_bands", "w90_dos"]
    assert window.params.session is view.session
    assert not (folder / "plots").exists() or not list((folder / "plots").glob("*.png"))


def test_a_figure_walked_to_draws_like_one_opened_there(qtbot, window, proj):
    folder = proj / "7_w90"
    open_figure(qtbot, window, folder, "w90_kappa_l")
    fresh = [ax.get_position().bounds for ax in window.current_plot().figure.axes]
    window.workspace.close_current()
    open_figure(qtbot, window, folder, "w90_sigma")
    view = window.current_plot()
    window.plot_workflow.figure_tabs.go(view, "w90_kappa_l")
    walked = [ax.get_position().bounds for ax in view.figure.axes]
    assert len(walked) == len(fresh)
    for ours, theirs in zip(walked, fresh, strict=True):
        assert ours == pytest.approx(theirs, abs=0.02)


def test_the_figure_seen_last_opens_after_a_restart(qtbot, window_factory, window, proj):
    folder = proj / "7_w90"
    view = generate(qtbot, window, folder)
    window.plot_workflow.figure_tabs.go(view, "w90_pf_t")
    settle(qtbot, window, view, "w90_pf_t")
    window.close()
    again = window_factory()
    assert generate(qtbot, again, folder).session.kind == "w90_pf_t"


# -- R4: the panel follows the figure -------------------------------------------------------------
def test_the_panel_arrows_change_the_figure_and_the_edit_goes_to_its_plot_file(qtbot, window, proj):
    folder = proj / "7_w90"
    view = generate(qtbot, window, folder)
    assert window.params.figure_line.name.full_text() == "Bandas DFT × Wannier90"
    window.params.figure_line.next.click()
    settle(qtbot, window, view, "w90_dos")
    assert window.params.session is view.session
    assert window.params.figure_line.name.full_text() == "DOS do BoltzWann"
    window.params.set_param("emin", -2.5)
    window.plot_settings.flush_now()
    assert (read_plot_file(folder, "w90_dos")[0] or {})["emin"] == -2.5
    assert read_plot_file(folder, "w90_bands")[0] is None


# -- R5: "Exportar todas" -------------------------------------------------------------------------
def test_export_all_saves_the_generated_ones_and_says_how_many_are_missing(
    qtbot, window_factory, demo_project, proj, monkeypatch, questions
):
    kinds = ["w90_bands", "w90_dos", "w90_seebeck", "w90_sigma", "w90_pf"]
    window = ask_for(monkeypatch, window_factory, demo_project, proj, kinds)
    folder = proj / "7_w90"
    view = generate(qtbot, window, folder)
    window._actions["plot.export_all"].trigger()
    qtbot.waitUntil(lambda: not window.plot_workflow.exporting, timeout=WAIT_MS)
    assert len(list((folder / "plots").glob("*.png"))) == 5 and questions == []
    summary = "Exportadas 5 figuras em 7_w90/plots/. 14 ainda não geradas."
    qtbot.waitUntil(lambda: summary in told_texts(window), timeout=WAIT_MS)
    view.export_all.click()
    qtbot.waitUntil(lambda: not window.plot_workflow.exporting, timeout=WAIT_MS)
    assert len(questions) == 1 and len(questions[0]) >= 5


# -- the rest of the window -----------------------------------------------------------------------
def test_grids_see_the_figures_not_on_show(qtbot, window, proj):
    generate(qtbot, window, proj / "7_w90")
    assert sorted(s.kind for s in open_sessions(window.workspace)) == sorted(FIGURES)
