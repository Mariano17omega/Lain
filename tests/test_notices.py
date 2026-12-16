"""Spec 130: no status bar; its messages are toasts and what runs is a busy toast above them."""

import threading

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMessageBox, QStatusBar

from qe_studio.core.plotting.plot_file import plot_file_path
from qe_studio.ui.files import detection_service
from qe_studio.ui.widgets.shell.busy_toast import GAP
from qe_studio.ui.widgets.toast import INFO_MS, TOAST_MS
from toast_helpers import busy_shown, busy_text, clear_told, told, told_level, told_texts


@pytest.fixture
def no_dialogs(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("a dialog was opened")

    monkeypatch.setattr(QMessageBox, "warning", staticmethod(blocked))
    monkeypatch.setattr("qe_studio.ui.plot.plot_workflow.ask_mapping", blocked)


# -- R1 ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("theme", ["dark", "light"])
def test_the_window_has_no_status_bar(main_window, theme):
    main_window.theme.set_mode(theme)
    main_window.show()
    assert main_window.findChildren(QStatusBar) == []
    central = main_window.centralWidget()
    assert central is not None and central.geometry().bottom() == main_window.height() - 1


# -- R2 ---------------------------------------------------------------------------------------------
def test_f5_says_updated_in_an_information_toast(main_window):
    main_window.refresh()
    assert told(main_window) == "Atualizado." and told_level(main_window) == "info"
    assert main_window.toast.countdown_animation.duration() == INFO_MS


def test_a_failed_sync_message_is_an_error_toast(main_window):
    main_window.sync.message.emit("A sincronização falhou.", "error", 0)
    assert told(main_window) == "A sincronização falhou." and told_level(main_window) == "error"
    assert main_window.toast.countdown_animation.duration() == TOAST_MS


def test_a_warning_of_generate_plot_is_a_warning_toast(
    qtbot, main_window, demo_project, no_dialogs
):
    folder = demo_project / "03_bands"
    path = plot_file_path(folder, "bands")
    path.parent.mkdir()
    path.write_text("lain_plot: 1\nkind: bands\nparams: [broken")
    with qtbot.waitSignal(main_window.plot_ready, timeout=10_000):
        main_window.generate_plot_for(folder, auto_export=False)
    assert "bands.plot inválido; usando ajustes padrão." in told_texts(main_window)
    notice = next(n for n in main_window.toast.pending() if n.text.startswith("bands.plot"))
    assert notice.level == "warning"


def test_the_same_message_twice_shows_once(main_window):
    main_window.refresh()
    main_window.refresh()
    assert told_texts(main_window) == ["Atualizado."]


def test_an_empty_message_shows_nothing(main_window):
    clear_told(main_window)
    main_window.workspace.message.emit("", "info", 0)
    assert told_texts(main_window) == [] and main_window.toast.isHidden()


def test_every_message_signal_reaches_a_toast(main_window):
    """No message the bar showed is lost: each source the window wires ends in a toast."""
    window = main_window
    sources = {
        "item_actions": window.item_actions,
        "workspace": window.workspace,
        "plot_workflow": window.plot_workflow,
        "navigation": window.navigation,
        "help": window.help,
        "first_run": window.first_run,
        "service": window.service,
        "focus_areas": window.focus_areas,
        "sync": window.sync,
        "remote": window.remote,
        "project": window.project,
    }
    for name, source in sources.items():
        clear_told(window)
        source.message.emit(f"mensagem de {name}", "warning", 0)
        assert told(window) == f"mensagem de {name}", name
    tellers = {
        "panel_actions": window.panel_actions.tell,
        "run_history": window.run_history.tell,
        "run_folder": window.run_history.opener._tell,
        "rename": lambda text, level, ms: window.renamer._message(text, ms),
    }
    for name, tell in tellers.items():
        clear_told(window)
        tell(f"mensagem de {name}", "info", 0)
        assert told(window) == f"mensagem de {name}", name


# -- R3 ---------------------------------------------------------------------------------------------
@pytest.fixture
def gated_detection(monkeypatch):
    gate = threading.Event()
    real = detection_service.detect_folder

    def detect(folder, **kwargs):
        gate.wait(5)
        return real(folder, **kwargs)

    monkeypatch.setattr(detection_service, "detect_folder", detect)
    yield gate
    gate.set()


def test_the_busy_toast_runs_with_generate_plot_above_a_notice(
    qtbot, main_window, demo_project, gated_detection, no_dialogs
):
    window = main_window
    window.show()
    clear_told(window)
    assert not busy_shown(window)
    window.generate_plot_for(demo_project / "03_bands", auto_export=False)
    assert busy_shown(window) and busy_text(window) == "Detectando cálculo…"
    busy = window.busy_toast
    corner = busy.geometry().bottom()
    window.toast.tell("um aviso no meio", "warning")  # it does not wait for the busy toast
    toast = window.toast
    assert toast.isVisible() and told(window) == "um aviso no meio"
    assert busy.geometry().bottom() == toast.geometry().top() - GAP - 1 < corner
    assert busy.geometry().right() == toast.geometry().right()

    qtbot.mouseClick(busy, Qt.MouseButton.LeftButton)  # a click does not close it
    assert busy_shown(window)
    with qtbot.waitSignal(window.plot_ready, timeout=10_000):
        gated_detection.set()
    assert not busy_shown(window)


def test_the_busy_toast_comes_down_when_the_notice_goes(qtbot, main_window):
    window = main_window
    window.show()
    window.busy_toast.set_busy("Exportando…")
    corner = window.busy_toast.geometry().bottom()
    window.toast.tell("Atualizado.")
    assert window.busy_toast.geometry().bottom() < corner
    window.toast.clear()
    assert window.busy_toast.geometry().bottom() == corner
    window.busy_toast.set_busy(None)
    assert not busy_shown(window) and busy_text(window) == ""
