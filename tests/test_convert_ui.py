"""Spec 144 R1 to R3: "Converter unidades do input…" and "Converter ibrav = 0…", their windows."""

import shutil
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt

from convert_helpers import ALAT, IBRAV2, ILITE
from grid_helpers import names, select_names, show_folder
from qe_studio.core.qe.input_edit import InputEditor
from qe_studio.ui import shutdown
from qe_studio.ui.dialogs.convert import IbravDialog, UnitsDialog, base
from qe_studio.ui.dialogs.convert.units import NO_CELL

from conftest import FIXTURES


@pytest.fixture
def inputs(demo_project) -> Path:
    """A folder of inputs, made before the window starts."""
    folder = demo_project / "05_inputs"
    folder.mkdir()
    (folder / "alat.in").write_text(ALAT, encoding="utf-8")
    (folder / "si.in").write_text(IBRAV2, encoding="utf-8")
    shutil.copy(FIXTURES / ILITE, folder / "ilite.in")
    shutil.copy(FIXTURES / "al_bands/al.scf.out", folder / "scf.out")
    return folder


@pytest.fixture
def window(qtbot, inputs, main_window):
    show_folder(qtbot, main_window, inputs)
    main_window.service.detect_now(inputs)
    return main_window


def open_on(qtbot, window, action: str, name: str):
    """The window of ``action``, opened with ``name`` selected and its first preview shown."""
    select_names(window.files, name)
    with qtbot.waitSignal(window.convert.converted, timeout=10_000):
        window._actions[action].trigger()
    (dialog,) = window.convert.dialogs.values()
    return dialog


def choose(qtbot, window, combo, text: str) -> None:
    """The user's choice in a combo: ``activated``, which a program's change does not emit."""
    with qtbot.waitSignal(window.convert.converted, timeout=10_000):
        combo.setCurrentIndex(combo.findText(text))
        combo.activated.emit(combo.currentIndex())


def click_save(qtbot, window, dialog) -> Path:
    with qtbot.waitSignal(window.convert.saved, timeout=10_000) as blocker:
        qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)
    return blocker.args[0]


# -- the menu ---------------------------------------------------------------------------------------
def test_the_items_come_after_the_3d_view(main_window):
    ids = list(main_window._actions)
    at = ids.index("view3d.open")
    assert ids[at + 1 : at + 4] == ["convert.units", "convert.ibrav", "convert.cif"]
    assert [main_window._actions[i].text() for i in ids[at + 1 : at + 4]] == [
        "Converter unidades do input…",
        "Converter ibrav = 0…",
        "Converter CIF para input do pw.x…",
    ]


def test_without_a_selection_the_window_waits_for_a_file(qtbot, window, inputs, monkeypatch):
    window.files.view.selectionModel().clearSelection()
    window._actions["convert.units"].trigger()
    dialog = window.convert.dialogs["units"]
    assert isinstance(dialog, UnitsDialog)
    assert dialog.status.text() == base.CHOOSE_FILE and not dialog.save_button.isEnabled()
    assert not dialog.options.isEnabled()

    monkeypatch.setattr(base, "choose_input", lambda parent, start: None)
    dialog.choose_button.click()
    assert dialog.source is None
    monkeypatch.setattr(base, "choose_input", lambda parent, start: inputs / "alat.in")
    with qtbot.waitSignal(window.convert.converted, timeout=10_000):
        dialog.choose_button.click()
    assert dialog.file_label.text() == "alat.in" and dialog.options.isEnabled()


# -- units (R2) -------------------------------------------------------------------------------------
def test_units_are_chosen_previewed_and_saved(qtbot, window, inputs):
    original = (inputs / "alat.in").read_bytes()
    dialog = open_on(qtbot, window, "convert.units", "alat.in")
    assert dialog.facts.facts == (
        ("ibrav", "0"),
        ("Unidade da célula", "alat"),
        ("Unidade das posições", "alat"),
        ("Átomos", "2"),
    )
    assert (dialog.cell.currentText(), dialog.positions.currentText()) == ("alat", "alat")
    assert not dialog.save_button.isEnabled() and dialog.save_button.toolTip() == base.NO_CHANGE

    choose(qtbot, window, dialog.cell, "angstrom")
    choose(qtbot, window, dialog.positions, "crystal")
    assert "celldm(1) removido" in dialog.notes.text()
    assert dialog.target.text() == "Cria alat-units.in"
    lines = dialog.code.toPlainText().splitlines()
    painted = [lines[row] for row in dialog.code.changed_rows()]
    assert "CELL_PARAMETERS angstrom" in painted and "K_POINTS tpiba" not in painted

    written = click_save(qtbot, window, dialog)
    assert written == inputs / "alat-units.in"
    assert written.read_text(encoding="utf-8") == dialog.code.toPlainText()
    assert (inputs / "alat.in").read_bytes() == original
    toast = window.toast.current
    assert toast is not None and toast.text == "alat-units.in criado"
    qtbot.waitUntil(lambda: "alat-units.in" in names(window.files), timeout=5000)

    qtbot.waitUntil(lambda: dialog.target.text() == "Cria alat-units_2.in", timeout=5000)
    assert click_save(qtbot, window, dialog) == inputs / "alat-units_2.in"


