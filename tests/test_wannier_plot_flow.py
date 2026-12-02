"""What "Gerar gráfico" does on a Wannier90 folder (spec 114 R3, R4), in the window: the figures
open all at once, with the other folders read from ``fingerprint.md`` or asked for once (the choice
kept in ``.lain/``, never in the fingerprint), without κ_L and ZT total when thermo_pw is left out,
or only those "Quais gráficos?" returns with ``plot.ask_figures``.

The dialogs are replaced where ``figure_set`` imports them; the tree is the fixtures' slab inside the
window's root (``wannier_helpers``). Its ``boltz_2d_dir = z`` makes the dialog ask for the 2D layer's
thermo_pw folder too (spec 123 R1).
"""

from __future__ import annotations

import pytest
from PyQt6.QtWidgets import QMessageBox, QPushButton

from qe_studio.core.calculations import module_for
from qe_studio.core.config import LoadedConfig, parse_config
from qe_studio.core.qe.wannier90.sources import Sources
from qe_studio.ui.dialogs.wannier_sources import SourcesAnswer
from qe_studio.ui.widgets.plot.plot_view import PlotView

from wannier_helpers import FINGERPRINT, decline_layer, wannier_project, write_fingerprint

FIGURES = module_for("wannier90").figures
WAIT_MS = 30_000


@pytest.fixture
def proj(demo_project):
    return wannier_project(demo_project)


@pytest.fixture
def asked(monkeypatch):
    """The plans the sources dialog was opened with; it answers ``asked.answer`` (None: Cancelar)."""

    class Asked(list):
        answer: SourcesAnswer | None = None

    calls = Asked()

    def ask(parent, plan):
        calls.append(plan)
        return calls.answer

    monkeypatch.setattr("qe_studio.ui.plot.figure_set.ask_wannier_sources", ask)
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))
    return calls


def figures_open(window) -> list[str]:
    views = (w for __, w in window.workspace.items() if isinstance(w, PlotView))
    return sorted(view.session.kind for view in views if view.session.kind in FIGURES)


def generate(qtbot, window, folder, count: int) -> None:
    window.generate_plot_for(folder, auto_export=False)
    qtbot.waitUntil(lambda: len(figures_open(window)) == count, timeout=WAIT_MS)


def test_with_a_complete_fingerprint_the_eleven_figures_open_without_a_dialog(
    qtbot, main_window, proj, asked
):
    write_fingerprint(proj / "7_w90")
    decline_layer(main_window.memory, proj / "7_w90")
    generate(qtbot, main_window, proj / "7_w90", 11)
    assert asked == [] and figures_open(main_window) == sorted(FIGURES)
    session = main_window.current_plot().session
    assert session.result.sources["bands"] == proj / "5_bands"
    assert not (proj / "7_w90" / "plots").exists()  # no export asked


def test_on_a_2d_slab_a_complete_fingerprint_asks_only_for_the_layer(
    qtbot, main_window, proj, asked
):
    folder = proj / "7_w90"
    write_fingerprint(folder)
    found = {"bands": proj / "5_bands", "pdos": proj / "3_pdos", "thermo_pw": proj / "thermo"}
    asked.answer = SourcesAnswer(Sources.from_mapping(found), {}, frozenset({"thermo_layer"}))
    generate(qtbot, main_window, folder, 11)
    assert len(asked) == 1 and asked[0].asking == ("thermo_layer",)
    assert main_window.memory.declined_sources(folder) == {"thermo_layer"}
    for key, __ in main_window.workspace.items():
        main_window.workspace.close_key(key)
    generate(qtbot, main_window, folder, 11)
    assert len(asked) == 1  # left empty: not asked again


def test_without_a_fingerprint_the_dialog_asks_once_and_the_choice_is_kept(
    qtbot, main_window, proj, asked
):
    folder = proj / "7_w90"
    chosen = {"bands": proj / "5_bands", "pdos": proj / "3_pdos", "thermo_pw": proj / "thermo"}
    asked.answer = SourcesAnswer(Sources.from_mapping(chosen), chosen, frozenset({"thermo_layer"}))
    generate(qtbot, main_window, folder, 11)
    asking = ("bands", "pdos", "thermo_pw", "thermo_layer", "bulk_scf")
    assert len(asked) == 1 and asked[0].asking == asking
    assert main_window.memory.sources(folder) == chosen
    assert not (folder / "fingerprint.md").exists()  # the user's file is never written
    for key, __ in main_window.workspace.items():
        main_window.workspace.close_key(key)
    generate(qtbot, main_window, folder, 11)
    assert len(asked) == 1  # the second time nothing is asked


