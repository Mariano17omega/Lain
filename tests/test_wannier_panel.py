"""The panel of the Wannier90 figures (spec 121), in the window: the title and the other values left
automatic shown in their fields (and still automatic until edited), "Tipo de gráfico", the
figure "Gerar Plot" makes of the selected Wannier90 folder, kept in ``.lain/``, and the section
"κ_L (Slack)" with "Salvar grandezas" (spec 122).

The tree is the fixtures' slab inside the window's root, with its ``fingerprint.md``
(``wannier_helpers``) and the 2D layer's folder left empty: no dialog asks for the other folders.
"""

from __future__ import annotations

import pytest
from PyQt6.QtGui import QStandardItemModel
from PyQt6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QLineEdit, QPushButton, QWidget

from qe_studio.core.calculations import module_for
from qe_studio.core.plotting.plot_file import read_plot_file
from qe_studio.core.plotting.style import figure_style
from qe_studio.ui.widgets.plot.param_widgets import SeriesList
from qe_studio.ui.widgets.plot.plot_view import PlotView

from wannier_helpers import decline_layer, wannier_project, write_fingerprint

FIGURES = module_for("wannier90").figures
WAIT_MS = 30_000


@pytest.fixture
def proj(demo_project, main_window):
    proj = wannier_project(demo_project)
    write_fingerprint(proj / "7_w90")
    decline_layer(main_window.memory, proj / "7_w90")  # the slab has boltz_2d_dir (spec 123)
    return proj


def figures_open(window) -> list[str]:
    views = (w for __, w in window.workspace.items() if isinstance(w, PlotView))
    return sorted(view.session.kind for view in views if view.session.kind in FIGURES)


def open_figure(qtbot, window, folder, kind: str) -> None:
    """Only ``kind``, as "Tipo de gráfico" makes "Gerar Plot" do."""
    window.memory.set_figure_choice(folder, kind)
    window.generate_plot_for(folder, auto_export=False)
    qtbot.waitUntil(lambda: figures_open(window) == [kind], timeout=WAIT_MS)
    qtbot.waitUntil(lambda: window.current_plot().session.kind == kind, timeout=WAIT_MS)


def figure_section(qtbot, window, folder):
    """Select ``folder`` in the tree and wait for "Tipo de gráfico" (built the first time)."""
    window.explorer.folder_selected.emit(folder)

    def shown() -> bool:
        section = window.params.figure_choice
        return section is not None and not section.isHidden()

    qtbot.waitUntil(shown, timeout=WAIT_MS)
    return window.params.figure_choice


def field(body, label: str, kind: type = QWidget):
    return next(w for w in body.findChildren(kind) if w.accessibleName() == label)


# -- the values left automatic --------------------------------------------------------------------
def test_the_title_field_shows_the_automatic_title_and_follows_it(qtbot, main_window, proj):
    folder = proj / "7_w90"
    open_figure(qtbot, main_window, folder, "w90_sigma")
    session = main_window.current_plot().session
    edit = field(main_window.params.body, "Título", QLineEdit)
    assert edit.text() == "Condutividade elétrica (σ) — T = 300 K, τ = 1 fs"
    edit.editingFinished.emit()  # left as shown: still automatic
    assert session.params.title == ""
    main_window.params.set_param("temperatures", "100, 300")
    assert edit.text() == "Condutividade elétrica (σ) — τ = 1 fs"  # one panel per diagonal
    edit.setText("Ilita (001): σ")
    edit.editingFinished.emit()
    assert session.params.title == "Ilita (001): σ"
    view = main_window.current_plot()
    qtbot.waitUntil(lambda: view.figure.get_suptitle() == "Ilita (001): σ", timeout=WAIT_MS)
    main_window.plot_settings.flush_now()
    stored, __ = read_plot_file(folder, "w90_sigma")
    assert stored["title"] == "Ilita (001): σ"
    edit.setText("")
    edit.editingFinished.emit()
    assert session.params.title == "" and edit.text().startswith("Condutividade elétrica (σ)")


def test_the_mu_window_left_automatic_shows_the_ends_of_the_grid(qtbot, main_window, proj):
    open_figure(qtbot, main_window, proj / "7_w90", "w90_seebeck")
    session = main_window.current_plot().session
    row = field(main_window.params.body, "μ − E_F mín")
    spin, auto = row.findChild(QDoubleSpinBox), row.findChild(QCheckBox)
    assert auto.isChecked() and not spin.isEnabled()
    assert spin.value() == pytest.approx(-1.5, abs=1e-3)
    auto.setChecked(False)  # unchecking starts from what the figure showed
    assert session.params.mu_min == pytest.approx(-1.5, abs=1e-3)


def test_the_dft_color_left_empty_shows_the_text_color(qtbot, main_window, proj):
    open_figure(qtbot, main_window, proj / "7_w90", "w90_bands")
    session = main_window.current_plot().session
    edit = field(main_window.params.body, "Cor do DFT").findChild(QLineEdit)
    assert edit.text() == figure_style(session.params.background).text
    edit.editingFinished.emit()
    assert session.params.dft_color == ""  # untouched: still the text's, whatever the background