def test_with_an_ibrav_the_cell_is_not_offered(qtbot, window):
    dialog = open_on(qtbot, window, "convert.units", "si.in")
    assert not dialog.cell.isEnabled() and dialog.cell.currentIndex() == -1
    assert dialog.cell_note.text() == NO_CELL and dialog.cell_note.isVisibleTo(dialog)
    choose(qtbot, window, dialog.positions, "crystal")
    assert dialog.save_button.isEnabled()
    window.convert.load(dialog, dialog.source.path.with_name("alat.in"))
    qtbot.waitUntil(lambda: dialog.preview is not None, timeout=5000)
    assert dialog.cell.isEnabled() and not dialog.cell_note.isVisibleTo(dialog)
    assert dialog.positions.currentText() == "alat"  # the options start again at the new file


def test_save_is_off_while_a_preview_is_under_way(qtbot, window):
    dialog = open_on(qtbot, window, "convert.units", "alat.in")
    choose(qtbot, window, dialog.positions, "crystal")
    assert dialog.save_button.isEnabled()
    with qtbot.waitSignal(window.convert.converted, timeout=10_000):
        dialog.positions.setCurrentIndex(dialog.positions.findText("bohr"))
        dialog.positions.activated.emit(0)
        assert not dialog.save_button.isEnabled() and dialog.status.text() == base.CONVERTING
    assert dialog.save_button.isEnabled()


def test_another_kind_of_file_is_refused(qtbot, window, inputs):
    dialog = open_on(qtbot, window, "convert.units", "alat.in")
    window.convert.load(dialog, inputs / "scf.out")
    qtbot.waitUntil(lambda: dialog.source is not None, timeout=5000)
    assert dialog.problem.text() == "Este arquivo não é um input do pw.x."
    assert dialog.problem.isVisibleTo(dialog) and not dialog.options.isEnabled()
    assert not dialog.save_button.isEnabled() and dialog.facts.facts == ()


def test_a_file_that_is_gone_says_so(qtbot, window, inputs):
    dialog = open_on(qtbot, window, "convert.units", "alat.in")
    with qtbot.waitSignal(window.convert.failed, timeout=10_000):
        window.convert.load(dialog, inputs / "nada.in")
    assert dialog.problem.text().startswith("Não foi possível ler o arquivo:")
    assert not dialog.save_button.isEnabled()


def test_a_source_changed_on_the_disk_is_not_written(qtbot, window, inputs):
    dialog = open_on(qtbot, window, "convert.units", "alat.in")
    choose(qtbot, window, dialog.cell, "bohr")
    (inputs / "alat.in").write_text(ALAT + "\n", encoding="utf-8")
    with qtbot.waitSignal(window.convert.failed, timeout=10_000):
        dialog.save_button.click()
    assert dialog.problem.text() == "alat.in mudou no disco depois de lido: escolha-o de novo"
    assert not (inputs / "alat-units.in").exists()


# -- ibrav = 0 (R3) ---------------------------------------------------------------------------------
def test_the_ilite_becomes_its_primitive_cell(qtbot, window, inputs):
    dialog = open_on(qtbot, window, "convert.ibrav", "ilite.in")
    assert isinstance(dialog, IbravDialog) and dialog.symprec.text() == "0.001"
    report = dict(dialog.report.facts)
    assert report["Rede (ibrav)"].startswith("-13") and report["Átomos"].startswith("38 → 19")
    assert "ibrav = 0 convertido para ibrav = -13" in dialog.notes.text()
    written = click_save(qtbot, window, dialog)
    assert written == inputs / "ilite-ibrav.in"
    editor = InputEditor.from_text(written.read_text(encoding="utf-8"))
    assert editor.get("system", "nat") == "19"


def test_the_tolerance_typed_is_checked_and_takes_a_comma(qtbot, window):
    dialog = open_on(qtbot, window, "convert.ibrav", "ilite.in")

    def type_tolerance(text: str) -> None:
        dialog.symprec.selectAll()
        with qtbot.waitSignal(window.convert.converted, timeout=10_000):
            qtbot.keyClicks(dialog.symprec, text)
            assert not dialog.save_button.isEnabled()

    type_tolerance("0,01")
    assert "symprec 0.01 Å" in dict(dialog.report.facts)["Grupo espacial"]
    for text in ("0.5", "0", "abc"):
        type_tolerance(text)
        assert dialog.problem.text().startswith("A tolerância de simetria deve ser maior que 0")
        assert not dialog.save_button.isEnabled() and dialog.report.facts == ()


def test_an_input_with_an_ibrav_says_why_it_is_not_converted(qtbot, window):
    dialog = open_on(qtbot, window, "convert.ibrav", "si.in")
    assert dialog.problem.text() == "O input já usa ibrav = 2"
    assert not dialog.save_button.isEnabled()


# -- windows ----------------------------------------------------------------------------------------
def test_one_window_per_tool(qtbot, window):
    units = open_on(qtbot, window, "convert.units", "alat.in")
    window._actions["convert.units"].trigger()
    assert window.convert.dialogs == {"units": units}
    with qtbot.waitSignal(window.convert.converted, timeout=10_000):
        window._actions["convert.ibrav"].trigger()
    assert sorted(window.convert.dialogs) == ["ibrav", "units"]
    with qtbot.waitSignal(units.destroyed, timeout=5000):
        units.close()
    assert list(window.convert.dialogs) == ["ibrav"]


def test_closing_the_main_window_closes_them_and_waits_for_the_file(qtbot, window, inputs):
    dialog = open_on(qtbot, window, "convert.units", "alat.in")
    choose(qtbot, window, dialog.cell, "bohr")
    assert "conversões" in [step.name for step in shutdown.steps_for(window)]
    dialog.save_button.click()
    with qtbot.waitSignal(dialog.destroyed, timeout=5000):
        window.close()
    assert window.convert.dialogs == {}
    assert (inputs / "alat-units.in").is_file()
