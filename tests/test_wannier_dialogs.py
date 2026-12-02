"""The dialogs of spec 114: "Pastas do Wannier90" (R3.2) and "Quais gráficos?" (R4.3)."""

from __future__ import annotations

import pytest

from qe_studio.core.calculations.wannier90.figure_sources import (
    CHOSEN,
    FINGERPRINT,
    Resolved,
    SourcePlan,
)
from qe_studio.core.qe.wannier90.sources import Sources
from qe_studio.ui.dialogs.choose_figures import ChooseFiguresDialog
from qe_studio.ui.dialogs.wannier_sources import WannierSourcesDialog

from wannier_helpers import wannier_project


@pytest.fixture
def proj(tmp_path):
    return wannier_project(tmp_path / "raiz")


def plan_of(proj, surface=True, declined=frozenset()) -> SourcePlan:
    """Bands from the fingerprint, PDOS chosen before, no thermo_pw."""
    sources = Sources(bands=proj / "5_bands", pdos=proj / "3_pdos")
    origins = {"bands": FINGERPRINT, "pdos": CHOSEN}
    return SourcePlan(proj / "7_w90", Resolved(sources, origins, declined), surface)


def test_each_row_says_where_its_path_came_from(qtbot, proj):
    dialog = WannierSourcesDialog(plan_of(proj))
    qtbot.addWidget(dialog)
    assert list(dialog.fields) == ["bands", "pdos", "thermo_pw", "thermo_layer", "bulk_scf"]
    assert dialog.fields["thermo_layer"].row.label == "Pasta do thermo_pw (camada 2D)"
    assert dialog.fields["bands"].hint.text() == "do fingerprint.md"
    assert dialog.fields["pdos"].hint.text() == "escolhida antes"
    assert dialog.fields["thermo_pw"].edit.text() == ""
    assert dialog.plot_button.isEnabled()


def test_a_wrong_folder_blocks_plotar_until_a_right_one(qtbot, proj, monkeypatch):
    dialog = WannierSourcesDialog(plan_of(proj))
    qtbot.addWidget(dialog)
    field = dialog.fields["thermo_pw"]
    field.set_path(proj / "5_bands")
    qtbot.waitUntil(lambda: not field.reading, timeout=10_000)
    assert field.message.text() == "5_bands não tem thermo_control"
    assert not dialog.plot_button.isEnabled()
    picked = proj / "thermo"
    monkeypatch.setattr("qe_studio.ui.dialogs.wannier_sources.choose_path", lambda *a: picked)
    field.choose_button.click()
    qtbot.waitUntil(lambda: field.value() == picked, timeout=10_000)
    assert dialog.plot_button.isEnabled() and field.message.text() == ""


def test_plotar_keeps_the_choices_and_the_rows_left_empty(qtbot, proj):
    dialog = WannierSourcesDialog(plan_of(proj))
    qtbot.addWidget(dialog)
    thermo = dialog.fields["thermo_pw"]
    thermo.set_path(proj / "thermo")
    qtbot.waitUntil(lambda: thermo.value() is not None, timeout=10_000)
    dialog.plot_button.click()
    answer = dialog.answer
    assert answer is not None
    assert answer.sources.mapping() == {
        "bands": proj / "5_bands",
        "pdos": proj / "3_pdos",
        "thermo_pw": proj / "thermo",
    }
    # The fingerprint's row follows the file; the others are the user's.
    assert answer.chosen == {"pdos": proj / "3_pdos", "thermo_pw": proj / "thermo"}
    assert answer.declined == {"thermo_layer", "bulk_scf"}


def test_clearing_a_fingerprint_row_leaves_it_out(qtbot, proj):
    dialog = WannierSourcesDialog(plan_of(proj, surface=False, declined=frozenset({"bulk_scf"})))
    qtbot.addWidget(dialog)
    assert "bulk_scf" not in dialog.fields  # only a surface needs the bulk's SCF
    assert "thermo_layer" not in dialog.fields  # nor the 2D layer's thermo_pw (spec 123)
    dialog.fields["bands"].clear_button.click()
    dialog.plot_button.click()
    answer = dialog.answer
    assert answer is not None and "bands" not in answer.sources.mapping()
    assert answer.declined == {"bands", "thermo_pw", "bulk_scf"}


def test_cancelar_answers_nothing(qtbot, proj):
    dialog = WannierSourcesDialog(plan_of(proj))
    qtbot.addWidget(dialog)
    dialog.reject()
    assert dialog.answer is None


def test_the_figures_that_cannot_open_are_disabled_with_the_reason(qtbot):
    figures = [
        ("w90_bands", "Bandas", ""),
        ("w90_sigma", "σ", ""),
        ("w90_zt", "ZT total", "Sem a pasta do thermo_pw"),
    ]
    dialog = ChooseFiguresDialog(figures, ["w90_sigma", "w90_zt"])
    qtbot.addWidget(dialog)
    zt = dialog.boxes["w90_zt"]
    assert not zt.isEnabled() and not zt.isChecked() and zt.toolTip() == "Sem a pasta do thermo_pw"
    assert [k for k, box in dialog.boxes.items() if box.isChecked()] == ["w90_sigma"]
    dialog.boxes["w90_sigma"].setChecked(False)
    assert not dialog.plot_button.isEnabled()  # nothing to open
    dialog._set_all(True)
    dialog.plot_button.click()
    assert dialog.chosen == ["w90_bands", "w90_sigma"]
