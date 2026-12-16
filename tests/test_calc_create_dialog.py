"""Spec 26 R2–R4: the "Criar cálculo" window on its own (the controller writes; this never does).

Most run in the "avancado" mode (every field shown); the "Padrão / Avançado" switch of spec 28 R5
is tested at the end.
"""

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtWidgets import QComboBox, QLabel, QLineEdit

from fragment_helpers import SMALL
from qe_studio.core.calc_create.fragments import AtomRow, AtomRows
from qe_studio.core.calc_create.surface.report import REPORT_KEY
from qe_studio.core.calc_create.types import FormField, by_id
from qe_studio.core.qe.input_edit import InputEditor
from qe_studio.ui.dialogs.calc_create import CalcCreateDialog, setup_page
from qe_studio.ui.dialogs.calc_create import dialog as dialog_module
from qe_studio.ui.dialogs.calc_create.form import FieldForm
from qe_studio.ui.dialogs.calc_create.kmesh import KMeshEditor
from qe_studio.ui.dialogs.calc_create.kpath_editor import KPathEditor
from qe_studio.ui.theme.manager import ThemeManager
from qe_studio.ui.widgets.no_wheel import NoWheelComboBox
from qe_studio.ui.widgets.plot.atom_table import AtomTable

from calc_dialog_helpers import fill_setup, pick_scf, to_files, tree
from calc_helpers import AL_PATH, AL_SCF, JOBS, al, expanded, hex_path, hex_scf_text
from surface_helpers import BULK, MOLECULE, SUPERCELL_001


@pytest.fixture
def place(tmp_path):
    folder = tmp_path / "proj"
    folder.mkdir()
    return folder


@pytest.fixture
def make_dialog(qtbot, place):
    """New windows on ``place`` (``mode`` set before step 2 is built; None: the remembered one);
    closed at teardown unless a test closed (deleted) them. Not ``qtbot.addWidget``: it would
    close a window its delete-on-close already deleted."""
    made = []

    def make(mode="avancado", settings=None) -> CalcCreateDialog:
        window = CalcCreateDialog(ThemeManager("dark"), place, place, JOBS, settings=settings)
        if mode is not None:
            window.set_mode(mode)
        window.show()
        made.append(window)
        return window

    yield make
    for window in made:
        if not sip.isdeleted(window):
            window.close()


@pytest.fixture
def dialog(make_dialog):
    return make_dialog()


@pytest.fixture(autouse=True)
def asked(monkeypatch):
    """The discard question, patched (a real one would block, even at teardown): its answer
    (``asked.answer``) and the calls (``asked.calls``)."""
    answers = []

    def ask(parent):
        answers.append(parent)
        return ask.answer

    ask.answer = True
    monkeypatch.setattr(dialog_module, "ask_discard", ask)
    ask.calls = answers
    return ask


def relax_input(tmp_path):
    path = tmp_path / "relax.in"
    path.write_text(AL_SCF.read_text().replace("'scf'", "'relax'"))
    return path


# -- step 1 ---------------------------------------------------------------------------------------
def test_continue_waits_for_everything(qtbot, dialog, place):
    setup = dialog.setup
    assert dialog.windowTitle() == "Criar cálculo"
    assert not dialog.continue_button.isEnabled()
    assert dialog.continue_button.toolTip() == "Escolha o tipo de cálculo"
    setup.set_type("bandas")
    assert dialog.continue_button.toolTip() == "Escolha o input de SCF"
    pick_scf(qtbot, dialog, AL_SCF)
    assert dialog.continue_button.isEnabled()  # the folder's name is optional (spec 28 R5.3)
    assert setup.name_preview.text() == "Será criada em Bands"
    assert setup.suffix_message.isHidden()
    setup.suffix_edit.setText("Al é")
    assert not dialog.continue_button.isEnabled()
    assert "letras sem acento" in setup.suffix_message.text()
    setup.suffix_edit.setText("Al")
    assert dialog.continue_button.isEnabled()
    assert setup.name_preview.text() == "Será criada em Bands_Al"
    setup.set_location(place / "nada")
    assert not dialog.continue_button.isEnabled()
    assert "não existe" in setup.location_message.text()


def test_the_scf_row_is_named_by_the_type(dialog):
    """Spec 40 R1.4: ``CalcType.scf_label``; today's types keep "Input de SCF"."""
    setup = dialog.setup
    assert setup.scf_label.text() == "Input de SCF *"
    setup.set_type("slab")
    assert setup.scf_label.text() == "SCF do bulk *"
    assert setup.scf_edit.accessibleName() == "SCF do bulk"
    setup.set_type("pdos")
    assert setup.scf_label.text() == "Input de SCF *"


def test_an_input_that_is_not_an_scf_is_refused(qtbot, dialog, tmp_path):
    dialog.setup.set_type("pdos")
    assert pick_scf(qtbot, dialog, relax_input(tmp_path)) is None
    assert dialog.setup.scf_message.text() == "O arquivo não é um SCF (calculation = 'relax')"
    assert not dialog.continue_button.isEnabled()
    text = tmp_path / "notes.txt"
    text.write_text("só texto\n")
    assert pick_scf(qtbot, dialog, text) is None
    assert "não parece um input" in dialog.setup.scf_message.text()
    assert pick_scf(qtbot, dialog, AL_SCF) is not None
    assert dialog.setup.scf_message.text() == "✓ SCF válido"


def test_a_file_is_checked_and_read_in_the_worker_never_on_the_gui_thread(qtbot, dialog, tmp_path):
    """Even the head check that says "não parece um input" runs in the worker: the message that
    something is being read is up when ``set_scf`` returns."""
    notes = tmp_path / "notes.txt"
    notes.write_text("só texto\n")
    with qtbot.waitSignal(dialog.setup.scf_ready, timeout=10_000) as blocker:
        dialog.setup.set_scf(notes)
        assert dialog.setup.scf_message.text() == setup_page.READING
    assert blocker.args == [None]
    assert dialog.setup.scf_message.text() == "notes.txt não parece um input do Quantum ESPRESSO"
    gone = tmp_path / "gone.in"
    with qtbot.waitSignal(dialog.setup.scf_ready, timeout=10_000) as blocker:
        dialog.setup.set_scf(gone)
    assert blocker.args == [None] and "não parece um input" in dialog.setup.scf_message.text()


def test_one_edit_asks_the_disk_about_the_place_once(dialog, monkeypatch):
    """The window reads what step 1 just checked instead of asking about the folder again."""
    calls = []
    real = setup_page.validate_parent
    monkeypatch.setattr(
        setup_page, "validate_parent", lambda path: calls.append(path) or real(path)
    )
    dialog.setup.suffix_edit.setText("Al")
    assert len(calls) == 1
    assert dialog.setup.last_problems == dialog.setup.problems()
    assert not dialog.continue_button.isEnabled()  # no SCF yet: it says so from what was checked
    assert dialog.continue_button.toolTip() == dialog.setup.last_problems[0]