def test_thermo_pw_left_empty_opens_nine_figures_and_is_not_asked_again(
    qtbot, main_window, proj, asked
):
    folder = proj / "7_w90"
    chosen = {"bands": proj / "5_bands", "pdos": proj / "3_pdos"}
    declined = frozenset({"thermo_pw", "bulk_scf", "thermo_layer"})
    asked.answer = SourcesAnswer(Sources.from_mapping(chosen), chosen, declined)
    generate(qtbot, main_window, folder, 9)
    assert "w90_kappa_l" not in figures_open(main_window)
    assert "w90_zt" not in figures_open(main_window)
    message = "Sem a pasta do thermo_pw: κ_L (Slack) e ZT total não foram gerados"
    qtbot.waitUntil(lambda: main_window.status.message.text() == message, timeout=WAIT_MS)
    assert main_window.memory.declined_sources(folder) == declined
    generate(qtbot, main_window, folder, 9)
    assert len(asked) == 1


def test_cancel_opens_nothing(qtbot, main_window, proj, asked):
    main_window.generate_plot_for(proj / "7_w90", auto_export=False)
    qtbot.waitUntil(lambda: len(asked) == 1, timeout=WAIT_MS)
    qtbot.wait(300)
    assert figures_open(main_window) == [] and main_window.memory.sources(proj / "7_w90") == {}


def test_the_panel_button_asks_again_and_adds_kappa_l_and_zt(qtbot, main_window, proj, asked):
    folder = proj / "7_w90"
    write_fingerprint(folder, FINGERPRINT.replace("proj/thermo", "proj/gone"))
    kept = {"bands": proj / "5_bands", "pdos": proj / "3_pdos"}  # the fingerprint's rows
    asked.answer = SourcesAnswer(
        Sources.from_mapping(kept), {}, frozenset({"thermo_pw", "bulk_scf", "thermo_layer"})
    )
    generate(qtbot, main_window, folder, 9)
    session = main_window.current_plot().session
    assert session.result.sources == {"bands": proj / "5_bands", "pdos": proj / "3_pdos"}
    chosen = {"thermo_pw": proj / "thermo"}
    sources = Sources.from_mapping({**session.result.sources, **chosen})
    asked.answer = SourcesAnswer(sources, chosen, frozenset())
    (button,) = [
        b
        for b in main_window.params.body.findChildren(QPushButton)
        if b.text() == "Pastas do Wannier90…"
    ]
    button.click()
    qtbot.waitUntil(lambda: len(figures_open(main_window)) == 11, timeout=WAIT_MS)
    assert len(asked) == 2 and asked[1].asking == ()  # the dialog even with nothing missing
    assert main_window.memory.sources(folder) == chosen
    session = main_window.current_plot().session
    assert session.result.sources["thermo_pw"] == proj / "thermo"


def test_ask_figures_opens_only_the_checked_ones_and_remembers(
    qtbot, window_factory, demo_project, proj, asked, monkeypatch
):
    config = parse_config(
        {"paths": {"local_root": str(demo_project)}, "plot": {"ask_figures": True}}
    )
    window = window_factory(loaded=LoadedConfig(config, None))
    write_fingerprint(proj / "7_w90")
    decline_layer(window.memory, proj / "7_w90")
    offered = []

    def ask(parent, figures, checked):
        offered.append(([kind for kind, __, reason in figures if not reason], list(checked)))
        return ["w90_bands", "w90_sigma"]

    monkeypatch.setattr("qe_studio.ui.plot.figure_set.ask_figures", ask)
    generate(qtbot, window, proj / "7_w90", 2)
    assert figures_open(window) == ["w90_bands", "w90_sigma"]
    assert offered[0] == (list(FIGURES), list(FIGURES))  # every one checked the first time
    for key, __ in window.workspace.items():
        window.workspace.close_key(key)
    generate(qtbot, window, proj / "7_w90", 2)
    assert offered[1][1] == ["w90_bands", "w90_sigma"]  # the last choice
