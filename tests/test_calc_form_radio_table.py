"""Spec 142 R1, R2: a ``choice`` drawn as radio buttons and a read-only ``table`` field of "Criar cálculo",
and the window that shows the orbitals of the PDOS under the third radio button."""

import pytest
from PyQt6.QtCore import Qt

from qe_studio import i18n
from qe_studio.core.calc_create.types import CalcPlan, FieldTable, FormField
from qe_studio.core.calc_create.types.wannier90_fields import PDOS, PROJECTIONS, RANDOM, SCDM
from qe_studio.core.calc_create.wannier.sources import PdosSource
from qe_studio.ui.dialogs.calc_create import CalcCreateDialog, folder_field
from qe_studio.ui.dialogs.calc_create import dialog as dialog_module
from qe_studio.ui.dialogs.calc_create.field_table import FieldTableView
from qe_studio.ui.dialogs.calc_create.folder_field import FolderField
from qe_studio.ui.dialogs.calc_create.form import FieldForm
from qe_studio.ui.dialogs.calc_create.radio_choice import RadioChoice
from qe_studio.ui.theme.manager import ThemeManager

from calc_dialog_helpers import to_files
from calc_helpers import JOBS
from conftest import FIXTURES

CHOICES = ("Um", "Dois", "Três")
RADIO = FormField("modo", "Modo", "choice", "Um", choices=CHOICES, radio=True, tooltip="dica")
TABLE = FormField("tabela", "Tabela", "table", auto=True, tooltip="só leitura")


@pytest.fixture
def form(qtbot):
    form = FieldForm(ThemeManager("dark"), [RADIO, TABLE])
    qtbot.addWidget(form)
    return form


def test_a_radio_choice_holds_its_token(qtbot, form):
    radios = form.widgets["modo"]
    assert isinstance(radios, RadioChoice)
    assert list(radios.buttons) == list(CHOICES) and form.values()["modo"] == "Um"
    with qtbot.waitSignal(form.changed) as signal:
        radios.buttons["Três"].click()
    assert signal.args == [True] and form.values()["modo"] == "Três"


def test_a_choice_the_type_turns_off_says_why(qtbot, form):
    radios = form.widgets["modo"]
    assert isinstance(radios, RadioChoice)
    radios.buttons["Dois"].setChecked(True)
    with qtbot.assertNotEmitted(form.changed):
        form.set_data("modo", {"Dois": "sem PDOS"})
    button = radios.buttons["Dois"]
    assert not button.isEnabled() and button.toolTip() == "sem PDOS" and radios.reason("Dois")
    assert form.values()["modo"] == "Dois"  # still chosen: the plan's error says why
    form.set_data("modo", {})
    assert button.isEnabled() and button.toolTip() == "dica" and radios.reason("Dois") == ""


def test_a_table_shows_what_the_plan_computed(qtbot, form):
    view = form.widgets["tabela"]
    assert isinstance(view, FieldTableView)
    assert "tabela" not in form.values()  # never typed
    table = FieldTable(("Espécie", "Funções"), (("O", "144"), ("Hg", "5")))
    with qtbot.assertNotEmitted(form.changed):
        form.show_plan(CalcPlan((), auto={"tabela": table}))
    assert view.rows() == [("O", "144"), ("Hg", "5")]
    assert view.horizontalHeaderItem(1).text() == "Funções"
    item = view.item(0, 1)
    assert item is not None and item.textAlignment() & Qt.AlignmentFlag.AlignRight
    form.show_plan(CalcPlan(()))
    assert view.rows() == []


def test_the_window_shows_the_orbitals_under_the_third_radio(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(dialog_module, "ask_discard", lambda parent: True)
    monkeypatch.setattr(
        folder_field, "choose_folder", lambda parent, start: FIXTURES / "qe71_ilite_pdos"
    )
    place = tmp_path / "proj"
    place.mkdir()
    dialog = CalcCreateDialog(ThemeManager("dark"), place, place, JOBS)
    dialog.show()
    try:
        tabs = to_files(
            qtbot, dialog, "wannier90", scf=FIXTURES / "qe71_ilite_wannier" / "scf.in", suffix="x"
        )
        radios = tabs.widget_of(PROJECTIONS)
        assert isinstance(radios, RadioChoice) and radios.value() == RANDOM
        view = tabs.widget_of("pdos_orbitals")
        assert isinstance(view, FieldTableView) and view.isHidden()
        assert tabs.widget_of("scdm_mu").isHidden()
        radios.buttons[SCDM].click()
        assert not tabs.widget_of("scdm_mu").isHidden() and view.isHidden()
        radios.buttons[PDOS].click()
        assert not view.isHidden() and tabs.widget_of("scdm_mu").isHidden()
        field = tabs.widget_of("pdos_dir")
        assert isinstance(field, FolderField)
        with qtbot.waitSignal(field.changed, timeout=10_000):
            field.choose_button.click()
        assert isinstance(field.value(), PdosSource)
        qtbot.waitUntil(lambda: bool(view.rows()), timeout=10_000)
        assert [row[:2] for row in view.rows()] == [("O", "p"), ("C", "p"), ("Hg", "d")]
        assert tabs.plan.auto["num_wann"] == 152
        assert "Hg: d" in tabs.plan.by_key("win").text
    finally:
        dialog.close()


def test_the_radios_show_their_choices_in_english(qtbot):
    """The tokens stay Portuguese (the value); the button shows the message (spec 142, as the combo)."""
    i18n.install("en")
    try:
        radios = RadioChoice((RANDOM, SCDM, PDOS), RANDOM)
        qtbot.addWidget(radios)
        assert [b.text() for b in radios.buttons.values()] == [
            "Random (random)",
            "SCDM (auto_projections)",
            "PDOS orbitals",
        ]
        radios.buttons[PDOS].click()
        assert radios.value() == PDOS
    finally:
        i18n.install("pt")