def test_name_preview_says_when_the_name_is_taken(qtbot, dialog, place):
    (place / "Bands_Al").mkdir()
    fill_setup(qtbot, dialog, "bandas")
    assert dialog.setup.name_preview.text() == "Será criada em Bands_Al_1 — já existe Bands_Al"


def test_a_place_outside_the_project_warns(qtbot, dialog, tmp_path):
    fill_setup(qtbot, dialog, "scf", location=tmp_path)
    assert dialog.continue_button.isEnabled()  # a warning, not a block
    assert "Fora da pasta raiz" in dialog.setup.location_message.text()


# -- step 2 ---------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "type_id, labels",
    [
        ("pdos", ["Script (pdos.qsub)", "SCF (scf_al.in)", "NSCF (nscf_al.in)", "projwfc.in"]),
        ("bandas", ["Script (bands.qsub)", "SCF (scf_al.in)", "Bandas (bands.in)", "bands_pp.in"]),
        ("scf", ["Script (scf.qsub)", "SCF (scf_al.in)"]),
        ("relax", ["Script (relax.qsub)", "Relaxamento (relax_al.in)"]),
    ],
)
def test_a_tab_per_file(qtbot, dialog, type_id, labels):
    tabs = to_files(qtbot, dialog, type_id)
    assert tabs.tab_labels() == [*labels, "Arquivos", "Descrição"]
    assert tabs.tabs.objectName() == "calcTabs"
    assert not dialog.continue_button.isVisible() and dialog.create_button.isVisible()


def test_the_name_of_a_relaxation_follows_its_calculation(qtbot, make_dialog):
    """Spec 95 R2: in the avancado mode the name opens empty, its placeholder the standard name; a
    change of "Cálculo" renames the tab and the placeholder, and a typed name stays."""
    dialog = make_dialog(mode="avancado")
    tabs = to_files(qtbot, dialog, "relax")
    name = tabs.widget_of("name:relax")
    assert isinstance(name, QLineEdit)
    assert (name.text(), name.placeholderText()) == ("", "vazio = relax_al.in")
    assert not tabs.form_of("cell_dynamics").shown("cell_dynamics")
    choose(tabs.widget_of("calculation"), "vc-relax")
    tabs.flush()
    assert tabs.tab_labels()[1] == "Relaxamento (vc-relax_al.in)"
    assert name.placeholderText() == "vazio = vc-relax_al.in" and name.text() == ""
    assert tabs.form_of("cell_dynamics").shown("cell_dynamics")
    name.setText("meu.in")
    name.textEdited.emit("meu.in")
    tabs.flush()
    choose(tabs.widget_of("calculation"), "relax")
    tabs.flush()
    assert name.text() == "meu.in" and tabs.tab_labels()[1] == "Relaxamento (meu.in)"
    assert name.placeholderText() == "vazio = relax_al.in"


def test_fields_open_with_the_scf_values(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "pdos")
    scf = al()
    nbnd = tabs.widget_of("nbnd")
    assert isinstance(nbnd, QLineEdit)
    expected = by_id("pdos").fields(scf, JOBS)
    default = next(f.default for f in expected if f.id == "nbnd")
    assert nbnd.text() == str(default) and nbnd.placeholderText() == f"vazio = {default}"
    assert tabs.widget_of("filpdos").text() == "al.dat"  # from the prefix
    occupations = tabs.widget_of("occupations")
    assert isinstance(occupations, QComboBox) and occupations.currentText() == "smearing"
    mesh = tabs.widget_of("kmesh")
    assert isinstance(mesh, KMeshEditor) and [c.value() for c in mesh.counts] == [10, 10, 10]
    assert "1000 k-points" in mesh.summary.text()


def test_editing_a_field_plans_again(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "pdos")
    nscf = tabs.previews["nscf"]
    assert not nscf.isReadOnly()  # "avancado": the previews can be edited (spec 39 R2.1)
    tabs.widget_of("nbnd").setText("")
    qtbot.keyClicks(tabs.widget_of("nbnd"), "42")
    assert "nbnd = 42" in nscf.toPlainText()
    assert tabs.dirty
    tabs.widget_of("nbnd").setText("")
    tabs.flush()
    default = next(f.default for f in tabs.fields if f.id == "nbnd")
    assert f"nbnd = {default}" in nscf.toPlainText()  # empty: back to the default


def test_the_preview_is_debounced(qtbot, make_dialog):
    window = make_dialog()
    fill_setup(qtbot, window, "pdos")
    window.debounce_ms = 50
    window.continue_button.click()
    tabs = window.tabs
    nscf = tabs.previews["nscf"]
    nbnd = tabs.widget_of("nbnd")
    qtbot.keyClicks(nbnd, "7")
    typed = f"nbnd = {nbnd.text()}"
    assert typed not in nscf.toPlainText()  # not yet: 50 ms later
    qtbot.waitUntil(lambda: typed in nscf.toPlainText(), timeout=2000)


def test_lines_changed_from_the_scf_are_painted(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "pdos")
    nscf = tabs.previews["nscf"]
    lines = nscf.toPlainText().splitlines()
    painted = [lines[row] for row in nscf.changed_rows()]
    assert any("'nscf'" in line for line in painted)
    assert not any("ecutwfc" in line for line in painted)
    scf = tabs.previews["scf"]  # the SCF itself, but in the folder's ./tmp/ (spec 28 R2.1)
    assert [scf.toPlainText().splitlines()[row] for row in scf.changed_rows()] == [
        "    outdir='./tmp/' "
    ]
    assert tabs.previews["projwfc"].changed_rows() == []  # a template, not an edit


def test_invalid_and_missing_values_block_create(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "pdos")
    assert dialog.create_button.isEnabled()
    np_ = tabs.widget_of("np")
    assert dialog.create_reason.isHidden()
    qtbot.keyClicks(np_, "x")
    assert not dialog.create_button.isEnabled()
    assert dialog.create_button.toolTip().startswith("Valor inválido em Núcleos (NP)")
    assert not dialog.create_reason.isHidden()  # never silent: the footer says why (spec 39 R1)
    assert dialog.create_reason.text() == dialog.create_button.toolTip()
    dialog.back()
    assert dialog.create_reason.isHidden()  # step 1 has its own line
    dialog.continue_button.click()
    assert np_.property("invalid") is True
    np_.setText("10")
    tabs.widget_of("nk").setText("4")
    tabs.flush()
    assert dialog.create_button.isEnabled()  # NP not a multiple of nk: a warning only
    assert dialog.create_reason.isHidden()
    assert np_.property("invalid") is False
    assert "NP = 10 não é múltiplo de nk = 4" in tabs.files_view.warnings.text()


