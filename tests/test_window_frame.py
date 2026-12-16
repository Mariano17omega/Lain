"""Spec 129: the files column's tab row (R5) and the menus' new and renamed items (R7). The bars, the
columns and the cluster mode are in ``test_main_window.py``, ``test_jobs_ui.py`` and
``test_remote_ui.py``."""

from PyQt6.QtCore import QItemSelectionModel

from grid_helpers import rows, show_folder
from qe_studio.ui.tools import structure3d_controller
from qe_studio.ui.widgets.files.fs_model import SORT_DATE


def menu_texts(window, menu: str) -> list[str]:
    bar = window.menuBar()
    found = next(a.menu() for a in bar.actions() if a.text() == menu)
    return [action.text() for action in found.actions() if not action.isSeparator()]


def select_only(window, name: str) -> None:
    files = window.files
    index = next(i for i in rows(files) if files.proxy.path(i).name == name)
    files.view.selectionModel().setCurrentIndex(
        index,
        QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows,
    )


# -- R5 -------------------------------------------------------------------------------------------
def test_the_files_column_starts_on_the_files_tab_with_no_count(main_window):
    files = main_window.files
    assert list(files.header.tabs) == ["files", "plots"]  # "Gráficos": spec 135
    tab = files.header.tabs["files"]
    assert tab.text() == "Arquivos" and tab.isChecked()
    assert not hasattr(files.header, "count")
    assert files.filter_bar.isHidden()  # until Ctrl+F


def test_sort_and_the_mode_selector_drive_the_grid(qtbot, main_window):
    files = main_window.files
    files.list_button.click()
    assert not files.grid_mode and files.list_button.isChecked()
    assert not files.grid_button.isChecked()
    files.grid_button.click()
    assert files.grid_mode and files.grid_button.isChecked()
    files.controls.sort_actions[SORT_DATE].trigger()
    assert files.sort_column == SORT_DATE
    cluster = main_window.remote.file_panel  # the cluster's files follow (spec 67)
    assert cluster.sort_column == SORT_DATE and cluster.grid_mode


# -- R7 -------------------------------------------------------------------------------------------
def test_the_menus_items(main_window):
    file_menu = menu_texts(main_window, "Arquivo")
    assert file_menu[file_menu.index("Fechar aba") + 1] == "Fechar as outras abas"
    cluster = menu_texts(main_window, "Cluster")
    assert cluster[cluster.index("Modo cluster") + 1] == "Fila do cluster"
    assert "Ver arquivos do cluster" not in cluster
    assert "Exportar figura" in menu_texts(main_window, "Gráficos")
    tools = menu_texts(main_window, "Ferramentas")
    assert tools[tools.index("Criar cálculo…") + 1] == "Visualização 3D"


def test_close_the_other_tabs(qtbot, main_window, demo_project):
    window = main_window
    for name in ("bands.in", "scf.out", "bands.out"):
        window.open_file(demo_project / "03_bands" / name)
    window.workspace.tabs.setCurrentIndex(1)
    window._actions["tabs.close_others"].trigger()
    assert window.workspace.tabs.count() == 1
    assert window.workspace.tabs.tabText(0) == "scf.out"


def test_3d_needs_a_pw_input_selected(qtbot, main_window, demo_project, monkeypatch):
    window = main_window
    action = window._actions["view3d.open"]
    assert not action.isEnabled() and action.toolTip() == structure3d_controller.NO_INPUT
    show_folder(qtbot, window, demo_project / "03_bands")
    select_only(window, "bands.dat.gnu")
    assert not action.isEnabled()
    select_only(window, "bands.in")
    qtbot.waitUntil(action.isEnabled, timeout=5000)  # once the folder's files are sniffed
    opened = []
    monkeypatch.setattr(window.structure3d, "open", opened.append)
    action.trigger()
    assert opened == [demo_project / "03_bands" / "bands.in"]
    select_only(window, "scf.out")  # a pw.x output: the viewer reads inputs only
    assert not action.isEnabled()