# -- "Outra direção" (spec 124) -------------------------------------------------------------------
def test_the_direction_box_turns_on_n_and_off_the_panels_and_components(qtbot, main_window, proj):
    open_figure(qtbot, main_window, proj / "7_w90", "w90_sigma")
    session = main_window.current_plot().session
    body = main_window.params.body
    box = field(body, "Outra direção", QCheckBox)
    n_x, n_y = field(body, "n_x"), field(body, "n_y")
    panels = field(body, "Painéis", QComboBox)
    (series,) = body.findChildren(SeriesList)
    assert not [w for w in body.findChildren(QWidget) if w.accessibleName() == "n_z"]  # the slab
    assert not box.isChecked() and box.toolTip().startswith("Cada tensor ao longo de n")
    assert not n_x.isEnabled() and not n_y.isEnabled()
    assert panels.isEnabled() and series.isEnabled()
    title = field(body, "Título", QLineEdit)
    box.setChecked(True)
    assert session.params.direction is True
    assert n_x.isEnabled() and n_y.isEnabled()
    assert not panels.isEnabled() and not series.isEnabled()
    assert panels.toolTip().startswith("Numa direção, a figura tem um só painel")
    assert title.text().endswith("n = (1, 0, 0)")
    main_window.params.set_param("n_y", 1.0)
    assert title.text().endswith("n = (1, 1, 0)")
    view = main_window.current_plot()
    qtbot.waitUntil(lambda: len(view.figure.axes) == 1, timeout=WAIT_MS)
    assert view.figure.axes[0].get_ylabel() == r"$\sigma_{n}$ (S/m)"
    main_window.plot_settings.flush_now()
    stored, __ = read_plot_file(proj / "7_w90", "w90_sigma")
    assert (stored["direction"], stored["n_x"], stored["n_y"]) == (True, 1.0, 1.0)


# -- "κ_L (Slack)" (spec 122) ---------------------------------------------------------------------
def test_the_average_changes_the_title_and_save_quantities_writes_new_files(
    qtbot, main_window, proj
):
    folder = proj / "7_w90"
    open_figure(qtbot, main_window, folder, "w90_kappa_l")
    body = main_window.params.body
    title = field(body, "Título", QLineEdit)
    assert "média direcional" in title.text()
    # boltz_2d_dir = z: the 2D correction is on, without the layer's folder (spec 123 R2).
    layer = field(body, "Correção 2D (camada)", QCheckBox)
    average = field(body, "Média das velocidades", QComboBox)
    thickness = field(body, "Espessura da camada t (Å)")
    assert layer.isChecked() and not average.isEnabled() and thickness.isEnabled()
    assert average.toolTip().startswith("Na correção 2D as velocidades vêm de K2D e G2D da camada")
    assert "κ_L de Slack do bulk" in title.text()  # the bulk's, with a note
    layer.setChecked(False)
    assert average.isEnabled() and not thickness.isEnabled()
    assert main_window.current_plot().session.params.layer_2d is False
    average.setCurrentIndex(average.findData("hill"))
    assert main_window.current_plot().session.params.slack_average == "hill"
    assert title.text().startswith("κ_L de Slack do bulk, média de Hill (n = 19, θ_a = 192 K")
    assert field(body, "Marcar T < θ_a", QCheckBox).isChecked()

    button = field(body, "Salvar grandezas", QPushButton)
    assert button.isEnabled()
    written = []
    for __ in range(2):
        with qtbot.waitSignal(main_window.panel_actions.finished, timeout=WAIT_MS) as blocker:
            button.click()
        written.append(blocker.args[0])
    plots = folder / "plots"
    assert written == [plots / "ilite_grandezas.md", plots / "ilite_grandezas_2.md"]
    assert "Hill (isotrópica) — usada" in written[0].read_text(encoding="utf-8")
    assert main_window.status.message.text() == f"Grandezas salvas em {written[1]}"


# -- "Tipo de gráfico" ----------------------------------------------------------------------------
def test_the_figure_section_follows_the_selected_folder_and_keeps_the_choice(
    qtbot, main_window, proj
):
    folder = proj / "7_w90"
    assert main_window.params.figure_choice is None  # built only for such a folder
    section = figure_section(qtbot, main_window, folder)
    combo = section.combo
    assert combo.count() == 1 + len(FIGURES)
    assert combo.itemText(0) == "Todos os gráficos" and combo.currentIndex() == 0
    section.choose(combo.findData("w90_dos"))
    assert main_window.memory.figure_choice(folder) == "w90_dos"
    main_window.generate_plot_for(folder, auto_export=False)
    qtbot.waitUntil(lambda: figures_open(main_window) == ["w90_dos"], timeout=WAIT_MS)
    section.choose(0)  # all of them again
    assert main_window.memory.figure_choice(folder) is None
    main_window.generate_plot_for(folder, auto_export=False)
    qtbot.waitUntil(lambda: len(figures_open(main_window)) == len(FIGURES), timeout=WAIT_MS)
    main_window.explorer.folder_selected.emit(proj / "5_bands")
    qtbot.waitUntil(section.isHidden, timeout=WAIT_MS)


def test_a_figure_whose_source_was_left_empty_is_disabled(qtbot, main_window, proj):
    folder = proj / "7_w90"
    (folder / "fingerprint.md").unlink()
    main_window.memory.set_sources(folder, {}, {"thermo_pw", "bulk_scf"})
    section = figure_section(qtbot, main_window, folder)
    model = section.combo.model()
    assert isinstance(model, QStandardItemModel)
    enabled = {
        section.combo.itemData(row): model.item(row).isEnabled()
        for row in range(1, section.combo.count())
    }
    assert not enabled["w90_kappa_l"] and not enabled["w90_zt"] and enabled["w90_bands"]