def test_band_path_tab(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "bandas")
    editor = tabs.widget_of("kpath")
    assert isinstance(editor, KPathEditor)
    tabs.tabs.setCurrentIndex(tabs.tab_labels().index("Bandas (bands.in)"))  # nothing is suggested
    assert editor.text_box.toPlainText() == ""
    assert not dialog.create_button.isEnabled()
    assert dialog.create_button.toolTip() == "Defina ao menos 2 pontos do caminho"
    editor.set_path(AL_PATH)
    assert dialog.create_button.isEnabled()
    assert "K_POINTS crystal_b" in tabs.previews["bands"].toPlainText()
    assert not tabs.dirty  # a path shown by the program is not an edit
    editor.text_box.setPlainText("0 0 0 20 ! GAMMA")
    tabs.flush()
    assert len(editor.value().points) == 1
    assert dialog.create_button.toolTip() == "Defina ao menos 2 pontos do caminho"
    assert tabs.dirty
    editor.text_box.setPlainText("0.5 0 0 20 ! X\n0 0 0 20 ! GAMMA")
    tabs.flush()
    assert dialog.create_button.isEnabled()
    preview = tabs.previews["bands"].toPlainText()
    assert "0.50000000  0.00000000  0.00000000   20  ! X" in preview
    editor.text_box.setPlainText("0.5 0 0 20 ! X\n0 0 0 ! GAMMA")
    tabs.flush()
    assert not dialog.create_button.isEnabled()
    assert dialog.create_button.toolTip().startswith("Linha 2: ")
    assert [s.cursor.blockNumber() for s in editor.text_box.extraSelections()] == [1]


def test_band_path_that_collapses_is_noted_and_marked_but_never_blocks(qtbot, dialog, tmp_path):
    scf = tmp_path / "hex.scf.in"
    scf.write_text(hex_scf_text())
    tabs = to_files(qtbot, dialog, "bandas", scf=scf)
    editor = tabs.widget_of("kpath")
    tabs.widget_of("nbnd").setText("8")  # no output next to this SCF to read it from
    editor.set_path(hex_path())
    tabs.flush()
    assert dialog.create_button.isEnabled()
    warnings = tabs.files_view.warnings.text()
    assert "Segmento A→L colapsa no eixo x do bands.x" in warnings
    assert editor.message.text().startswith("Segmento A→L colapsa")
    editor.distribute_button.click()
    tabs.flush()
    assert "colapsa" not in tabs.files_view.warnings.text()
    assert editor.message.isHidden()
    assert tabs.dirty  # a click on "Distribuir pelo comprimento" is the user's edit
    assert dialog.create_button.isEnabled()


def test_band_path_without_a_readable_structure(qtbot, dialog, tmp_path):
    scf = tmp_path / "scf.in"
    scf.write_text(AL_SCF.read_text().replace("    celldm(1)=  7.630781648,\n", ""))
    tabs = to_files(qtbot, dialog, "bandas", scf=scf)
    editor = tabs.widget_of("kpath")
    editor.set_path(hex_path())
    tabs.flush()
    assert not editor.distribute_button.isEnabled()
    assert editor.distribute_button.toolTip() == "Estrutura do SCF não legível"
    warnings = tabs.files_view.warnings.text()
    assert "checagem do eixo x das bandas não feita" in warnings
    assert "colapsa" not in warnings
    assert editor.message.isHidden() and editor.text_box.extraSelections() == []


def test_files_tab_lists_what_will_be_written(qtbot, dialog, place):
    tabs = to_files(qtbot, dialog, "pdos")
    view = tabs.files_view
    assert view.names() == ["pdos.qsub", "scf_al.in", "nscf_al.in", "projwfc.in"]
    assert view.target.text() == f"Pasta: {place / 'PDOS_Al'}"
    assert "PDOS_Al_1" in view.note.text()
    tabs.notes.setPlainText("Teste de convergência")
    assert view.names()[-1] == "descricao.md"
    assert tabs.dirty
    tabs.notes.setPlainText("  ")
    assert "descricao.md" not in view.names()


def test_back_keeps_both_steps(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "pdos")
    tabs.widget_of("nbnd").setText("33")
    dialog.back_button.click()
    assert not dialog.on_files_step()
    assert dialog.setup.suffix == "Al" and dialog.setup.calc_type.id == "pdos"
    dialog.setup.suffix_edit.setText("Al2")
    dialog.continue_button.click()
    assert dialog.tabs is tabs and tabs.widget_of("nbnd").text() == "33"
    assert tabs.files_view.target.text().endswith("PDOS_Al2")


def test_changing_the_type_rebuilds_step_2(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "pdos")
    dialog.back_button.click()
    assert dialog.setup.rebuild_note.isHidden()
    dialog.setup.set_type("scf")
    assert not dialog.setup.rebuild_note.isHidden()
    dialog.continue_button.click()
    assert dialog.tabs is not tabs
    assert dialog.tabs.tab_labels()[0] == "Script (scf.qsub)"
    dialog.back_button.click()
    assert dialog.setup.rebuild_note.isHidden()
    pick_scf(qtbot, dialog, AL_SCF)  # the SCF chosen again: rebuilt too
    assert not dialog.setup.rebuild_note.isHidden()


def test_the_charge_type_names_its_input_after_the_folder(qtbot, dialog):
    """Spec 29: ``pp_<nome>_charge.in`` takes the name typed in step 1, so changing it rebuilds
    step 2 (the other types keep their fields: ``test_back_keeps_both_steps``)."""
    assert dialog.setup.type_cards.cards["charge"].name.text() == "Carga"
    tabs = to_files(qtbot, dialog, "charge", suffix="Al")
    assert tabs.tab_labels()[:3] == ["Script (charge.qsub)", "SCF (scf_al.in)", "pp_Al_charge.in"]
    assert tabs.widget_of("name:pp_charge").text() == "pp_Al_charge.in"
    assert "pp_Al_charge.out" in expanded(tabs.previews["script"].toPlainText())
    tabs.widget_of("fileout").setText("x/y.xsf")
    dialog.back_button.click()
    assert dialog.setup.rebuild_note.isHidden()
    dialog.setup.suffix_edit.setText("Fe")
    assert not dialog.setup.rebuild_note.isHidden()
    dialog.continue_button.click()
    assert dialog.tabs is not tabs and dialog.setup.rebuild_note.isHidden()
    assert dialog.tabs.widget_of("name:pp_charge").text() == "pp_Fe_charge.in"
    assert dialog.tabs.widget_of("fileout").text() == "cdd_xsf/al_charge.xsf"  # back to the default
    dialog.back_button.click()
    dialog.setup.suffix_edit.setText("")
    dialog.continue_button.click()
    assert dialog.tabs.tab_labels()[2] == "pp_charge.in"
    with qtbot.waitSignal(dialog.create_requested) as blocker:
        dialog.create_button.click()
    assert [f.name for f in blocker.args[0].plan.files] == [
        "charge.qsub",
        "scf_al.in",
        "pp_charge.in",
    ]


