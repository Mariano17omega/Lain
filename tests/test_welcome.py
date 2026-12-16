"""Spec 131 R2, R3: the "Primeiros passos" window. The cluster is never reached: its probe is
patched (``home``) and the hosts are ``.example``."""

from pathlib import Path

import pytest
from PyQt6.QtWidgets import QMessageBox

from qe_studio.core.config import LoadedConfig, load_config, parse_config
from qe_studio.core.config_template import template_text, with_local_root
from qe_studio.core.sync import monitor
from qe_studio.ui.shell import first_run as first_run_module
from qe_studio.ui.shell.welcome_controller import HIDE_KEY, PLOTTED_KEY
from test_first_run import created_config, home  # noqa: F401 (fixture)

CLUSTER = {"host": "cluster.example.org", "user": "usuario"}


def cluster_config(root: Path) -> LoadedConfig:
    data = {"paths": {"local_root": str(root), "remote_root": "/scratch/x"}, "cluster": CLUSTER}
    return LoadedConfig(parse_config(data), None)


def done(window) -> list[bool]:
    return [step.done for step in window.welcome.steps()]


def card(window, number: int):
    return window.welcome.dialog.cards[number - 1]


@pytest.fixture
def reachable(monkeypatch):
    """The probe's answer, changeable by the test; nothing goes to the network."""
    answer = {"value": True}
    monkeypatch.setattr(monitor, "probe", lambda *_a, **_k: answer["value"])
    return answer


def test_a_valid_root_without_a_cluster(main_window, demo_project):
    window = main_window
    window.welcome.show()
    assert done(window) == [True, False, False]
    assert card(window, 1).text.text() == f"Lida do config.yaml: {demo_project}."
    assert list(card(window, 1).buttons) == ["config.yaml"]
    assert not card(window, 2).buttons["Testar conexão"].isEnabled()
    assert window.activity.welcome_button.isChecked()
    window.welcome.dialog.start.click()
    assert window.welcome.dialog is None
    assert not window.activity.welcome_button.isChecked()


def test_the_connection_test_marks_the_cluster_step(qtbot, window_factory, demo_project, reachable):
    reachable["value"] = False
    window = window_factory(loaded=cluster_config(demo_project))
    window.welcome.show()
    button = card(window, 2).buttons["Testar conexão"]
    assert button.isEnabled()
    qtbot.waitUntil(lambda: window.monitor.state == "offline")
    assert not done(window)[1]
    reachable["value"] = True
    button.click()
    qtbot.waitUntil(lambda: card(window, 2).mark.state == "done")
    window.monitor.set_syncing(True)  # a sync says nothing new about the connection
    assert done(window)[1]
    window.monitor.set_syncing(False)


def test_creating_the_config_turns_the_first_step_done_in_the_open_window(
    window_factory,
    home,  # noqa: F811
    monkeypatch,
):
    window = window_factory(loaded=load_config(None))
    (home / "qe_simulations").mkdir()  # the template's local_root
    window.welcome.show()
    dialog = window.welcome.dialog
    assert done(window)[0] is False
    assert list(card(window, 1).buttons) == ["Criar config…", "Escolher pasta…"]
    monkeypatch.setattr(first_run_module, "ask_create_config", lambda parent, path: True)
    monkeypatch.setattr(window.item_actions, "open_default", lambda path: None)
    window.first_run._open_external = lambda path: None
    card(window, 1).buttons["Criar config…"].click()
    assert created_config().is_file()
    window.reload_config()
    assert window.welcome.dialog is dialog
    assert card(window, 1).mark.state == "done"


def test_a_missing_root_offers_what_the_first_run_screen_does(
    window_factory,
    home,  # noqa: F811
    tmp_path,
    demo_project,
    monkeypatch,
):
    config = tmp_path / "mine.yaml"
    config.write_text(with_local_root(template_text(), tmp_path / "gone"), encoding="utf-8")
    window = window_factory(loaded=load_config(config))
    window.welcome.show()
    assert list(card(window, 1).buttons) == ["Abrir config", "Escolher pasta…"]
    monkeypatch.setattr(first_run_module, "choose_folder", lambda parent: demo_project)
    card(window, 1).buttons["Escolher pasta…"].click()
    assert card(window, 1).text.text() == f"Pasta temporária desta sessão: {demo_project}."
    assert done(window)[0]


def test_a_plot_marks_the_third_step_for_good(qtbot, window_factory, demo_project):
    window = window_factory()
    window.welcome.show()
    window.explorer.select_path(demo_project / "03_bands")
    with qtbot.waitSignal(window.plot_ready, timeout=20000):
        window.generate_plot()
    assert card(window, 3).mark.state == "done"
    window.close()
    assert window_factory().welcome.plot_done


def test_mostrar_closes_and_focuses_the_tree(qtbot, main_window):
    window = main_window
    window.welcome.show()
    card(window, 3).buttons["Mostrar"].click()
    assert window.welcome.dialog is None
    qtbot.waitUntil(lambda: window.explorer.isAncestorOf(window.focusWidget()))


def test_atalhos_opens_the_shortcuts(main_window):
    main_window.welcome.show()
    main_window.welcome.dialog.shortcuts.click()
    assert main_window.help.dialog is not None


def test_do_not_show_again_is_remembered_and_the_menu_still_opens_it(window_factory):
    window = window_factory()
    window.welcome.show_at_startup()
    window.welcome.dialog.hide_box.setChecked(True)
    assert window.settings.value(HIDE_KEY, False, type=bool)
    window.close()
    restarted = window_factory()
    restarted.welcome.show_at_startup()
    assert restarted.welcome.dialog is None
    restarted._actions["help.welcome"].trigger()
    assert restarted.welcome.dialog is not None
    assert restarted.welcome.dialog.hide_box.isChecked()


def test_the_activity_bar_button_opens_one_window(main_window):
    main_window.activity.welcome_button.click()
    dialog = main_window.welcome.dialog
    assert dialog is not None
    main_window.activity.welcome_button.click()
    assert main_window.welcome.dialog is dialog
    assert main_window.activity.welcome_button.isChecked()


@pytest.mark.parametrize(("answer", "opens"), [(True, False), (False, True)])
def test_at_startup_the_first_answer_of_the_cluster_decides(
    qtbot, window_factory, demo_project, reachable, answer, opens
):
    reachable["value"] = answer
    window = window_factory(loaded=cluster_config(demo_project))
    window.settings.setValue(PLOTTED_KEY, True)
    window.welcome.show_at_startup()
    assert window.welcome.dialog is None  # nothing is said yet
    qtbot.waitUntil(lambda: window.monitor.state != "unknown")
    assert (window.welcome.dialog is not None) is opens


def test_at_startup_a_step_to_do_opens_it_at_once(main_window):
    main_window.welcome.show_at_startup()
    assert main_window.welcome.dialog is not None


def test_closing_the_window_closes_it(main_window, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *_a: pytest.fail("no question"))
    main_window.welcome.show()
    main_window.close()
    assert main_window.welcome.dialog is None
