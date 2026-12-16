"""Spec 139: "Criar cálculo" with the types as cards, a stepper, switches, segmented tabs and the
warnings as callouts."""

import pytest
from PyQt6 import sip
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QCheckBox

from qe_studio.core.calc_create.types import REGISTRY
from qe_studio.core.calc_create.writer import create_folder
from qe_studio.ui.dialogs.calc_create import CalcCreateDialog
from qe_studio.ui.dialogs.calc_create import dialog as dialog_module
from qe_studio.ui.theme.manager import ThemeManager
from qe_studio.ui.widgets.callout import Callout

from calc_dialog_helpers import fill_setup, pick_scf, to_files
from calc_helpers import AL_SCF, JOBS


@pytest.fixture
def place(tmp_path):
    folder = tmp_path / "root" / "proj"
    folder.mkdir(parents=True)
    return folder


@pytest.fixture
def dialog(place, monkeypatch):
    monkeypatch.setattr(dialog_module, "ask_discard", lambda parent: True)
    window = CalcCreateDialog(ThemeManager("dark"), place.parent, place, JOBS)
    window.show()
    yield window
    if not sip.isdeleted(window):
        window.close()


def test_the_header_and_the_stepper(qtbot, dialog):
    assert dialog.title.text() == "Criar cálculo"
    assert dialog.subtitle.text() == (
        "Gera a pasta com as entradas e o .qsub; nada é enviado ao cluster."
    )
    assert [label.text() for label in dialog.stepper.names] == ["Configuração", "Arquivos"]
    assert dialog.stepper.current == 0
    to_files(qtbot, dialog)
    assert dialog.stepper.current == 1
    dialog.back_button.click()
    assert dialog.stepper.current == 0


def test_one_card_per_type_in_the_order_of_the_registry(dialog):
    cards = list(dialog.setup.type_cards.cards.values())
    assert [card.mark.text for card in cards] == [
        "SCF",
        "CONV",
        "RLX",
        "TPW",
        "BND",
        "PDOS",
        "W90",
        "ρ",
        "Δρ",
        "SLAB",
        "SUP",
        "ADS",
        "E_ads",
    ]
    assert [card.name.text() for card in cards] == [calc_type.label for calc_type in REGISTRY]
    assert cards[4].summary.text() == "Caminho k a partir do SCF"
    assert dialog.setup.calc_type is None and not any(card.isChecked() for card in cards)


def test_a_click_chooses_the_type(qtbot, dialog):
    card = dialog.setup.type_cards.cards["bandas"]
    qtbot.mouseClick(card, Qt.MouseButton.LeftButton)
    assert card.isChecked() and dialog.setup.calc_type is card.calc_type
    assert dialog.continue_button.toolTip() == "Escolha o input de SCF"


def test_the_arrows_and_space_choose(qtbot, dialog):
    cards = dialog.setup.type_cards.cards
    dialog.activateWindow()
    cards["scf"].setFocus()
    qtbot.keyClick(cards["scf"], Qt.Key.Key_Space)
    assert cards["scf"].isChecked()
    qtbot.keyClick(cards["scf"], Qt.Key.Key_Right)
    assert cards["convergence"].isChecked() and cards["convergence"].hasFocus()
    qtbot.keyClick(cards["convergence"], Qt.Key.Key_Down)
    assert cards["bandas"].isChecked()


def test_another_type_after_step_2_warns_as_before(qtbot, dialog):
    to_files(qtbot, dialog, "pdos")
    dialog.back_button.click()
    qtbot.mouseClick(dialog.setup.type_cards.cards["scf"], Qt.MouseButton.LeftButton)
    assert not dialog.setup.rebuild_note.isHidden()


def test_the_scf_line_says_valid_or_why_not(qtbot, dialog, tmp_path):
    dialog.setup.set_type("bandas")
    assert dialog.setup.scf_message.isHidden()
    pick_scf(qtbot, dialog, AL_SCF)
    assert dialog.setup.scf_message.text() == "✓ SCF válido"
    assert dialog.setup.scf_message.property("variant") == "dialogSuccess"
    relax = tmp_path / "relax.in"
    relax.write_text(AL_SCF.read_text().replace("'scf'", "'relax'"))
    pick_scf(qtbot, dialog, relax)
    assert dialog.setup.scf_message.text() == "O arquivo não é um SCF (calculation = 'relax')"
    assert dialog.setup.scf_message.property("variant") == "dialogError"


def test_the_path_shown_is_the_folder_created(qtbot, dialog, place):
    (place / "1_Relax").mkdir()
    dialog.setup.number_check.setChecked(True)
    tabs = to_files(qtbot, dialog, "scf", suffix="Al")
    shown = dialog.setup.name_preview.text()
    assert shown == "Será criada em proj/2_SCF_Al"
    with qtbot.waitSignal(dialog.create_requested) as blocker:
        dialog.create_button.click()
    request = blocker.args[0]
    created = create_folder(
        request.parent, request.calc_type, request.suffix, tabs.plan, numbered=request.numbered
    )
    assert created.folder == place.parent / shown.removeprefix("Será criada em ")


def test_the_boxes_of_the_name_are_switches(dialog):
    setup = dialog.setup
    boxes = (setup.number_check, setup.site_check, setup.inherit_check, setup.fingerprint_check)
    assert all(isinstance(box, QCheckBox) and type(box).__name__ == "Switch" for box in boxes)
    assert not any(box.isChecked() for box in boxes)


def test_a_warning_is_a_callout_and_does_not_block(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "scf")
    warnings = tabs.warnings()
    assert warnings  # JOBS has none set, and the place is inside a project
    shown = tabs.files_view.warnings.findChildren(Callout)
    assert [callout.label.text() for callout in shown] == warnings
    assert {callout.level for callout in shown} == {"warn"}
    for key in ("script", "scf"):
        pane = tabs._panes[key]
        assert list(pane.warnings.warnings) == warnings and not pane.isHidden()
    assert dialog.create_button.isEnabled()


def test_the_segments_follow_the_tabs(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "bandas")
    segments = tabs.segments
    assert segments.isVisible() and not tabs.tabs.tabBar().isVisible()
    assert [button.text() for button in segments.buttons.values()] == tabs.tab_labels()
    segments.buttons["2"].click()
    assert tabs.tabs.currentIndex() == 2
    tabs.tabs.setCurrentIndex(1)
    assert segments.checked() == ["1"]
    dialog.mode_switch.buttons["avancado"].click()
    name = tabs.widget_of("name:scf")
    name.clear()
    qtbot.keyClicks(name, "outro.in")
    assert segments.buttons["1"].text() == "SCF (outro.in)"
    dialog.back_button.click()
    assert not segments.isVisible()
    dialog.setup.set_type("pdos")
    dialog.continue_button.click()
    assert dialog.tabs is not tabs and dialog.tabs.segments.isVisible()


def test_a_hidden_tab_of_fields_has_no_segment(qtbot, dialog):
    """ "Padrão" can hide a whole tab of fields: its segment goes with it."""
    fill_setup(qtbot, dialog, "charge_diff")
    dialog.debounce_ms = 0
    dialog.continue_button.click()
    tabs = dialog.tabs
    for mode in ("padrao", "avancado"):
        dialog.set_mode(mode)
        for index, button in enumerate(tabs.segments.buttons.values()):
            assert button.isHidden() is not tabs.tabs.isTabVisible(index)
