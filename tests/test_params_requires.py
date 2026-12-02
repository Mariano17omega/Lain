"""A field that needs another one on (``ParamField.requires``) is disabled in the panel while it
is off, and says what to turn on: the gap in the legend needs the legend. A field another one turns
off (``ParamField.disabled_by``, spec 123) is disabled while that one is on, with its hint."""

import shutil
from dataclasses import replace

import pytest
from PyQt6.QtWidgets import QCheckBox, QComboBox

from qe_studio.core.calculations.bands.gap import NO_GAP_NOTE
from qe_studio.ui.widgets.plot.params_body import ParamsBody
from test_plot_workflow_unit import rig  # noqa: F401

from conftest import FIXTURES

GAP_LABEL = "Gap de energia na legenda"
METHOD_LABEL = "Método do gap"


def checkbox(body, label):
    (box,) = [c for c in body.findChildren(QCheckBox) if c.accessibleName() == label]
    return box


def combo(body, label):
    (box,) = [c for c in body.findChildren(QComboBox) if c.accessibleName() == label]
    return box


@pytest.fixture
def body(qtbot, rig, tmp_path):  # noqa: F811
    folder = tmp_path / "project" / "si"
    shutil.copytree(FIXTURES / "si_bands", folder)
    rig.generate(qtbot, folder)
    return rig.params.body


def test_the_gap_is_disabled_while_the_legend_is_hidden(body):
    gap = checkbox(body, GAP_LABEL)
    assert body.session.params.show_legend is False
    assert not gap.isEnabled()
    assert "Ligue “Mostrar legenda”" in gap.toolTip()
    assert "CBM − VBM" in gap.toolTip()  # the field's own tooltip stays


def test_turning_the_legend_on_and_off_enables_and_disables_it(body):
    gap = checkbox(body, GAP_LABEL)
    checkbox(body, "Mostrar legenda").setChecked(True)
    assert gap.isEnabled() and "Ligue" not in gap.toolTip()
    checkbox(body, "Mostrar legenda").setChecked(False)
    assert not gap.isEnabled()


def test_a_value_pushed_into_the_panel_updates_the_gate(body):
    gap = checkbox(body, GAP_LABEL)
    body.session.params.show_legend = True  # e.g. restored defaults, or a reloaded .plot
    body.refresh_values()
    assert gap.isEnabled()


def test_the_gap_in_the_legend_shows_once_the_legend_is_on(qtbot, rig, body):  # noqa: F811
    view = rig.workflow.current_plot()
    checkbox(body, "Mostrar legenda").setChecked(True)
    checkbox(body, GAP_LABEL).setChecked(True)

    def legend_texts():
        legend = view.figure.axes[0].get_legend()
        return [] if legend is None else [t.get_text() for t in legend.get_texts()]

    qtbot.waitUntil(lambda: any(t.startswith("$E_{gap}$") for t in legend_texts()), timeout=5_000)


def test_a_metal_with_the_gap_asked_shows_the_note_in_the_panel(qtbot, rig, tmp_path):  # noqa: F811
    folder = tmp_path / "project" / "al"
    shutil.copytree(FIXTURES / "al_bands", folder)
    rig.generate(qtbot, folder)
    body = rig.params.body
    checkbox(body, "Mostrar legenda").setChecked(True)
    checkbox(body, GAP_LABEL).setChecked(True)
    qtbot.waitUntil(lambda: NO_GAP_NOTE in body.notes.text(), timeout=5_000)
    assert body.notes.isVisible() or not body.isVisible()  # shown as a ⚠ line under the readout


def test_the_gap_method_needs_the_gap_in_the_legend(qtbot, rig, body):  # noqa: F811
    """Spec 34: the method is disabled, and does nothing, while the gap is not in the legend."""
    method = combo(body, METHOD_LABEL)
    assert not method.isEnabled()
    assert "Ligue “Gap de energia na legenda”" in method.toolTip()
    assert "Maior intervalo na janela" in method.toolTip()  # the field's own tooltip stays
    checkbox(body, "Mostrar legenda").setChecked(True)
    checkbox(body, GAP_LABEL).setChecked(True)
    assert method.isEnabled()
    method.setCurrentIndex(method.findText("HOMO/LUMO do SCF"))
    assert body.session.params.gap_method == "homo_lumo"
    qtbot.waitUntil(lambda: "E_gap (HOMO/LUMO) = 0.504 eV" in body.readout.text(), timeout=5_000)


def test_a_field_another_turns_off_is_disabled_with_its_hint(qtbot, body, monkeypatch):
    session = body.session
    module = type(session.module)
    hint = "Com a legenda, este campo não vale"
    gated = [
        replace(f, requires="", disabled_by="show_legend", disabled_hint=hint)
        if f.label == GAP_LABEL
        else f
        for f in module.param_schema(session.module, session.dataset)
    ]
    monkeypatch.setattr(module, "param_schema", lambda self, dataset: gated)
    other = ParamsBody(body.theme, session)
    qtbot.addWidget(other)
    gap = checkbox(other, GAP_LABEL)
    assert session.params.show_legend is False and gap.isEnabled()
    assert hint not in gap.toolTip()
    checkbox(other, "Mostrar legenda").setChecked(True)
    assert not gap.isEnabled() and gap.toolTip().startswith(hint)
    assert "CBM − VBM" in gap.toolTip()  # the field's own tooltip stays
    checkbox(other, "Mostrar legenda").setChecked(False)
    assert gap.isEnabled()