def test_the_charge_standard_mode_shows_no_field(qtbot, make_dialog):
    dialog = make_dialog(mode="padrao")
    tabs = to_files(qtbot, dialog, "charge")
    assert [tabs.form_shown(key) for key in tabs.previews] == [False, False, False]
    assert dialog.create_button.isEnabled()
    dialog.set_mode("avancado")
    assert tabs.form_shown("pp_charge") and tabs.widget_of("iflag").currentText().startswith("3")
    tabs.widget_of("fileout").setText("../x.xsf")
    tabs.flush()
    assert tabs.widget_of("fileout").property("invalid") is True
    assert (
        not dialog.create_button.isEnabled() and "dentro da pasta" in dialog.create_button.toolTip()
    )


# -- closing --------------------------------------------------------------------------------------
@pytest.mark.parametrize("how", ["cancel", "escape", "close"])
def test_closing_creates_nothing(qtbot, dialog, place, asked, how):
    before = tree(place)
    tabs = to_files(qtbot, dialog, "bandas")
    qtbot.keyClicks(tabs.widget_of("nbnd"), "2")
    assert tabs.dirty
    with qtbot.waitSignal(dialog.destroyed, timeout=2000):
        if how == "cancel":
            dialog.cancel_button.click()
        elif how == "escape":
            qtbot.keyClick(dialog, Qt.Key.Key_Escape)
        else:
            dialog.close()
    assert len(asked.calls) == 1
    assert tree(place) == before


def test_closing_unedited_does_not_ask(qtbot, dialog, asked):
    to_files(qtbot, dialog, "scf")
    with qtbot.waitSignal(dialog.destroyed, timeout=2000):
        dialog.cancel_button.click()
    assert asked.calls == []


def test_saying_no_keeps_the_window(qtbot, dialog, asked):
    tabs = to_files(qtbot, dialog, "scf")
    tabs.notes.setPlainText("anotação")
    asked.answer = False
    dialog.close()
    qtbot.keyClick(dialog, Qt.Key.Key_Escape)
    assert dialog.isVisible() and len(asked.calls) == 2


def test_create_asks_the_controller(qtbot, dialog, place):
    tabs = to_files(qtbot, dialog, "scf")
    tabs.notes.setPlainText("nota")
    with qtbot.waitSignal(dialog.create_requested) as blocker:
        dialog.create_button.click()
    request = blocker.args[0]
    assert (request.parent, request.calc_type.id, request.suffix) == (place, "scf", "Al")
    assert request.plan == tabs.plan and request.notes == "nota"
    assert tree(place) == []  # the window never writes
    dialog.set_busy(True)
    assert not dialog.create_button.isEnabled() and not dialog.pages.isEnabled()
    dialog.close()
    assert dialog.isVisible()  # not while the folder is written


# -- modes (spec 28 R5) ---------------------------------------------------------------------------
def test_the_standard_mode_shows_only_its_fields(qtbot, make_dialog):
    dialog = make_dialog(mode="padrao")
    assert dialog.mode_switch.isHidden()  # a switch of step 2
    tabs = to_files(qtbot, dialog, "pdos")
    assert not dialog.mode_switch.isHidden() and dialog.mode == "padrao"
    form = tabs.form_of("e_min")
    assert form.shown("e_min") and form.shown("e_max")
    assert not form.shown("delta_e") and not form.shown("name:projwfc")
    assert not tabs.form_of("nbnd").shown("nbnd")
    # Tabs with nothing to fill are their preview alone.
    assert [tabs.form_shown(key) for key in ("script", "scf", "nscf", "projwfc")] == [
        False,
        False,
        False,
        True,
    ]
    assert dialog.create_button.isEnabled()
    assert "degauss = 0.000735" in tabs.previews["projwfc"].toPlainText()
    assert all(preview.isReadOnly() for preview in tabs.previews.values())  # spec 39 R2.1


def test_switching_modes_keeps_the_tabs_and_the_edits(qtbot, make_dialog):
    dialog = make_dialog(mode="padrao")
    tabs = to_files(qtbot, dialog, "pdos")
    nscf = tabs.previews["nscf"]
    standard = nscf.toPlainText()
    dialog.mode_switch.buttons["avancado"].click()
    assert dialog.tabs is tabs and dialog.mode == "avancado"
    assert tabs.form_of("nbnd").shown("nbnd") and tabs.form_shown("script")
    nbnd = tabs.widget_of("nbnd")
    nbnd.setText("")
    qtbot.keyClicks(nbnd, "42")
    assert "nbnd = 42" in nscf.toPlainText()
    dialog.mode_switch.buttons["padrao"].click()
    assert nscf.toPlainText() == standard  # hidden: its default counts
    assert nbnd.text() == "42" and tabs.dirty  # kept, and still asked about on close
    dialog.mode_switch.buttons["avancado"].click()
    assert "nbnd = 42" in nscf.toPlainText()


def test_the_mode_is_remembered(qtbot, make_dialog, tmp_path):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    first = make_dialog(mode=None, settings=settings)
    assert first.mode == "padrao"  # the first time
    to_files(qtbot, first, "scf")
    first.mode_switch.buttons["avancado"].click()
    assert settings.value("calc_create/mode") == "avancado"
    first.close()
    again = make_dialog(mode=None, settings=settings)
    assert again.mode == "avancado"
    tabs = to_files(qtbot, again, "scf")
    assert tabs.mode == "avancado" and tabs.form_shown("script")
    settings.setValue("calc_create/mode", "outro")
    assert make_dialog(mode=None, settings=settings).mode == "padrao"


