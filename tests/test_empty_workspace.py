"""Spec 131 R1: the workspace with nothing open."""

from PyQt6.QtCore import Qt

GENERIC = "Escolha uma pasta de simulação na árvore, ou abra um arquivo da grade."


def select(qtbot, window, folder) -> None:
    window.explorer.select_path(folder)
    qtbot.waitUntil(lambda: window.service.peek_results(folder) is not None, timeout=10000)


def text_of(window) -> str:
    return window.workspace.empty.text.text()


def test_it_names_a_plottable_folder_and_the_card_plots(qtbot, main_window, demo_project):
    window = main_window
    empty = window.workspace.empty
    select(qtbot, window, demo_project / "03_bands")
    qtbot.waitUntil(lambda: "03_bands" in text_of(window))
    assert empty.title.text() == "Nada aberto ainda"
    assert text_of(window) == "Gere o gráfico de <b>03_bands</b> ou abra um arquivo da grade."
    with qtbot.waitSignal(window.plot_ready, timeout=20000):
        qtbot.mouseClick(empty.cards["plot.generate"], Qt.MouseButton.LeftButton)
    assert window.workspace.currentWidget() is window.workspace.tabs


def test_a_folder_without_a_plot_gets_the_generic_line(qtbot, main_window, demo_project):
    window = main_window
    (demo_project / "notas").mkdir()
    select(qtbot, window, demo_project / "notas")
    assert text_of(window) == GENERIC


def test_the_cards_show_the_keys_of_their_actions(main_window):
    cards = main_window.workspace.empty.cards
    assert [(c.name.text(), c.key.text()) for c in cards.values()] == [
        ("Gerar gráfico", "Ctrl+G"),
        ("Ver gráficos", "Ctrl+Shift+G"),
        ("Paleta", "Ctrl+K"),
    ]


def test_the_palette_card_opens_the_palette(main_window, monkeypatch):
    opened = []
    action = main_window._actions["help.palette"]
    action.triggered.connect(lambda *_: opened.append(True))
    monkeypatch.setattr(main_window.command_palette, "open", lambda: None)
    main_window.workspace.empty.cards["help.palette"].click()
    assert opened == [True]


def test_the_cluster_mode_does_not_name_the_local_folder(qtbot, main_window, demo_project):
    window = main_window
    select(qtbot, window, demo_project / "03_bands")
    window.remote.active = True  # no cluster in the tests: only what the mode means here
    window.remote.mode_changed.emit()
    assert text_of(window) == GENERIC
    window.remote.active = False
    window.remote.mode_changed.emit()
    assert "03_bands" in text_of(window)
