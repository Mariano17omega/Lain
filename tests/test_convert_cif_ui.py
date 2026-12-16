"""Spec 145 R1 to R3: "Converter CIF para input do pw.x…", its window."""

from pathlib import Path

import pytest
from PyQt6.QtCore import Qt

from cif_helpers import ALTERNATIVE, DISORDERED, write
from grid_helpers import names, select_names, show_folder
from qe_studio.ui.dialogs.convert import CifDialog, base, cif


@pytest.fixture
def cifs(demo_project) -> Path:
    """A folder of CIFs, made before the window starts."""
    folder = demo_project / "05_cifs"
    folder.mkdir()
    write(folder, DISORDERED, "clay.cif")
    write(folder, ALTERNATIVE, "split.cif")
    return folder


@pytest.fixture
def window(qtbot, cifs, main_window):
    show_folder(qtbot, main_window, cifs)
    main_window.service.detect_now(cifs)
    return main_window


def open_on(qtbot, window, name: str) -> CifDialog:
    """The window, opened with ``name`` selected and its first preview shown."""
    select_names(window.files, name)
    with qtbot.waitSignal(window.convert.converted, timeout=10_000):
        window._actions["convert.cif"].trigger()
    dialog = window.convert.dialogs["cif"]
    assert isinstance(dialog, CifDialog)
    return dialog


def click_save(qtbot, window, dialog) -> Path:
    with qtbot.waitSignal(window.convert.saved, timeout=10_000) as blocker:
        qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)
    return blocker.args[0]


def test_the_selected_cif_with_its_warnings_above_the_preview(qtbot, window, cifs):
    dialog = open_on(qtbot, window, "clay.cif")
    assert dialog.file_label.text() == "clay.cif"
    assert dict(dialog.facts.facts)["Átomos na célula do CIF"] == "26"
    assert dict(dialog.report.facts)["Átomos no input"] == "26"
    assert "Al 0.66 / Mg 0.34 → Al" in dialog.notes.text()
    assert dialog.notes.parentWidget() is dialog.code.parentWidget()
    layout = dialog.code.parentWidget().layout()
    assert layout.indexOf(dialog.notes) < layout.indexOf(dialog.code)
    assert "ecutwfc = ???" in dialog.code.toPlainText()
    assert dialog.target.text() == "Cria clay.in" and dialog.save_button.isEnabled()


def test_the_primitive_cell_box(qtbot, window):
    dialog = open_on(qtbot, window, "clay.cif")
    assert not dialog.primitive.isChecked()
    with qtbot.waitSignal(window.convert.converted, timeout=10_000):
        dialog.primitive.click()
    assert dict(dialog.report.facts)["Átomos no input"] == "13"
    assert "nat = 13" in dialog.code.toPlainText()


def test_saving_writes_beside_the_cif(qtbot, window, cifs):
    dialog = open_on(qtbot, window, "clay.cif")
    assert click_save(qtbot, window, dialog) == cifs / "clay.in"
    qtbot.waitUntil(lambda: "clay.in" in names(window.files), timeout=10_000)
    toast = window.toast.current
    assert toast is not None
    assert toast.text == "clay.in criado. Preencha os campos marcados com ???."
    qtbot.waitUntil(lambda: dialog.target.text() == "Cria clay_2.in", timeout=10_000)
    qtbot.waitUntil(dialog.save_button.isEnabled, timeout=10_000)
    assert click_save(qtbot, window, dialog) == cifs / "clay_2.in"


def test_a_cif_that_cannot_be_converted_keeps_save_off(qtbot, window):
    select_names(window.files, "split.cif")
    window._actions["convert.cif"].trigger()
    dialog = window.convert.dialogs["cif"]
    qtbot.waitUntil(lambda: dialog.source is not None, timeout=10_000)
    assert "posições alternativas" in dialog.problem.text()
    assert not dialog.save_button.isEnabled() and not dialog.options.isEnabled()
    assert dialog.code.toPlainText() == ""


def test_without_a_cif_the_window_waits_for_one(qtbot, window, cifs, monkeypatch):
    window.files.view.selectionModel().clearSelection()
    window._actions["convert.cif"].trigger()
    dialog = window.convert.dialogs["cif"]
    assert dialog.status.text() == cif.CHOOSE_CIF != base.CHOOSE_FILE
    assert not dialog.save_button.isEnabled()

    monkeypatch.setattr(cif, "choose_cif", lambda parent, start: cifs / "clay.cif")
    with qtbot.waitSignal(window.convert.converted, timeout=10_000):
        dialog.choose_button.click()
    assert dialog.save_button.isEnabled()