def test_a_file_renamed_in_the_advanced_mode(qtbot, dialog, place):
    tabs = to_files(qtbot, dialog, "pdos", suffix="")
    name = tabs.widget_of("name:scf")
    assert isinstance(name, QLineEdit) and name.text() == "scf_al.in"
    name.setText("")
    qtbot.keyClicks(name, "scf_teste.in")
    assert "SCF (scf_teste.in)" in tabs.tab_labels()
    assert tabs.files_view.names()[1] == "scf_teste.in"
    assert '-i "scf_teste.in" > "scf_teste.out"' in expanded(tabs.previews["script"].toPlainText())
    assert tabs.files_view.target.text() == f"Pasta: {place / 'PDOS'}"  # no name: the prefix
    name.setText("")
    qtbot.keyClicks(name, "nscf_al.in")
    assert not dialog.create_button.isEnabled()
    assert dialog.create_button.toolTip() == "Nome de arquivo repetido: nscf_al.in"
    assert name.property("invalid") is True
    assert tabs.widget_of("name:nscf").property("invalid") is True
    name.setText("")
    qtbot.keyClicks(name, "a/b.in")
    assert "só letras sem acento" in dialog.create_button.toolTip()
    name.setText("")
    tabs.flush()
    assert dialog.create_button.isEnabled() and name.property("invalid") is False
    with qtbot.waitSignal(dialog.create_requested) as blocker:
        dialog.create_button.click()
    assert blocker.args[0].suffix == ""


# -- "Diferença de carga": the "Átomos" tab (spec 30 R3) ------------------------------------------------
@pytest.fixture
def small_scf(tmp_path):
    path = tmp_path / "scf.in"
    path.write_text(SMALL)  # atoms 1-2 Fe, 3-4 O, 5-6 H; prefix ilita
    return path


def diff_tabs(qtbot, dialog, small_scf):
    return to_files(qtbot, dialog, "charge_diff", scf=small_scf, suffix="ilita")


def test_the_atoms_tab_is_the_first_one(qtbot, dialog, small_scf):
    tabs = diff_tabs(qtbot, dialog, small_scf)
    assert tabs.tab_labels() == [
        "Átomos",
        "Script (charge_diff.qsub)",
        "SCF (scf_ilita.in)",
        "SCF clean (scf_ilita_clean.in)",
        "SCF isolated (scf_ilita_isolated.in)",
        "pp.x base (pp_ilita_charge.in)",
        "pp.x clean (pp_ilita_clean_charge.in)",
        "pp.x isolated (pp_ilita_isolated_charge.in)",
        "pp.x diferença (pp_charge_diff.in)",
        "Arquivos",
        "Descrição",
    ]
    assert tabs.tabs.currentIndex() == 0
    table = tabs.widget_of("atoms")
    assert isinstance(table, AtomTable)
    assert table.value() == () and table.count.text() == "0 de 6 átomos"  # starts with none picked
    heads = [table.table.horizontalHeaderItem(c).text() for c in range(6)]
    assert heads == ["", "#", "Elemento", "x (Å)", "y (Å)", "z (Å)"]
    assert [table.table.item(r, 2).text() for r in range(6)] == ["Fe", "Fe", "O", "O", "H", "H"]
    legend = [label.text() for label in tabs.tabs.widget(0).findChildren(QLabel)]
    assert any("Δρ = ρ(base) − ρ(clean) − ρ(isolated)" in text for text in legend)
    assert tabs.previews.keys() == {
        "script", "scf", "scf_clean", "scf_isolated", "pp_base", "pp_clean", "pp_isolated", "pp_diff",
    }  # the atoms tab has no preview: it is not a file  # fmt: skip


def test_picking_atoms_changes_the_clean_and_isolated_previews(qtbot, dialog, small_scf):
    tabs = diff_tabs(qtbot, dialog, small_scf)
    table = tabs.widget_of("atoms")
    clean, isolated = tabs.previews["scf_clean"], tabs.previews["scf_isolated"]
    assert "Fe 0 0 0" in clean.toPlainText()  # nothing picked: the base twice
    table.checks[5].click()
    table.checks[6].click()
    assert table.count.text() == "2 de 6 átomos"
    assert "H 1.5 1.5 1.5" in isolated.toPlainText() and "Fe 0 0 0" not in isolated.toPlainText()
    assert "H 1.5 1.5 1.5" not in clean.toPlainText() and "Fe 0 0 0" in clean.toPlainText()
    painted = [isolated.toPlainText().splitlines()[row] for row in isolated.changed_rows()]
    assert any("nat = 2" in line for line in painted)  # the lines that are not the base's
    assert tabs.previews["pp_diff"].toPlainText().count("weight") == 3
    assert tabs.dirty


def test_the_buttons_of_the_atoms_tab(qtbot, dialog, small_scf):
    tabs = diff_tabs(qtbot, dialog, small_scf)
    table = tabs.widget_of("atoms")
    for button in (table.mark_all, table.unmark_all, table.invert, table.species_button):
        assert button.isVisible()
    actions = {a.text(): a for a in table.species_menu.actions()}
    assert list(actions) == ["Fe", "O", "H"]
    actions["H"].trigger()
    assert table.value() == (5, 6) and dialog.create_button.isEnabled()
    table.invert.click()
    assert table.value() == (1, 2, 3, 4)
    assert (
        "H 1.5 1.5 1.5" not in tabs.previews["scf_isolated"].toPlainText()
    )  # now in the clean one
    assert "H 1.5 1.5 1.5" in tabs.previews["scf_clean"].toPlainText()
    table.mark_all.click()  # every atom: nothing would stay in the clean SCF
    assert table.value() == (1, 2, 3, 4, 5, 6)
    table.unmark_all.click()
    assert table.value() == () and table.count.text() == "0 de 6 átomos"


def test_create_waits_for_a_selection_that_can_be_split(qtbot, dialog, small_scf):
    tabs = diff_tabs(qtbot, dialog, small_scf)
    table = tabs.widget_of("atoms")
    empty = "Selecione os átomos do fragmento isolado"
    assert not dialog.create_button.isEnabled()
    assert dialog.create_button.toolTip() == empty
    assert table.table.property("invalid") is True and table.table.toolTip() == empty
    table.mark_all.click()
    everything = "Deixe ao menos um átomo fora da seleção: o SCF clean ficaria vazio"
    assert not dialog.create_button.isEnabled() and dialog.create_button.toolTip() == everything
    assert table.table.property("invalid") is True
    table.checks[1].click()
    assert dialog.create_button.isEnabled() and dialog.create_button.toolTip() == ""
    assert table.table.property("invalid") is False
    assert [f.name for f in tabs.plan.files] == [
        f.name for f in dialog.tabs.plan.files
    ]  # the 8 stay


