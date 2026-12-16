"""The dialogs of spec 114: "Pastas do Wannier90" (R3.2) and "Quais gráficos?" (R4.3)."""

from __future__ import annotations

import shutil

import pytest

from qe_studio.core.calculations.wannier90.figure_sources import (
    CHOSEN,
    FINGERPRINT,
    Resolved,
    SourcePlan,
)
from qe_studio.core.calculations.wannier90.kappa_layer import only_2d, recommend_2d
from qe_studio.core.qe.wannier90.sources import Sources
from qe_studio.ui.dialogs.choose_figures import ChooseFiguresDialog
from qe_studio.ui.dialogs.wannier_sources import NO_THERMO_PW, WannierSourcesDialog
from qe_studio.ui.theme.manager import ThemeManager
from qe_studio.ui.widgets.callout import Callout

from wannier_helpers import wannier_project


@pytest.fixture
def proj(tmp_path):
    return wannier_project(tmp_path / "raiz")


@pytest.fixture
def theme(qapp):
    manager = ThemeManager("dark")
    manager.apply()
    yield manager
    manager.set_font_scale(1.0)  # the scale is global


def plan_of(proj, surface=True, declined=frozenset()) -> SourcePlan:
    """Bands from the fingerprint, PDOS chosen before, no thermo_pw."""
    sources = Sources(bands=proj / "5_bands", pdos=proj / "3_pdos")
    origins = {"bands": FINGERPRINT, "pdos": CHOSEN}
    return SourcePlan(proj / "7_w90", Resolved(sources, origins, declined), surface)


def test_each_row_says_where_its_path_came_from(qtbot, proj, theme):
    dialog = WannierSourcesDialog(plan_of(proj), theme)
    qtbot.addWidget(dialog)
    assert list(dialog.fields) == ["bands", "pdos", "thermo_pw", "bulk_scf"]
    assert dialog.fields["thermo_pw"].row.label == "Pasta do thermo_pw"
    assert dialog.fields["bands"].hint.text() == "do fingerprint.md"
    assert dialog.fields["pdos"].hint.text() == "escolhida antes"
    assert dialog.fields["thermo_pw"].edit.text() == ""
    assert dialog.plot_button.isEnabled()


def test_the_intro_is_a_callout_and_the_empty_thermo_pw_row_warns(qtbot, proj, theme):
    dialog = WannierSourcesDialog(plan_of(proj), theme)
    qtbot.addWidget(dialog)
    dialog.show()
    callout = dialog.findChild(Callout)
    assert callout is not None and callout.level == "info"
    assert "fingerprint.md não é alterado" in callout.label.text()
    warning = dialog.warnings["thermo_pw"]
    assert warning.isVisible() and warning.text() == NO_THERMO_PW
    assert warning.text() == "Sem ela: κ_L, ZT total e ZT total × T não são gerados."
    dialog.fields["thermo_pw"].show_known(proj / "thermo", "")
    dialog._update()
    assert not warning.isVisible()


def test_a_wrong_folder_blocks_plotar_until_a_right_one(qtbot, proj, theme, monkeypatch):
    dialog = WannierSourcesDialog(plan_of(proj), theme)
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


def test_plotar_keeps_the_choices_and_the_rows_left_empty(qtbot, proj, theme):
    dialog = WannierSourcesDialog(plan_of(proj), theme)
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
    assert answer.declined == {"bulk_scf"} and answer.use_2d is False


def test_clearing_a_fingerprint_row_leaves_it_out(qtbot, proj, theme):
    plan = plan_of(proj, surface=False, declined=frozenset({"bulk_scf"}))
    dialog = WannierSourcesDialog(plan, theme)
    qtbot.addWidget(dialog)
    assert "bulk_scf" not in dialog.fields  # only a surface needs the bulk's SCF
    assert dialog.box_2d is None  # nor "Usar aproximação 2D"
    dialog.fields["bands"].clear_button.click()
    dialog.plot_button.click()
    answer = dialog.answer
    assert answer is not None and "bands" not in answer.sources.mapping()
    assert answer.declined == {"bands", "thermo_pw", "bulk_scf"}


def test_the_2d_box_starts_off_with_the_advice_and_is_answered(qtbot, proj, theme):
    dialog = WannierSourcesDialog(plan_of(proj), theme)
    qtbot.addWidget(dialog)
    dialog.show()
    box = dialog.box_2d
    assert box is not None and box.text() == "Usar aproximação 2D"
    assert box.isEnabled() and not box.isChecked()
    assert not dialog.advice_2d.isVisible()  # no thermo_pw yet: its own line says what is lost
    thermo = dialog.fields["thermo_pw"]
    thermo.set_path(proj / "thermo")
    qtbot.waitUntil(lambda: dialog.advice_2d.isVisible(), timeout=10_000)
    assert dialog.advice_2d.text() == (
        f"{recommend_2d()} Se ela não puder ser calculada, a figura diz o motivo e usa o κ_L do bulk."
    )
    box.click()
    assert box.isChecked() and not dialog.advice_2d.isVisible()
    dialog.plot_button.click()
    assert dialog.answer is not None and dialog.answer.use_2d is True


def test_with_a_layers_thermo_pw_the_box_is_checked_and_fixed(qtbot, proj, theme):
    folder = proj / "thermo_layer"
    shutil.copytree(proj / "thermo", folder)
    (folder / "scf-base.in").unlink()
    shutil.copy(proj / "7_w90" / "scf.in", folder / "scf.in")
    dialog = WannierSourcesDialog(plan_of(proj), theme)
    qtbot.addWidget(dialog)
    dialog.show()
    thermo = dialog.fields["thermo_pw"]
    thermo.set_path(folder)
    qtbot.waitUntil(lambda: thermo.value() == folder, timeout=10_000)
    box = dialog.box_2d
    assert box is not None and box.isChecked() and not box.isEnabled()
    assert dialog.only_2d.isVisible() and dialog.only_2d.text() == only_2d()
    assert not dialog.advice_2d.isVisible()
    thermo.set_path(proj / "thermo")  # back to the bulk: the user's choice again
    qtbot.waitUntil(lambda: thermo.value() == proj / "thermo", timeout=10_000)
    assert box.isEnabled() and not box.isChecked()
    thermo.set_path(folder)
    qtbot.waitUntil(lambda: thermo.value() == folder, timeout=10_000)
    dialog.plot_button.click()
    assert dialog.answer is not None and dialog.answer.use_2d is None


def test_cancelar_answers_nothing(qtbot, proj, theme):
    dialog = WannierSourcesDialog(plan_of(proj), theme)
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
