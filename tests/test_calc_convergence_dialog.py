"""Spec 147: the fields of "Teste de convergência" in the "Criar cálculo" window."""

import pytest
from PyQt6 import sip
from PyQt6.QtCore import Qt

from qe_studio.core.calc_create.types.convergence_fields import KPOINTS, MANUAL, PAW, US
from qe_studio.ui.dialogs.calc_create import CalcCreateDialog
from qe_studio.ui.dialogs.calc_create import dialog as dialog_module
from qe_studio.ui.theme.manager import ThemeManager

from calc_dialog_helpers import fill_setup, to_files, tree
from calc_helpers import JOBS

CUTOFF = ("ecut_start", "ecut_stop", "ecut_step", "pseudo", "ecut_factor", "series")


@pytest.fixture
def place(tmp_path):
    folder = tmp_path / "root" / "proj"
    folder.mkdir(parents=True)
    return folder


@pytest.fixture
def dialog(place, monkeypatch):
    monkeypatch.setattr(dialog_module, "ask_discard", lambda parent: True)
    window = CalcCreateDialog(ThemeManager("dark"), place, place, JOBS)
    window.set_mode("padrao")
    window.show()
    yield window
    if not sip.isdeleted(window):
        window.close()


def target(tabs) -> str:
    return tabs.files_view.target.text().rsplit("/", 1)[-1]


def test_the_choice_changes_the_fields_and_the_folder(qtbot, dialog):
    fill_setup(qtbot, dialog, "convergence")
    assert dialog.setup.name_preview.text() == "Será criada em Conv_ecutwfc_Al"
    tabs = to_files(qtbot, dialog, "convergence")
    form = tabs.form_of("vary")
    assert tabs.tabs.currentWidget() is tabs._tab_of["script"]  # the fields are what opens
    assert all(form.shown(key) for key in CUTOFF) and not form.shown("kmeshes")
    assert target(tabs) == "Conv_ecutwfc_Al"

    tabs.widget_of("vary").buttons[KPOINTS].click()
    assert not any(form.shown(key) for key in CUTOFF) and form.shown("kmeshes")
    assert target(tabs) == "Conv_kpoints_Al"
    tabs.widget_of("kmeshes").setPlainText("2 1 1\n3 2 1")
    assert dialog.create_button.isEnabled()
    with qtbot.waitSignal(dialog.create_requested) as blocker:
        dialog.create_button.click()
    assert blocker.args[0].plan.folder_prefix == "Conv_kpoints"


def test_going_back_shows_the_name_of_the_choice(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "convergence")
    tabs.widget_of("vary").buttons[KPOINTS].click()
    dialog.back_button.click()
    preview = dialog.setup.name_preview
    assert preview.text() == "Será criada em Conv_kpoints_Al"
    dialog.continue_button.click()
    assert dialog.tabs is tabs and target(tabs) == "Conv_kpoints_Al"
    dialog.back_button.click()
    dialog.setup.set_type("scf")
    assert preview.text() == "Será criada em SCF_Al"


def test_the_shortcuts_of_the_factor(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "convergence")
    pseudo, form = tabs.widget_of("pseudo"), tabs.form_of("pseudo")
    assert pseudo.buttons[MANUAL].isChecked()
    tabs.widget_of("ecut_factor").setText("6")
    tabs.flush()
    pseudo.buttons[US].click()
    assert not form.shown("ecut_factor")
    assert "ecutrho = 320" in tabs.previews["scf"].toPlainText()
    pseudo.buttons[MANUAL].click()  # what was typed is still there
    assert form.shown("ecut_factor") and "ecutrho = 240" in tabs.previews["scf"].toPlainText()
    assert "INPUT_PW" in pseudo.buttons[PAW].toolTip()
    assert "INPUT_PW" not in pseudo.buttons[US].toolTip()


def test_the_summary_follows_the_numbers(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "convergence")
    series = tabs.widget_of("series")
    assert series.text() == "10 cálculos: 40, 50, 60, …, 130 Ry"
    tabs.widget_of("ecut_stop").setText("60")
    tabs.flush()
    assert series.text() == "3 cálculos: 40, 50, 60 Ry"
    tabs.widget_of("ecut_step").setText("0")
    tabs.flush()
    assert series.text() == "" and not dialog.create_button.isEnabled()
    assert tabs.widget_of("ecut_step").property("invalid")


def test_the_meshes_are_typed_one_per_line(qtbot, dialog, place):
    tabs = to_files(qtbot, dialog, "convergence")
    tabs.widget_of("vary").buttons[KPOINTS].click()
    meshes = tabs.widget_of("kmeshes")
    assert meshes.toPlainText() == "" and meshes.placeholderText() == "2 2 1 0 0 0"
    assert "duas malhas" in dialog.create_reason.text()
    meshes.setFocus()
    qtbot.keyClicks(meshes, "2 1 1")
    qtbot.keyClick(meshes, Qt.Key.Key_Return)
    qtbot.keyClicks(meshes, "4 4")
    assert meshes.property("invalid") and not dialog.create_button.isEnabled()
    assert dialog.create_reason.text().startswith("Linha 2: use n1 n2 n3")
    qtbot.keyClicks(meshes, " 1")
    assert meshes.property("invalid") is False and dialog.create_button.isEnabled()
    qtbot.keyClick(meshes, Qt.Key.Key_Tab)  # leaves the field, never a tab in the text
    assert meshes.toPlainText() == "2 1 1\n4 4 1" and not meshes.hasFocus()
    assert tree(place) == []


def test_the_modes_keep_the_choice(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "convergence")
    tabs.widget_of("vary").buttons[KPOINTS].click()
    tabs.widget_of("kmeshes").setPlainText("2 1 1\n3 2 1")
    dialog.set_mode("avancado")
    assert tabs.widget_of("kmeshes").toPlainText() == "2 1 1\n3 2 1"
    assert dialog.create_button.isEnabled() and target(tabs) == "Conv_kpoints_Al"