def test_the_standard_mode_shows_the_atoms_and_nothing_else(qtbot, make_dialog, small_scf):
    dialog = make_dialog(mode="padrao")
    tabs = diff_tabs(qtbot, dialog, small_scf)
    assert tabs.form_shown("Átomos")
    assert not any(tabs.form_shown(key) for key in tabs._keys)  # no field of a file: previews only
    tabs.widget_of("atoms").species_menu.actions()[2].trigger()  # H
    dialog.set_mode("avancado")
    assert tabs.widget_of("atoms").value() == (5, 6)  # the pick survives the switch
    assert tabs.form_shown("Átomos") and tabs.form_shown("pp_diff")
    assert tabs.widget_of("xsf_dir").text() == "cdd_xsf"
    dialog.set_mode("padrao")
    assert tabs.form_shown("Átomos") and not tabs.form_shown("pp_diff")
    with qtbot.waitSignal(dialog.create_requested) as blocker:
        dialog.create_button.click()
    assert [f.name for f in blocker.args[0].plan.files][-1] == "pp_charge_diff.in"


def test_an_scf_the_split_cannot_read_still_lists_the_error(qtbot, dialog, tmp_path):
    path = tmp_path / "sg.in"
    path.write_text(SMALL.replace("angstrom\nFe 0", "crystal_sg\nFe 0"))
    tabs = to_files(qtbot, dialog, "charge_diff", scf=path, suffix="x")
    table = tabs.widget_of("atoms")
    assert table.table.rowCount() == 0
    assert not dialog.create_button.isEnabled()
    assert dialog.create_button.toolTip() == "Posições em crystal_sg não são suportadas"


# -- molecule on a surface (spec 42) ---------------------------------------------------------------
def test_a_bulk_is_refused_for_a_molecule_on_a_surface(qtbot, dialog):
    """R1: the reason is on the page and in the SCF's row; the Slab takes the same SCF."""
    fill_setup(qtbot, dialog, "adsorption", scf=BULK, suffix="kao")
    refused = by_id("adsorption").check_scf(dialog.setup.scf)
    assert refused and refused.startswith("scf-kaolinite.in parece o SCF de um bulk")
    assert not dialog.continue_button.isEnabled()
    assert dialog.setup.reason.text() == refused and not dialog.setup.reason.isHidden()
    assert dialog.setup.scf_message.text() == refused
    assert dialog.setup.scf_label.text() == "SCF da superfície *"
    dialog.setup.set_type("slab")
    assert dialog.continue_button.isEnabled()
    assert dialog.setup.reason.isHidden() and dialog.setup.scf_message.text() == "✓ SCF válido"


def type_into(qtbot, edit: QLineEdit, text: str) -> None:
    edit.clear()
    qtbot.keyClicks(edit, text)


def test_the_site_table_follows_its_fields(qtbot, dialog):
    """R2.4: window, symmetry and bond tolerance remake the candidates' rows; the marks of the atoms
    still listed stay, and the Padrão mode lists with the defaults. Spec 87 R4: all the species."""
    tabs = to_files(qtbot, dialog, "adsorption", scf=SUPERCELL_001, suffix="kao")
    assert tabs.tab_labels()[:2] == ["Molécula", "Sítio"]
    table = tabs.widget_of("site")
    assert isinstance(table, AtomTable)
    assert table.table.rowCount() == 24 and table.headers()[-1] == "Sítio"
    table.checks[43].click()
    type_into(qtbot, tabs.widget_of("height_window"), "1.0")
    assert table.table.rowCount() == 24 and table.value() == (43,)
    type_into(qtbot, tabs.widget_of("height_window"), "0.5")
    species = {table.table.item(row, 2).text() for row in range(table.table.rowCount())}
    assert species == {"H"} and table.value() == ()  # only hydroxyl H on top: O 43 left
    legend = tabs.form_of("site").rows["site"][1]
    assert isinstance(legend, QLabel) and legend.text().startswith("Monodentado: marque")
    type_into(qtbot, tabs.widget_of("height_window"), "-1")
    assert table.table.rowCount() == 0 and not legend.isHidden()
    assert legend.text() == "A janela da superfície deve ser maior que zero"
    dialog.set_mode("padrao")  # the hidden window takes its default
    assert table.table.rowCount() == 24
    assert legend.text().startswith("Monodentado: marque")


def pick_molecule(qtbot, tabs, monkeypatch, path) -> None:
    monkeypatch.setattr(setup_page, "choose_scf", lambda parent, start: path)
    field = tabs.widget_of("molecule")
    with qtbot.waitSignal(field.changed, timeout=10_000):
        field.choose_button.click()


def choose(combo: QComboBox, data: str) -> None:
    """What picking the option of ``data`` in the list does."""
    combo.setCurrentIndex(combo.findData(data))
    combo.activated.emit(combo.currentIndex())


def options(combo: QComboBox) -> list[str]:
    return [combo.itemText(index) for index in range(combo.count())]


def test_the_anchor_is_a_list_of_the_molecule_s_atoms(qtbot, dialog, monkeypatch):
    """Spec 87 R1: the list follows the SCF, and a choice that no longer exists goes back to automatic."""
    tabs = to_files(qtbot, dialog, "adsorption", scf=SUPERCELL_001, suffix="kao")
    combo = tabs.widget_of("anchor")
    assert isinstance(combo, NoWheelComboBox)
    assert options(combo) == ["Automático: o mais pesado"] and not combo.isEnabled()

    def report() -> str:
        return tabs.plan.by_key(REPORT_KEY).text

    pick_molecule(qtbot, tabs, monkeypatch, MOLECULE)
    assert options(combo) == [
        "Automático: o mais pesado (Hg 1)",
        "Hg 1",
        "C 2",
        "H 3",
        "H 4",
        "H 5",
    ]
    assert combo.isEnabled() and combo.currentIndex() == 0 and "âncora Hg1" in report()
    choose(combo, "2")
    assert "âncora C2" in report()
    choose(combo, "4")
    assert "âncora H4" in report()
    pick_molecule(qtbot, tabs, monkeypatch, MOLECULE)  # the same file: the same option
    assert combo.currentText() == "H 4" and "âncora H4" in report()
    pick_molecule(qtbot, tabs, monkeypatch, AL_SCF)
    assert options(combo)[0] == "Automático: o mais pesado (Al 1)" and "H 4" not in options(combo)
    assert combo.currentIndex() == 0 and "âncora Al1" in report()
    tabs.widget_of("molecule").clear()
    assert options(combo) == ["Automático: o mais pesado"] and not combo.isEnabled()


