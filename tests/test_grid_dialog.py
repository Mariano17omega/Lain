"""Spec 23 R3–R4 and spec 136: the "Grids" window."""

import shutil

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMessageBox

from figure_tab_helpers import WAIT_MS
from plot_grid_helpers import settled as drawn
from qe_studio.core.plotting.grid import GridCell, GridSpec, PlotRef
from test_gallery_ui import card_of, generate, seed_demo, show_gallery


def open_dialog(qtbot, window):
    window.activity.grids.click()
    dialog = window.grids.dialog
    assert dialog is not None
    qtbot.waitExposed(dialog)
    return dialog


def wait_for_figure(qtbot, dialog, folder, kind):
    qtbot.waitUntil(lambda: (folder, kind) in dialog.picker.thumbs, timeout=WAIT_MS)
    return dialog.picker.thumbs[(folder, kind)]


def click(qtbot, widget):
    qtbot.mouseClick(widget, Qt.MouseButton.LeftButton)


def content(dialog, row, col):
    return dialog.board.buttons[(row, col)].content


@pytest.fixture
def answers(monkeypatch):
    """The Grids' own questions: what each one answers, and what was asked."""

    class Answers:
        reply = False
        asked: list[str] = []

    Answers.asked = []

    def ask(_parent, title, _text, _accept):
        Answers.asked.append(title)
        return Answers.reply

    monkeypatch.setattr("qe_studio.ui.dialogs.grid_dialog.ask_confirm", ask)
    return Answers


def test_a_new_grid_is_empty_and_two_by_two(qtbot, main_window, demo_project):
    dialog = open_dialog(qtbot, main_window)
    assert (dialog.rows.value, dialog.cols.value) == (2, 2)
    assert dialog.letters.isChecked() and dialog.draft.selected == (0, 0)
    assert len(dialog.board.buttons) == 4
    assert all(button.content is None for button in dialog.board.buttons.values())
    assert dialog.board.buttons[(1, 0)].label == "Célula 2,1"
    assert not dialog.generate_button.isEnabled() and not dialog.save_button.isEnabled()
    assert dialog.problem.isHidden() and dialog.cell_row.isHidden()
    assert dialog.saved.names() == []


def test_one_window_at_a_time(qtbot, main_window):
    dialog = open_dialog(qtbot, main_window)
    main_window.grids.open()
    assert main_window.grids.dialog is dialog
    dialog.close()
    qtbot.waitUntil(lambda: main_window.grids.dialog is None, timeout=2000)


def test_a_cell_then_a_thumbnail(qtbot, main_window, demo_project):
    bands = demo_project / "03_bands"
    generate(qtbot, main_window, bands)
    dialog = open_dialog(qtbot, main_window)
    thumb = wait_for_figure(qtbot, dialog, bands, "bands")
    click(qtbot, dialog.board.buttons[(0, 0)])
    click(qtbot, thumb)
    cell = content(dialog, 0, 0)
    assert cell.letter == "a" and cell.png and "03_bands" in cell.name
    assert dialog.draft.cells[(0, 0)].ref == PlotRef(bands, "bands")
    assert dialog.draft.selected == (0, 1)
    assert dialog.hint.text().startswith("Célula selecionada: 1,2 ·")
    assert dialog.generate_button.isEnabled() and dialog.save_button.isEnabled()
    dialog.letters.setChecked(False)
    assert content(dialog, 0, 0).letter == ""


def test_a_filled_cell_has_a_title_and_can_be_emptied(qtbot, main_window, demo_project):
    dialog = open_dialog(qtbot, main_window)
    ref = PlotRef(demo_project / "03_bands", "bands")
    dialog.put(ref)
    dialog.select(0, 0)
    assert not dialog.cell_row.isHidden() and dialog.title.text() == ""
    dialog.title.setText("Bandas do Al")
    assert dialog.spec().cells == [GridCell(0, 0, ref, "Bandas do Al")]
    dialog.select(0, 1)
    assert dialog.cell_row.isHidden()
    dialog.select(0, 0)
    assert dialog.title.text() == "Bandas do Al"
    dialog.remove_button.click()
    assert dialog.spec().cells == [] and content(dialog, 0, 0) is None


