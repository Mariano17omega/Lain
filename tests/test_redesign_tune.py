"""The tuning panel of the redesign (spec 132): section icons, changed fields and "Restaurar" per
section, the ⓘ and the footer."""

import yaml
from PyQt6.QtWidgets import QDoubleSpinBox, QScrollArea

import test_plot_workflow
import test_wannier_panel
from figure_tab_helpers import open_figure
from qe_studio.core.plotting.plot_file import plot_file_path
from qe_studio.ui.widgets.plot.param_widgets import Section
from test_grid_workflow import generate as generate_grid
from test_grid_workflow import plot
from test_plot_workflow import generate

no_dialogs = test_plot_workflow.no_dialogs  # fixtures of those files
proj = test_wannier_panel.proj


def sections(body) -> dict[str, Section]:
    found = body.findChildren(Section)
    return {s.id: s for s in found}


def spin(body, label: str) -> QDoubleSpinBox:
    return next(w for w in body.findChildren(QDoubleSpinBox) if w.accessibleName() == label)


def dotted(body) -> set[str]:
    return {name for name, label in body.marks.labels.items() if label.changed}


def stored(folder) -> dict:
    return yaml.safe_load(plot_file_path(folder, "bands").read_text())["params"]


def test_the_sections_of_bands_have_their_icons(qtbot, main_window, demo_project, no_dialogs):
    generate(qtbot, main_window, demo_project / "03_bands", auto_export=False)
    found = main_window.params.body.findChildren(Section)
    icons = {s.id: s.icon_name for s in found}
    assert icons["files"] == "description" and icons["energy"] == "monitoring"
    assert icons["x_axis"] == "analytics" and icons["style"] == "edit"
    assert icons["legend"] == "view_list" and icons["figure"] == "image"
    assert icons["export"] == "download"
    ids = [s.id for s in found]
    order = ["files", "energy", "x_axis", "style", "legend", "figure", "export"]
    assert [i for i in ids if i in order] == order


def test_a_changed_field_and_the_restore_of_its_section(
    qtbot, main_window, demo_project, no_dialogs
):
    window = main_window
    folder = demo_project / "03_bands"
    session = generate(qtbot, window, folder, auto_export=False)
    body = window.params.body
    energy = body.marks.headers["energy"]
    assert not dotted(body) and energy.count.isHidden() and energy.restore.isHidden()

    window.params.set_param("background", "#000000")
    spin(body, "E máx").setValue(4.0)
    assert dotted(body) == {"emax", "background"}
    assert energy.count.text() == "1" and not energy.restore.isHidden()
    assert energy.restore.text() == "Restaurar"
    window.plot_settings.flush_now()

    energy.restore.click()
    assert session.params.emax == 5.0 and spin(body, "E máx").value() == 5.0
    assert dotted(body) == {"background"}
    assert energy.count.isHidden() and energy.restore.isHidden()
    window.plot_settings.flush_now()
    assert stored(folder)["emax"] == 5.0 and stored(folder)["background"] == "#000000"
    figure = window.current_plot().figure
    qtbot.waitUntil(lambda: figure.axes[0].get_ylim() == (-5.0, 5.0), timeout=3000)


def test_a_stored_plot_opens_with_its_changes_marked(
    qtbot, window_factory, demo_project, no_dialogs
):
    folder = demo_project / "03_bands"
    window = window_factory()
    generate(qtbot, window, folder, auto_export=False)
    window.params.set_param("emax", 4.0)
    window.plot_settings.flush_now()
    window.close()

    window = window_factory()
    generate(qtbot, window, folder, auto_export=False)
    body = window.params.body
    assert dotted(body) == {"emax"} and body.marks.headers["energy"].count.text() == "1"


def test_the_footer_stays_below_the_scroll(qtbot, main_window, demo_project, no_dialogs):
    window = main_window
    assert window.params.footer.isHidden()
    generate(qtbot, window, demo_project / "03_bands", auto_export=False)
    window.set_left_mode("params")
    footer = window.params.footer
    assert footer.restore_button.isVisible() and footer.export_button.isVisible()
    assert "bands.plot" in footer.restore_button.toolTip()
    scroll = window.params.body.parent()
    while not isinstance(scroll, QScrollArea):
        scroll = scroll.parent()
    assert not scroll.isAncestorOf(footer)
    with qtbot.waitSignal(window.export_finished, timeout=10_000):
        footer.export_button.click()


def test_a_field_explained_by_a_tooltip_has_an_info_icon(qtbot, main_window, proj):
    open_figure(qtbot, main_window, proj / "7_w90", "w90_sigma")
    labels = main_window.params.body.marks.labels.values()
    label = next(x for x in labels if x.text.text() == "Corrigir pelo volume do bulk")
    assert label.info is not None and not label.info.pixmap().isNull()
    assert label.info.toolTip() == label.text.toolTip() != ""
    plain = next(x for x in labels if x.text.text() == "Título")
    assert plain.info is None


def test_a_grid_has_only_export_and_no_marks(qtbot, main_window, demo_project):
    plot(qtbot, main_window, demo_project / "03_bands")
    plot(qtbot, main_window, demo_project / "01_relax")
    generate_grid(qtbot, main_window)
    footer = main_window.params.footer
    assert footer.restore_button.isHidden() and not footer.export_button.isHidden()
    body = main_window.params.body
    main_window.params.set_param("font_size", 14.0)
    assert not body.marks.headers and not dotted(body)