def test_how_the_site_is_chosen_shows_its_fields(qtbot, dialog):
    """Spec 87 R3: the table or the coordinates, at once, as many as the coordination asks."""
    tabs = to_files(qtbot, dialog, "adsorption", scf=SUPERCELL_001, suffix="kao")
    form = tabs.form_of("site")

    def shown() -> set[str]:
        asked = ("site", "coords_1", "coords_2", "site_tol")
        return {field_id for field_id in asked if form.shown(field_id)}

    site_from, mode = tabs.widget_of("site_from"), tabs.widget_of("mode")
    legend = form.rows["site"][1]
    assert shown() == {"site"} and not legend.isHidden()
    choose(site_from, "coordenadas")
    assert shown() == {"coords_1", "site_tol"} and legend.isHidden()
    choose(mode, "bidentado")
    assert shown() == {"coords_1", "coords_2", "site_tol"}
    choose(mode, "monodentado")
    assert shown() == {"coords_1", "site_tol"}
    choose(site_from, "lista de candidatos")
    assert shown() == {"site"} and not legend.isHidden()

    tabs.debounce_ms = 60_000  # no plan will come: the rows follow the choice by themselves
    choose(site_from, "coordenadas")
    assert shown() == {"coords_1", "site_tol"}
    tabs.flush()
    tabs.debounce_ms = 0

    dialog.set_mode("padrao")  # the choice is hidden, and counts as its default
    assert shown() == {"site"}
    dialog.set_mode("avancado")
    assert site_from.currentData() == "coordenadas" and shown() == {"coords_1", "site_tol"}


def test_a_hidden_field_does_not_block_create(qtbot, dialog, monkeypatch):
    """Spec 87 R3.3: an invalid value the choice hides is not marked and keeps nothing disabled."""
    tabs = to_files(qtbot, dialog, "adsorption", scf=SUPERCELL_001, suffix="kao")
    pick_molecule(qtbot, tabs, monkeypatch, MOLECULE)
    tabs.widget_of("site").checks[43].click()
    tabs.widget_of("remove_h").click()
    assert dialog.create_button.isEnabled(), dialog.create_button.toolTip()
    tolerance = tabs.widget_of("site_tol")
    choose(tabs.widget_of("site_from"), "coordenadas")
    type_into(qtbot, tolerance, "abc")
    assert not dialog.create_button.isEnabled() and tolerance.property("invalid") is True
    choose(tabs.widget_of("site_from"), "lista de candidatos")
    assert dialog.create_button.isEnabled(), dialog.create_button.toolTip()
    assert tolerance.property("invalid") is False


def test_species_only_filters_the_site_table(qtbot, dialog, monkeypatch):
    """Spec 87 R5: rows hide, no mark or plan changes and it is no edit; the fixed table still marks."""
    tabs = to_files(qtbot, dialog, "adsorption", scf=SUPERCELL_001, suffix="kao")
    table = tabs.widget_of("site")
    actions = {a.text(): a for a in table.species_menu.actions()}
    assert list(actions) == ["Todas", "O", "H"]
    assert table.species_button.text() == "Só espécie ▸"
    actions["O"].trigger()
    rows = range(table.table.rowCount())
    assert sum(not table.table.isRowHidden(row) for row in rows) == 12
    assert table.species_button.text() == "Só espécie: O ▸"
    assert not tabs.dirty  # a view of the list is nothing to lose

    pick_molecule(qtbot, tabs, monkeypatch, MOLECULE)
    table.checks[43].click()
    tabs.widget_of("remove_h").click()
    text = tabs.plan.by_key("relax").text
    assert dialog.create_button.isEnabled(), dialog.create_button.toolTip()
    planned = []
    tabs.planned.connect(lambda: planned.append(True))
    actions["H"].trigger()
    assert planned == [] and table.value() == (43,) and tabs.plan.by_key("relax").text == text
    assert table.count.text() == "1 de 24 átomos; 1 marcado fora do filtro"
    assert dialog.create_button.isEnabled()
    table.unmark_all.click()  # the way out of a mark out of view
    assert table.value() == () and not dialog.create_button.isEnabled()

    fixed = tabs.widget_of("fixed_atoms")
    assert not fixed.species_filter
    assert "Todas" not in [a.text() for a in fixed.species_menu.actions()]


def test_a_molecule_on_a_surface_from_the_window(qtbot, dialog, monkeypatch, place):
    monkeypatch.setattr(setup_page, "choose_scf", lambda parent, start: MOLECULE)
    tabs = to_files(qtbot, dialog, "adsorption", scf=SUPERCELL_001, suffix="kao")
    assert not dialog.create_button.isEnabled()
    field = tabs.widget_of("molecule")
    with qtbot.waitSignal(field.changed, timeout=10_000):
        field.choose_button.click()
    unmarked = "Monodentado: marque um átomo da lista (marcados: 0)"
    assert dialog.create_button.toolTip() == unmarked
    assert dialog.create_reason.text() == unmarked and not dialog.create_reason.isHidden()
    assert tabs.widget_of("site").table.property("invalid") is True
    tabs.widget_of("site").checks[43].click()
    tabs.widget_of("remove_h").click()
    assert dialog.create_button.isEnabled(), dialog.create_button.toolTip()
    assert dialog.create_reason.isHidden()
    text = tabs.plan.by_key("relax").text
    assert "prefix           = 'kaolinite-slab-001-2x1x1-HgCH3-O43'" in text
    assert "nat              = 72" in text
    with qtbot.waitSignal(dialog.create_requested) as blocker:
        dialog.create_button.click()
    names = [f.name for f in blocker.args[0].plan.files]
    assert names == ["adsorption.qsub", "relax_kaolinite-slab-001-2x1x1.in", "geracao.md"]


# -- the fixed atoms of a molecule on a surface (spec 76) ------------------------------------------
SCF_FIXED = tuple(range(9, 37))  # the atoms the 2×1×1 (001) SCF writes with 0 0 0


def test_the_form_takes_the_marks_the_data_suggest(qtbot):
    """R1.2: ``marked`` starts the marks of a field without a default and replaces them on
    ``set_data``, a change that is no user edit; a default wins, and no ``marked`` keeps them."""
    rows = tuple(AtomRow(n, "O", "0", "0", "0", "0 0 0" if n == 1 else "") for n in (1, 2, 3))
    data = AtomRows("crystal", rows, marked=(1,), check_header="Fixo", note_header="if_pos no SCF")
    fields = [
        FormField("fixed", "Fixos", "atoms", data=data),
        FormField("site", "Sítio", "atoms", (3,), data=data),
    ]
    form = FieldForm(ThemeManager("dark"), fields)
    qtbot.addWidget(form)
    table, site = form.widgets["fixed"], form.widgets["site"]
    assert isinstance(table, AtomTable) and isinstance(site, AtomTable)
    assert table.value() == (1,) and site.value() == (3,)
    assert table.headers()[0] == "Fixo" and table.headers()[-1] == "if_pos no SCF"
    heard = []
    form.changed.connect(heard.append)
    form.set_data("fixed", AtomRows("crystal", rows, marked=(2, 3)))
    assert table.value() == (2, 3) and heard == [False]
    form.set_data("fixed", AtomRows("crystal", rows, marked=(3, 2)))  # the same marks: silent
    form.set_data("fixed", AtomRows("crystal", rows, error="Regra sem efeito"))  # None: kept
    assert table.value() == (2, 3) and heard == [False]