def test_shrinking_over_a_figure_asks_first(qtbot, main_window, demo_project, answers):
    dialog = open_dialog(qtbot, main_window)
    ref = PlotRef(demo_project / "03_bands", "bands")
    dialog.select(1, 0)
    dialog.put(ref)
    dialog.rows.less.click()
    assert answers.asked == ["Diminuir a grade"]
    assert (dialog.rows.value, len(dialog.board.buttons)) == (2, 4)  # "Cancelar" keeps it all
    assert dialog.spec().cells == [GridCell(1, 0, ref)]
    answers.reply = True
    dialog.rows.less.click()
    assert (dialog.rows.value, len(dialog.board.buttons)) == (1, 2)
    assert dialog.spec().cells == [] and not dialog.rows.less.isEnabled()
    dialog.rows.more.click()  # nothing to lose: no question
    assert dialog.rows.value == 2 and len(answers.asked) == 2


def test_a_saved_grid_opens_with_a_click(qtbot, main_window, demo_project, answers):
    ref = PlotRef(demo_project / "03_bands", "bands")
    store = main_window.plot_workflow.stores.grids
    store.set_root(demo_project)
    store.save(GridSpec("Al", 1, 2, [GridCell(0, 1, ref, "Direita")]))
    dialog = open_dialog(qtbot, main_window)
    assert dialog.saved.names() == ["Al"]

    def click_saved() -> None:
        item = dialog.saved.item(0)
        qtbot.mouseClick(
            dialog.saved.viewport(),
            Qt.MouseButton.LeftButton,
            pos=dialog.saved.visualItemRect(item).center(),
        )

    click_saved()  # the empty new grid has nothing to lose
    assert not answers.asked
    assert dialog.name.text() == "Al" and (dialog.rows.value, dialog.cols.value) == (1, 2)
    assert not dialog.letters.isChecked() and content(dialog, 0, 1).letter == ""
    dialog.select(0, 1)
    dialog.title.setText("Outra")
    click_saved()
    assert answers.asked == ["Mudanças não salvas"] and dialog.title.text() == "Outra"
    answers.reply = True
    click_saved()
    assert dialog.spec().cells == [GridCell(0, 1, ref, "Direita")]


def test_the_letters_are_saved_with_the_grid(qtbot, main_window, demo_project):
    dialog = open_dialog(qtbot, main_window)
    dialog.name.setText("Al")
    dialog.put(PlotRef(demo_project / "03_bands", "bands"))
    assert dialog.save() and not dialog.draft.dirty
    store = main_window.plot_workflow.stores.grids
    assert store.get("Al").letters
    dialog.letters.setChecked(False)
    assert dialog.draft.dirty and dialog.save()  # its own name: no question
    assert not store.get("Al").letters


def test_saving_over_another_grid_asks(qtbot, main_window, demo_project, monkeypatch):
    store = main_window.plot_workflow.stores.grids
    store.set_root(demo_project)
    store.save(GridSpec("Al", 1, 1, [GridCell(0, 0, PlotRef(demo_project / "01_relax", "relax"))]))
    dialog = open_dialog(qtbot, main_window)
    dialog.name.setText("Al")
    dialog.put(PlotRef(demo_project / "03_bands", "bands"))
    asked = []
    monkeypatch.setattr(
        QMessageBox, "question", lambda *a: asked.append(a[2]) or QMessageBox.StandardButton.No
    )
    assert not dialog.save()
    assert asked and "Substituir" in asked[0]


def test_delete_asks_first(qtbot, main_window, demo_project, monkeypatch):
    dialog = open_dialog(qtbot, main_window)
    store = main_window.plot_workflow.stores.grids
    dialog.name.setText("Al")
    dialog.put(PlotRef(demo_project / "03_bands", "bands"))
    dialog.save()
    answers = [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *a: answers.pop(0))
    dialog.delete_button.click()
    assert store.names() == ["Al"]
    dialog.delete_button.click()
    assert store.names() == [] and not answers
    assert dialog.saved.names() == [] and not dialog.draft.dirty


