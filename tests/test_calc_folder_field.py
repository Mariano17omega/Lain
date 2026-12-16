"""Spec 112 R0: a folder field of "Criar cálculo", read in a worker, and the band path a plan fills."""

import threading

import pytest

from qe_studio.core.calc_create.folders import FolderInfo, FolderInputError
from qe_studio.core.calc_create.types import CalcPlan, FormField
from qe_studio.core.calc_create.wannier.sources import BandsSource
from qe_studio.ui.dialogs.calc_create import CalcCreateDialog, folder_field
from qe_studio.ui.dialogs.calc_create import dialog as dialog_module
from qe_studio.ui.dialogs.calc_create.folder_field import READING_FOLDER, FolderField
from qe_studio.ui.dialogs.calc_create.form import FieldForm
from qe_studio.ui.theme.manager import ThemeManager
from test_calc_wannier90 import PATH

from calc_dialog_helpers import to_files
from calc_helpers import JOBS
from conftest import FIXTURES

BANDS = FIXTURES / "qe71_ilite_bands"
ILITE_SCF = FIXTURES / "qe71_ilite_wannier" / "scf.in"


@pytest.fixture
def chosen(monkeypatch):
    """``choose_folder``, patched: the folder it answers (``chosen.path``) and where it opened."""

    def choose(parent, start):
        choose.starts.append(start)
        return choose.path

    choose.path = BANDS
    choose.starts = []
    monkeypatch.setattr(folder_field, "choose_folder", choose)
    return choose


def make_field(qtbot, reader) -> FolderField:
    field = FolderField(FIXTURES, reader, "Pasta")
    qtbot.addWidget(field)
    return field


def pick(qtbot, field: FolderField) -> None:
    with qtbot.waitSignal(field.changed, timeout=10_000):
        field.choose_button.click()


def test_a_folder_is_read_in_a_worker(qtbot, chosen):
    in_worker = []

    def reader(path):
        in_worker.append(threading.current_thread() is not threading.main_thread())
        return FolderInfo(path)

    field = make_field(qtbot, reader)
    pick(qtbot, field)
    assert in_worker == [True] and chosen.starts == [FIXTURES]
    assert field.value() == FolderInfo(BANDS) and field.message.isHidden()
    assert field.edit.text() == str(BANDS) and field.clear_button.isEnabled()


def test_a_refused_folder_shows_why_and_stays_empty(qtbot, chosen):
    def reader(path):
        raise FolderInputError(f"{path.name} não é uma pasta de bandas")

    field = make_field(qtbot, reader)
    pick(qtbot, field)
    assert field.value() is None and not field.message.isHidden()
    assert field.message.text() == "qe71_ilite_bands não é uma pasta de bandas"


def test_an_unexpected_failure_is_said_and_logged(qtbot, chosen, caplog):
    def reader(path):
        raise RuntimeError("quebrou")

    field = make_field(qtbot, reader)
    pick(qtbot, field)
    assert field.value() is None
    assert field.message.text() == "Não foi possível ler a pasta: quebrou"
    assert "folder: reading a folder for a new calculation failed" in caplog.text


def test_limpar_empties_the_field(qtbot, chosen):
    field = make_field(qtbot, FolderInfo)
    pick(qtbot, field)
    with qtbot.waitSignal(field.changed):
        field.clear_button.click()
    assert field.value() is None and field.edit.text() == ""
    assert not field.clear_button.isEnabled()


def test_the_form_holds_nothing_while_the_folder_is_read(qtbot, chosen):
    release, started = threading.Event(), threading.Event()

    def slow(path):
        started.set()
        release.wait(5)
        return FolderInfo(path)

    form = FieldForm(  # started at the SCF's folder: the folder dialog opens at its parent
        ThemeManager("dark"),
        [FormField("dir", "Pasta", "folder", data=slow)],
        start=FIXTURES / "scf_folder",
    )
    qtbot.addWidget(form)
    field = form.widgets["dir"]
    assert isinstance(field, FolderField)
    with qtbot.waitSignal(form.reading_started):
        field.choose_button.click()
    assert started.wait(5) and form.reading and field.message.text() == READING_FOLDER
    assert form.values()["dir"] is None
    with qtbot.waitSignal(form.changed, timeout=10_000):
        release.set()
    assert not form.reading and form.values()["dir"] == FolderInfo(BANDS)
    assert chosen.starts == [FIXTURES]


def test_an_auto_band_path_shows_the_plans_until_it_is_edited(qtbot):
    form = FieldForm(
        ThemeManager("dark"), [FormField("kpath", "Caminho", "kpath", auto=True, hint="vazio")]
    )
    qtbot.addWidget(form)
    editor = form.kpath_editor
    assert editor is not None and not editor.restore_button.isHidden()
    plan = CalcPlan((), auto={"kpath": PATH})
    with qtbot.assertNotEmitted(form.changed):
        form.show_plan(plan)
    assert editor.value() == PATH and form.values()["kpath"] is None  # shown, not typed
    with qtbot.waitSignal(form.changed):
        editor.text_box.setPlainText("0 0")  # a line half typed is already the user's
    form.show_plan(plan)
    assert editor.text_box.toPlainText() == "0 0"  # a new plan does not undo the edit
    assert form.values()["kpath"].problems()[0].startswith("Linha 1: ")
    with qtbot.waitSignal(form.changed):
        editor.text_box.setPlainText("0 0 0 1 ! G\n0.5 0 0 1 ! X")  # an edit fixes the path
    assert form.values()["kpath"] == editor.value() and editor.value().breaks == frozenset({0})
    form.show_plan(plan)
    assert editor.value().breaks == frozenset({0})
    with qtbot.waitSignal(form.changed):
        editor.restore_button.click()
    assert form.values()["kpath"] is None and editor.value().points == ()
    form.show_plan(plan)
    assert editor.value() == PATH
    form.show_plan(CalcPlan(()))  # nothing computed any more: the shown path goes
    assert editor.value().points == ()


def test_the_window_fills_the_win_from_the_bands_folder(qtbot, tmp_path, chosen, monkeypatch):
    monkeypatch.setattr(dialog_module, "ask_discard", lambda parent: True)
    place = tmp_path / "proj"
    place.mkdir()
    dialog = CalcCreateDialog(ThemeManager("dark"), place, place, JOBS)
    dialog.show()
    try:
        tabs = to_files(qtbot, dialog, "wannier90", scf=ILITE_SCF, suffix="x")
        field = tabs.widget_of("bands_dir")
        assert isinstance(field, FolderField)
        pick(qtbot, field)
        assert isinstance(field.value(), BandsSource)
        qtbot.waitUntil(lambda: tabs.plan.auto.get("boltz_mu_min") == -2.028, timeout=10_000)
        editor = tabs.form_of("kpath").kpath_editor
        assert editor is not None and [p.label for p in editor.value().points] == [
            "G",
            "Z",
            "C2",
            "Y2",
            "G",
        ]
        assert tabs.widget_of("boltz_mu_min").text() == "-2.028"
        assert "geracao.md" in tabs.files_view.names()
    finally:
        dialog.close()