def test_the_fixed_table_in_the_standard_mode(qtbot, make_dialog):
    """R2.1: the relax tab shows the table in the Padrão mode, with the SCF's 28 marked; a hand edit
    survives the mode switch, and a rule of the Avançado mode remakes the marks."""
    dialog = make_dialog("padrao")
    tabs = to_files(qtbot, dialog, "adsorption", scf=SUPERCELL_001, suffix="kao")
    assert tabs.form_shown("relax")
    table = tabs.widget_of("fixed_atoms")
    assert isinstance(table, AtomTable) and tabs.form_of("fixed_atoms").shown("fixed_atoms")
    assert table.headers()[0] == "Fixo" and table.headers()[-1] == "if_pos no SCF"
    assert table.value() == SCF_FIXED and table.table.rowCount() == 68
    assert not tabs.form_of("fix_rule").shown("fix_rule")
    table.checks[9].click()
    assert table.value() == SCF_FIXED[1:]
    dialog.set_mode("avancado")  # the rules show their defaults: nothing to remake
    assert table.value() == SCF_FIXED[1:]
    form = tabs.form_of("fix_rule")
    label = form.rows["fix_rule"][0]
    assert isinstance(label, QLabel) and label.text() == "Regra dos átomos fixos"
    rule = tabs.widget_of("fix_rule")
    assert isinstance(rule, QComboBox)
    rule.setCurrentIndex(rule.findData("nenhum"))
    rule.activated.emit(rule.currentIndex())
    assert table.value() == ()
    rule.setCurrentIndex(rule.findData("do SCF"))
    rule.activated.emit(rule.currentIndex())
    assert table.value() == SCF_FIXED
    type_into(qtbot, tabs.widget_of("fix_fraction"), "2")  # the rule in use ignores it
    assert table.value() == SCF_FIXED
    rule.setCurrentIndex(rule.findData("camada inferior"))
    rule.activated.emit(rule.currentIndex())
    legend = form.rows["fixed_atoms"][1]
    assert isinstance(legend, QLabel)
    assert legend.text() == "A fração fixa da espessura vai de 0 (exclusive) a 1"
    assert table.value() == SCF_FIXED  # kept


RULE_PARAMS = ("fix_fraction", "fix_species", "fix_neighbors")


def pick_rule(tabs, rule: str) -> None:
    combo = tabs.widget_of("fix_rule")
    assert isinstance(combo, QComboBox)
    combo.setCurrentIndex(combo.findData(rule))
    combo.activated.emit(combo.currentIndex())


@pytest.mark.parametrize(
    "type_id, scf", [("slab", BULK), ("supercell", SUPERCELL_001), ("adsorption", SUPERCELL_001)]
)
def test_a_rule_shows_only_its_rows_and_keeps_what_was_typed(qtbot, dialog, type_id, scf):
    tabs = to_files(qtbot, dialog, type_id, scf=scf, suffix="kao")
    form = tabs.form_of("fix_rule")

    def rows() -> set[str]:
        for field_id in RULE_PARAMS:  # the label goes with the widget
            assert len({widget.isHidden() for widget in form.rows[field_id]}) == 1
        return {field_id for field_id in RULE_PARAMS if form.shown(field_id)}

    pick_rule(tabs, "nenhum")
    assert rows() == set()
    pick_rule(tabs, "camada inferior")
    assert rows() == {"fix_fraction"}
    type_into(qtbot, tabs.widget_of("fix_fraction"), "0.3")
    pick_rule(tabs, "espécies e vizinhos")
    assert rows() == {"fix_species", "fix_neighbors"}
    pick_rule(tabs, "camada inferior")
    assert rows() == {"fix_fraction"} and tabs.widget_of("fix_fraction").text() == "0.3"


def test_a_hidden_parameter_says_nothing_to_the_fixed_table(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "adsorption", scf=SUPERCELL_001, suffix="kao")
    legend = tabs.form_of("fixed_atoms").rows["fixed_atoms"][1]
    assert isinstance(legend, QLabel)
    pick_rule(tabs, "camada inferior")
    type_into(qtbot, tabs.widget_of("fix_fraction"), "abc")
    tabs.flush()
    assert legend.text().startswith("Valor inválido em Fração fixa")
    pick_rule(tabs, "nenhum")
    tabs.flush()
    assert not legend.text().startswith("Valor inválido")
    assert tabs.widget_of("fixed_atoms").value() == ()


def test_the_slab_rows_follow_the_molecule_and_complete(qtbot, dialog):
    tabs = to_files(qtbot, dialog, "slab", scf=BULK, suffix="kao")
    form = tabs.form_of("metals")
    assert not form.shown("metals") and not form.shown("ads_distance")
    tabs.widget_of("complete").click()
    assert form.shown("metals")
    field = tabs.widget_of("molecule")
    with qtbot.waitSignal(field.changed, timeout=10_000):
        field.set_path(MOLECULE)
    assert form.shown("ads_distance")
    field.clear()
    assert not form.shown("ads_distance")


def test_unmarking_an_atom_frees_it_in_the_preview(qtbot, dialog, monkeypatch):
    """R2.3: the table is what the input writes; Si 9 unmarked loses its 0 0 0."""
    monkeypatch.setattr(setup_page, "choose_scf", lambda parent, start: MOLECULE)
    tabs = to_files(qtbot, dialog, "adsorption", scf=SUPERCELL_001, suffix="kao")
    field = tabs.widget_of("molecule")
    with qtbot.waitSignal(field.changed, timeout=10_000):
        field.choose_button.click()
    tabs.widget_of("site").checks[43].click()
    tabs.widget_of("remove_h").click()
    assert dialog.create_button.isEnabled(), dialog.create_button.toolTip()

    def row_9() -> list[str]:
        text = tabs.previews["relax"].toPlainText()
        assert text == tabs.plan.by_key("relax").text
        return InputEditor.from_text(text).card_rows("ATOMIC_POSITIONS")[8].split()

    assert row_9()[0] == "Si" and row_9()[4:] == ["0", "0", "0"]
    tabs.widget_of("fixed_atoms").checks[9].click()
    assert row_9()[0] == "Si" and row_9()[4:] == []
    report = tabs.plan.by_key("report").text
    assert "marcados na tabela (1 diferente da regra 'do SCF')" in report