def test_a_gone_folder_is_marked_in_its_cell(qtbot, main_window, demo_project):
    store = main_window.plot_workflow.stores.grids
    store.set_root(demo_project)
    gone = PlotRef(demo_project / "99_gone", "bands")
    store.save(GridSpec("x", 1, 1, [GridCell(0, 0, gone)]))
    dialog = open_dialog(qtbot, main_window)
    dialog.open_grid("x")
    qtbot.waitUntil(
        lambda: content(dialog, 0, 0).name.endswith("(pasta não encontrada)"), timeout=WAIT_MS
    )


def test_a_selection_in_the_plots_tab_makes_a_grid(qtbot, main_window, demo_project):
    seed_demo(demo_project)
    gallery = show_gallery(qtbot, main_window)
    picks = [("04_pdos", "pdos"), ("01_relax", "relax"), ("03_bands", "bands")]
    for folder, kind in picks:
        card = card_of(main_window, demo_project / folder)
        gallery.open_container(demo_project / folder)
        card.pick_toggled.emit(demo_project / folder, kind)
    gallery.panel.selection.compose.click()
    dialog = main_window.grids.dialog
    assert dialog is not None
    assert (dialog.rows.value, dialog.cols.value) == (2, 2)
    # in the order the tab shows them, not the order they were picked in
    assert [c.ref for c in dialog.spec().cells] == [
        PlotRef(demo_project / "01_relax", "relax"),
        PlotRef(demo_project / "03_bands", "bands"),
        PlotRef(demo_project / "04_pdos", "pdos"),
    ]
    assert [content(dialog, r, c).letter for r, c in ((0, 0), (0, 1), (1, 0))] == ["a", "b", "c"]
    assert dialog.letters.isChecked() and dialog.draft.dirty


def test_a_figure_of_a_closed_folder_goes_into_a_grid(qtbot, main_window, demo_project):
    bands = demo_project / "03_bands"
    generate(qtbot, main_window, bands)
    main_window.workspace.close_all()
    dialog = open_dialog(qtbot, main_window)
    click(qtbot, wait_for_figure(qtbot, dialog, bands, "bands"))
    with qtbot.waitSignal(main_window.plot_ready, timeout=WAIT_MS) as ready:
        dialog.generate_button.click()
    grid = ready.args[0]
    assert grid.dataset.cells[0].session.ref == PlotRef(bands, "bands")
    drawn(qtbot, main_window.workspace.widget_for(grid.key))


def test_a_figure_of_a_folder_uses_its_open_tab(qtbot, main_window, demo_project):
    """A relax tab is of its output file; its thumbnail, of the folder: the unsaved edits hold."""
    folder = demo_project / "01_relax"
    generate(qtbot, main_window, folder)
    session = main_window.current_plot().session
    session.params.font_size = 17
    dialog = open_dialog(qtbot, main_window)
    click(qtbot, wait_for_figure(qtbot, dialog, folder, "relax"))
    with qtbot.waitSignal(main_window.plot_ready, timeout=WAIT_MS) as ready:
        dialog.generate_button.click()
    cell = ready.args[0].dataset.cells[0].session
    assert cell is not session and cell.params.font_size == 17


def test_open_plots_without_a_thumbnail_are_listed_by_name(qtbot, main_window, demo_project):
    bands, pdos = demo_project / "03_bands", demo_project / "04_pdos"
    with qtbot.waitSignal(main_window.plot_ready, timeout=WAIT_MS):
        main_window.plot_workflow.plot_pair(bands, pdos)
    pair = main_window.current_plot().session
    dialog = open_dialog(qtbot, main_window)
    [button] = dialog.picker.open_buttons
    assert button.text().startswith(pair.title)
    button.click()
    assert dialog.spec().cells == [GridCell(0, 0, pair.ref)]


def test_a_renamed_or_removed_folder_leaves_the_figures_list(qtbot, main_window, demo_project):
    bands = demo_project / "03_bands"
    generate(qtbot, main_window, bands)
    main_window.workspace.close_all()
    dialog = open_dialog(qtbot, main_window)
    wait_for_figure(qtbot, dialog, bands, "bands")
    shutil.rmtree(bands)
    dialog.activated.emit()  # the window gets the focus back
    qtbot.waitUntil(lambda: (bands, "bands") not in dialog.picker.thumbs, timeout=WAIT_MS)
    assert "Nenhuma figura gerada" in dialog.picker.notice.text()
