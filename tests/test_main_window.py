import gc
import time
from pathlib import Path

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QEvent, QSettings
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QLabel, QMessageBox

from qe_studio.core.config import LoadedConfig, parse_config
from qe_studio.core.project.folder_memory import FolderMemory
from qe_studio.core.project.nav_store import NavigationStore
from qe_studio.core.sync.controller import SyncReport, SyncStatus
from qe_studio.core.sync.rsync import Endpoint
from qe_studio.ui.main_window import MainWindow
from qe_studio.ui.shell.layout_controller import fill_last, fit_widths
from qe_studio.ui.theme.manager import ThemeManager
from qe_studio.ui.widgets.files.fs_model import SORT_DATE
from qe_studio.ui.widgets.shell.bars import ActivityBar
from qe_studio.ui.widgets.shell.top_bar import TopBar
from qe_studio.ui.widgets.shell.workspace import ImageViewer
from qe_studio.ui.widgets.viewer.text_viewer import TextViewer

FIXTURES = Path(__file__).parent / "fixtures"


def wait_detected(qtbot, window, folder: Path):
    if window.service.results(folder) is None:
        with qtbot.waitSignal(window.service.detected, timeout=5000):
            pass
    return window.service.results(folder)


def test_window_builds_with_badges(qtbot, main_window, demo_project):
    window = main_window
    assert window.explorer.root == demo_project
    badges = {
        name: [r.badge for r in window.service.detect_now(demo_project / name)]
        for name in ("01_relax", "02_scf", "03_bands", "04_pdos")
    }
    assert badges == {
        "01_relax": ["RELAX"],
        "02_scf": ["SCF"],
        "03_bands": ["BANDS"],
        "04_pdos": ["PDOS"],
    }
    assert not hasattr(window.top_bar, "cluster_label")  # spec 33 R3
    assert not hasattr(window.top_bar, "led")  # spec 129 R2: the dot of "Rsync" says it
    assert window.activity.rsync.toolTip().startswith("Sincronização desligada")


def test_hidden_dirs_are_filtered(qtbot, main_window, demo_project):
    window = main_window
    window.explorer.select_path(demo_project / "03_bands")
    model = window.files.model
    with qtbot.waitSignal(model.directoryLoaded, timeout=5000):
        window.files.set_folder(demo_project / "03_bands")
    root = window.files.view.rootIndex()
    names = {
        window.files.proxy.path(window.files.proxy.index(r, 0, root)).name
        for r in range(window.files.proxy.rowCount(root))
    }
    assert "bands.in" in names and "tmp" not in names


def visible_names(panel) -> set[str]:
    root = panel.view.rootIndex()
    return {
        panel.proxy.path(panel.proxy.index(r, 0, root)).name
        for r in range(panel.proxy.rowCount(root))
    }


def test_reload_config_replaces_monitor_and_filters(qtbot, main_window, demo_project, monkeypatch):
    window = main_window
    model = window.files.model
    with qtbot.waitSignal(model.directoryLoaded, timeout=5000):
        window.files.set_folder(demo_project / "04_pdos")
    assert "orbitals" in visible_names(window.files)
    config = parse_config(
        {"paths": {"local_root": str(demo_project)}, "ui": {"hidden_dirs": ["tmp", "orbitals/"]}}
    )
    monkeypatch.setattr(
        "qe_studio.ui.main_window.load_config", lambda _path: LoadedConfig(config, None)
    )
    old = window.monitor
    window.reload_config()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert window.monitor is not old and sip.isdeleted(old)
    with qtbot.waitSignal(model.directoryLoaded, timeout=5000, raising=False):
        window.files.set_folder(demo_project / "04_pdos")
    assert "orbitals" not in visible_names(window.files)
    assert window.explorer.proxy.hidden_dirs == ["tmp", "orbitals"]


def test_folder_counts_load_off_the_gui_thread(qtbot, main_window, demo_project):
    panel = main_window.files
    folder = demo_project / "04_pdos"
    expected = sum(1 for p in folder.iterdir() if not p.name.startswith("."))
    panel.refresh()
    qtbot.waitUntil(lambda: panel.item_count(folder) is not None, timeout=5000)
    assert panel.item_count(folder) == expected


def test_folder_selection_updates_panels(qtbot, main_window, demo_project):
    window = main_window
    window.on_folder_selected(demo_project / "04_pdos")
    assert window.files.folder == demo_project / "04_pdos"
    assert window.top_bar.breadcrumb.toolTip() == str(demo_project / "04_pdos")


def test_open_text_and_image(qtbot, main_window, demo_project, tmp_path):
    window = main_window
    path = demo_project / "03_bands" / "bands.in"
    window.open_file(path)
    viewer = window.workspace.widget_for(str(path))
    assert isinstance(viewer, TextViewer)
    if not viewer.editor.toPlainText():
        with qtbot.waitSignal(viewer.loaded, timeout=5000):
            pass
    assert "K_POINTS {crystal_b}" in viewer.editor.toPlainText()
    window.open_file(path)  # reuses the tab
    assert window.workspace.tabs.count() == 1

    from PyQt6.QtGui import QColor, QImage

    image = QImage(40, 20, QImage.Format.Format_RGB32)
    image.fill(QColor("red"))
    png = tmp_path / "fig.png"
    image.save(str(png))
    window.open_file(png)
    shown = window.workspace.current()
    assert isinstance(shown, ImageViewer)
    qtbot.waitUntil(lambda: shown.natural_size.width() == 40, timeout=5000)  # read in a worker
    window.workspace.close_tab(0)
    window.workspace.close_tab(0)
    assert window.workspace.current() is None


def open_text(qtbot, window, path: Path) -> TextViewer:
    window.open_file(path)
    viewer = window.workspace.widget_for(str(path))
    assert isinstance(viewer, TextViewer)
    # The worker's result reaches the viewer through a queued connection: not delivered yet.
    with qtbot.waitSignal(viewer.loaded, timeout=5000):
        pass
    return viewer


def test_job_logs_open_with_a_state_banner(qtbot, main_window, tmp_path):
    window = main_window
    empty = tmp_path / "job.o1"
    empty.write_text("")
    viewer = open_text(qtbot, window, empty)
    assert not viewer.banner.isHidden() and viewer.banner.property("level") == "success"
    assert viewer.banner.text() == "Arquivo vazio: o job não registrou erros."
    assert not window.workspace.isHidden()

    failed = tmp_path / "job.e2"
    failed.write_text("forrtl: severe (174): SIGSEGV, segmentation fault occurred\n")
    viewer = open_text(qtbot, window, failed)
    assert viewer.banner.property("level") == "error"
    assert viewer.banner.text() == "O job registrou mensagens de erro."
    assert "SIGSEGV" in viewer.editor.toPlainText()

    # pw.x without output redirection writes into the queue log: no job verdict.
    redirected = tmp_path / "run.o3"
    redirected.write_bytes((FIXTURES / "si_relax" / "si.rel.out").read_bytes())
    viewer = open_text(qtbot, window, redirected)
    assert "JOB DONE" in viewer.editor.toPlainText() and viewer.banner.isHidden()


def test_job_log_label_in_grid(main_window, tmp_path):
    delegate = main_window.files.view.itemDelegate()
    clean, failed, unread = (tmp_path / name for name in ("clean.o1", "failed.o2", "unread.o3"))
    clean.write_text("ther02 32 physica.q@ther02 UNDEFINED\n")  # only the job's machines: spec 85
    failed.write_text("Segmentation fault\n")
    unread.write_text("Segmentation fault\n")
    main_window.service.sniff_cache.sniff(clean)
    main_window.service.sniff_cache.sniff(failed)
    assert delegate._meta(tmp_path / "job.o1", False, 0) == ("SEM ERROS", "success")
    assert delegate._meta(clean, False, 2048) == ("SEM ERROS", "success")
    assert delegate._meta(failed, False, 2048) == ("ERRO", "error")
    assert delegate._meta(unread, False, 2048) == (
        "",
        "text_meta",
    )  # not read yet: no flash of ERRO
    main_window.files.set_grid_mode(False)  # list mode keeps the size (spec 5 R1.3)
    assert delegate._meta(tmp_path / "job.o1", False, 0) == ("0 B · SEM ERROS", "success")
    assert delegate._meta(clean, False, 2048) == ("2.0 KB · SEM ERROS", "success")
    assert delegate._meta(failed, False, 2048) == ("2.0 KB · ERRO", "error")
    assert delegate._meta(unread, False, 2048) == ("2.0 KB", "text_meta")
    assert delegate._meta(tmp_path / "notes.txt", False, 10) == ("10 B", "text_meta")


@pytest.mark.parametrize("name", ["job.qsub", "job.slurm", "job.pbs", "run.sh"])
def test_submission_scripts_are_read_only(qtbot, main_window, tmp_path, name):
    script = tmp_path / name
    script.write_text("#!/bin/bash\n#PBS -N si\nmpirun pw.x -in scf.in > scf.out\n")
    viewer = open_text(qtbot, main_window, script)
    assert viewer.editor.isReadOnly() and "mpirun" in viewer.editor.toPlainText()


def test_theme_toggle_cycles_the_modes_and_persists_the_mode(qtbot, main_window):
    window = main_window
    assert window.theme.mode == "dark"
    window.toggle_theme()
    assert (window.theme.mode, window.theme.name) == ("light", "light")
    assert window.settings.value("ui/theme") == "light"
    window.toggle_theme()
    assert window.theme.mode == "system"
    assert window.settings.value("ui/theme") == "system"  # the mode, not the concrete theme
    window.toggle_theme()
    assert (window.theme.mode, window.theme.name) == ("dark", "dark")


def test_theme_button_says_the_current_mode(qtbot, main_window):
    window = main_window
    button = window.activity.theme_button
    assert button.toolTip() == "Tema: Escuro · Ctrl+T"
    assert button.icon_name == "dark_mode"
    window.toggle_theme()
    assert (button.toolTip(), button.icon_name) == ("Tema: Claro · Ctrl+T", "light_mode")
    window.toggle_theme()
    assert button.toolTip().startswith("Tema: Sistema (")
    assert button.icon_name == "contrast"


def test_closing_stores_the_mode(qtbot, main_window):
    window = main_window
    window.toggle_theme()
    window.toggle_theme()
    window.close()
    assert window.settings.value("ui/theme") == "system"


def test_panel_toggles(qtbot, main_window):
    window = main_window
    window.set_panel_visible("grid", False)
    assert not window.files.isVisible() and not window.top_bar.toggles["grid"].isChecked()
    window.top_bar.toggles["grid"].click()
    assert window.files.isVisible() and window.top_bar.toggles["grid"].isChecked()
    window.set_left_mode("params")
    assert window.left.currentIndex() == 1
    assert not window.activity.tree.isChecked()
    window.set_left_mode("tree")
    assert window.left.currentIndex() == 0
    assert window.activity.tree.isChecked()


def test_sidebar_tree_button_hides_and_shows_the_tree(qtbot, main_window):
    window = main_window
    toggle = window.top_bar.toggles["tree"]
    assert window.activity.tree.isChecked() and toggle.isChecked()
    window.activity.tree.click()
    assert window.left.isHidden()
    assert not window.activity.tree.isChecked() and not toggle.isChecked()
    window.activity.tree.click()
    assert not window.left.isHidden() and window.left.currentIndex() == 0
    assert window.activity.tree.isChecked() and toggle.isChecked()


def test_sidebar_tree_button_from_the_adjustments_shows_the_tree(qtbot, main_window):
    window = main_window
    window.set_left_mode("params")
    assert not window.activity.tree.isChecked()
    window.activity.tree.click()
    assert window.left.currentIndex() == 0 and not window.left.isHidden()
    assert window.activity.tree.isChecked() and window.top_bar.toggles["tree"].isChecked()


def test_top_bar_tree_toggle_unchecks_the_sidebar_button(qtbot, main_window):
    window = main_window
    window.top_bar.toggles["tree"].click()
    assert window.left.isHidden()
    assert not window.activity.tree.isChecked()
    window.top_bar.toggles["tree"].click()
    assert window.activity.tree.isChecked()


def test_the_top_bar_selector_names_its_columns(qtbot, main_window):
    """Spec 129 R2: "Árvore | Grade | Workspace", each one on while its column is in view."""
    bar = main_window.top_bar
    assert [bar.toggles[k].text() for k in ("tree", "grid", "workspace")] == [
        "Árvore",
        "Grade",
        "Workspace",
    ]
    for key, panel in (("tree", main_window.left), ("grid", main_window.files)):
        bar.toggles[key].click()
        assert panel.isHidden() and not bar.toggles[key].isChecked()
        bar.toggles[key].click()
        assert not panel.isHidden() and bar.toggles[key].isChecked()
    bar.toggles["workspace"].click()
    assert main_window.workspace.isVisible()


def test_ajustes_without_a_plot_stays_off(qtbot, main_window):
    """Spec 129 R1: "Ajustes" is Ctrl+4; with no plot open it says so and shows nothing."""
    window = main_window
    told = []
    window.focus_areas.message.connect(lambda text, *_: told.append(text))
    window.activity.params.click()
    assert told and "Nenhum gráfico aberto" in told[0]
    assert window.left.currentIndex() == 0 and not window.activity.params.isChecked()
    assert window.activity.tree.isChecked()


def test_ajustes_toggles_the_adjustments(qtbot, main_window, monkeypatch):
    window = main_window
    monkeypatch.setattr(window, "current_plot", lambda: object())  # a plot is open
    window.activity.params.click()
    assert window.left.currentIndex() == 1 and not window.left.isHidden()
    assert window.activity.params.isChecked() and not window.activity.tree.isChecked()
    window.activity.params.click()  # again: back to the tree
    assert window.left.currentIndex() == 0
    assert not window.activity.params.isChecked() and window.activity.tree.isChecked()


def test_workspace_starts_hidden(qtbot, main_window):
    window = main_window
    assert not window.workspace.isVisible()
    assert not window.top_bar.toggles["workspace"].isChecked()
    tree, grid, workspace = window.splitter.sizes()
    assert workspace == 0
    assert tree + grid == window.splitter.width() - window.splitter.handleWidth()
    assert tree == 280  # spec 129 R6: the tree keeps its width, the grid takes the rest


def test_viewable_files_open_the_workspace(qtbot, main_window, demo_project, tmp_path, monkeypatch):
    window = main_window
    window.open_file(demo_project / "03_bands" / "bands.in")
    assert window.workspace.isVisible() and window.top_bar.toggles["workspace"].isChecked()

    from PyQt6.QtGui import QColor, QImage

    window.set_panel_visible("workspace", False)
    image = QImage(4, 4, QImage.Format.Format_RGB32)
    image.fill(QColor("red"))
    png = tmp_path / "fig.png"
    image.save(str(png))
    window.open_file(png)
    assert window.workspace.isVisible()

    window.set_panel_visible("workspace", False)
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(opened.append))
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    window.open_file(pdf)
    assert len(opened) == 1 and not window.workspace.isVisible()


def test_enter_on_a_file_of_the_tree_opens_it(qtbot, tree_files_window, demo_project):
    window = tree_files_window  # the tree lists files only with ui.tree_show_files (spec 37)
    scf = demo_project / "02_scf" / "scf.out"
    window.explorer.select_path(demo_project / "02_scf")
    qtbot.waitUntil(lambda: window.explorer.proxy.index_for(scf).isValid(), timeout=5000)
    window.explorer.tree.activated.emit(window.explorer.proxy.index_for(scf))  # Enter
    assert window.workspace.isVisible() and window.workspace.widget_for(str(scf)) is not None


def test_fit_widths():
    minimums = {"tree": 200, "grid": 170, "workspace": 320}
    assert fit_widths({"tree": 280, "grid": 320}, minimums, 1440) == {"tree": 672, "grid": 768}
    widths = {"tree": 672, "grid": 768, "workspace": 840}
    reopened = fit_widths(widths, minimums, 1440, keep="workspace")
    assert reopened == {"workspace": 840, "tree": 280, "grid": 320}
    # Not enough room: the restored width shrinks and nobody goes below its minimum.
    tight = fit_widths(widths, minimums, 700, keep="workspace")
    assert tight == {"workspace": 330, "tree": 200, "grid": 170}
    assert fit_widths({"tree": 100, "grid": 900}, minimums, 1000) == {"tree": 200, "grid": 800}


def right_edge(widget) -> int:
    return widget.mapTo(widget.window(), widget.rect().topRight()).x()


def test_hiding_the_workspace_lets_the_grid_take_the_rest(qtbot, main_window):
    """Spec 129 R6: the grid reaches the splitter's right edge and the tree keeps its width;
    showing the workspace again gives the sizes back."""
    window = main_window
    splitter = window.splitter
    window.set_panel_visible("workspace", True)
    total = sum(splitter.sizes())
    splitter.setSizes([280, 320, total - 600])
    before = splitter.sizes()
    assert before == [280, 320, total - 600]
    window.top_bar.toggles["workspace"].click()
    tree, grid, workspace = splitter.sizes()
    assert workspace == 0 and tree == 280 and grid == total + splitter.handleWidth() - 280
    assert right_edge(window.files) == right_edge(splitter)
    window.top_bar.toggles["workspace"].click()
    assert splitter.sizes() == before


def test_a_resize_without_the_workspace_keeps_the_grid_width(qtbot, main_window):
    window = main_window
    window.resize(1400, 800)
    window.set_panel_visible("workspace", True)
    total = sum(window.splitter.sizes())
    window.splitter.setSizes([280, 320, total - 600])
    window.set_panel_visible("workspace", False)
    window.resize(1200, 800)
    qtbot.waitUntil(lambda: right_edge(window.files) == right_edge(window.splitter))
    window.splitter.splitterMoved.emit(280, 1)  # what was there is taken as the working widths
    assert window.panel_layout.panel_widths["grid"] == 320
    window.set_panel_visible("workspace", True)
    assert window.splitter.sizes()[:2] == [280, 320]


def test_hiding_the_grid_lets_the_workspace_take_the_rest(qtbot, main_window):
    window = main_window
    splitter = window.splitter
    window.set_panel_visible("workspace", True)
    total = sum(splitter.sizes())
    splitter.setSizes([300, 300, total - 600])
    before = splitter.sizes()
    window.top_bar.toggles["grid"].click()
    tree, grid, workspace = splitter.sizes()
    assert grid == 0 and tree == 300 and workspace == total + splitter.handleWidth() - 300
    window.top_bar.toggles["grid"].click()
    assert splitter.sizes() == before


def test_only_the_tree_fills_the_window(qtbot, main_window):
    window = main_window
    window.set_panel_visible("grid", False)
    tree, grid, workspace = window.splitter.sizes()
    assert grid == workspace == 0 and tree == window.splitter.width()


def test_fill_last():
    minimums = {"tree": 200, "grid": 170, "workspace": 320}
    assert fill_last({"tree": 280, "grid": 320}, minimums, 1440) == {"tree": 280, "grid": 1160}
    widths = {"tree": 280, "grid": 320, "workspace": 840}
    assert fill_last(widths, minimums, 1440) == {"tree": 280, "grid": 320, "workspace": 840}
    # Not enough room for the last one: the others shrink, nobody below its minimum.
    assert fill_last(widths, minimums, 700) == {"tree": 200, "grid": 180, "workspace": 320}
    assert fill_last({"tree": 280}, minimums, 900) == {"tree": 900}


def test_dragged_divider_is_remembered(qtbot, main_window):
    window = main_window
    splitter = window.splitter
    window.set_panel_visible("workspace", True)
    total = sum(splitter.sizes())
    splitter.setSizes([250, 250, total - 500])
    splitter.splitterMoved.emit(250, 1)
    window.set_panel_visible("workspace", False)
    window.set_panel_visible("workspace", True)
    assert splitter.sizes() == [250, 250, total - 500]


def test_close_saves_state(qtbot, main_window):
    window = main_window
    window.close()
    widths = [int(w) for w in window.settings.value("layout/panel_widths")]
    assert len(widths) == 3 and min(widths) > 0
    assert widths[2] == 840  # never shown, but its width is kept
    assert window.settings.value("layout/grid_visible", type=bool)


def reopen(qtbot, window):
    """A new MainWindow on the same settings file, like the next run of the app."""
    window.close()
    settings = QSettings(window.settings.fileName(), QSettings.Format.IniFormat)
    new = MainWindow(window.loaded, window.theme, settings, window.memory)
    qtbot.addWidget(new)
    new.show()
    return new


def test_layout_and_navigation_survive_a_restart(qtbot, main_window, demo_project):
    window = main_window
    window.set_panel_visible("workspace", True)
    total = sum(window.splitter.sizes())
    window.splitter.setSizes([300, 250, total - 550])
    window.set_panel_visible("grid", False)
    window.files.set_grid_mode(False)
    window.files.set_sort(SORT_DATE)
    window.explorer.select_path(demo_project / "04_pdos")

    new = reopen(qtbot, window)
    assert new.workspace.isHidden() and new.files.isHidden() and not new.left.isHidden()
    assert not new.files.grid_mode and new.files.sort_column == SORT_DATE
    assert new.files._sort_actions[SORT_DATE].isChecked()
    cluster = new.remote.file_panel  # the cluster's files start as the local ones (spec 67)
    assert not cluster.grid_mode and cluster.sort_column == SORT_DATE
    assert new.files.folder == demo_project / "04_pdos"
    assert new.current_folder() == demo_project / "04_pdos"
    assert (
        new.panel_layout.panel_widths["tree"] == 300
        and new.panel_layout.panel_widths["grid"] == 250
    )
    # Restored geometry is clamped to the screen (800 px wide when offscreen), and panels shrink
    # to fit a narrower window, so lay the sizes out in a window as wide as the one they came from.
    new.resize(1440, 900)
    new.set_panel_visible("grid", True)
    new.set_panel_visible("workspace", True)
    tree, grid, workspace = new.splitter.sizes()
    assert tree == pytest.approx(300, abs=2) and grid == pytest.approx(250, abs=2)
    new.close()


def test_old_splitter_key_is_migrated(qtbot, main_window):
    window = main_window
    window.settings.setValue("window/splitter", [300, 300, 0])
    window.settings.setValue("window/grid_visible", False)
    window.panel_layout.restore()
    assert window.panel_layout.panel_widths["workspace"] == 840  # the zero was ignored
    assert window.files.isHidden()
    assert window.settings.value("window/splitter") is None
    assert window.settings.value("window/grid_visible") is None
    window.settings.setValue("window/splitter", [310, 290, 700])
    window.panel_layout.restore()
    assert window.panel_layout.panel_widths == {"tree": 310, "grid": 290, "workspace": 700}


@pytest.mark.parametrize("last", ["missing", "outside"])
def test_unusable_last_folder_falls_back_to_the_root(qtbot, main_window, demo_project, last):
    window = main_window
    folder = demo_project / "gone" if last == "missing" else demo_project.parent
    window.settings.setValue("explorer/last_folder", str(folder))
    window.navigation.restore()
    assert window.files.folder == demo_project


def test_sync_keeps_detection_outside_the_synced_folder(
    qtbot, main_window, demo_project, monkeypatch
):
    window = main_window
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    relax, bands = demo_project / "01_relax", demo_project / "03_bands"
    for folder in (relax, bands):
        window.service.detect_now(folder)
    synced = bands / "tmp"
    window.sync._on_finished(SyncReport(SyncStatus.DONE, synced, Endpoint("/r/03_bands/tmp")))
    assert window.service.results(relax) is not None
    assert window.service.results(bands) is not None
    assert window.service.file_sniff(bands / "scf.out") is not None


def test_a_closed_window_survives_the_cycle_collector(qtbot, tmp_path):
    """The window's Python objects form cycles, so the collector may free them (clearing their
    attributes) before Qt deletes the C++ objects; rows the file system thread delivers then must
    not reach a filter proxy. ``processEvents`` delivers them but runs no deferred delete, which
    keeps that gap open. pytest-qt fails the test on any exception in the event loop."""
    project = tmp_path / "proj"
    for i in range(30):
        (project / f"run{i}" / "sub").mkdir(parents=True)
        (project / f"run{i}" / "scf.out").write_text("x")
    config = parse_config({"paths": {"local_root": str(project)}})
    for i in range(5):
        window = MainWindow(
            LoadedConfig(config, None),
            ThemeManager("dark"),
            QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat),
            FolderMemory(tmp_path / "memory.json"),
            NavigationStore(tmp_path / "navigation.json"),
        )
        window.show()
        window.explorer.select_path(project / f"run{i}")
        pump(0.02)  # the file system model is still loading in its thread
        window.close()
        window.deleteLater()
        del window
        gc.collect()
        pump(0.3)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_the_cluster_is_only_the_dot_of_rsync(qtbot):
    """Spec 33 R3, spec 129 R2: no user@host text in the bars; the state is the dot of "Rsync" and
    its tooltip has the sentence and the address, under what it would pull."""
    theme = ThemeManager("dark")
    top, bar = TopBar(theme), ActivityBar(theme)
    qtbot.addWidget(top)
    qtbot.addWidget(bar)
    assert not hasattr(top, "cluster_label") and not hasattr(top, "led")
    bar.set_sync_tooltip("Sincronizar 03_bands")
    bar.set_cluster("usuario@host", "online")
    assert bar.rsync.dot_state == "online"
    assert bar.rsync.toolTip() == "Sincronizar 03_bands\nCluster acessível\nusuario@host"
    shown = [label.text() for label in [*top.findChildren(QLabel), *bar.findChildren(QLabel)]]
    assert all("usuario@host" not in text for text in shown)
    bar.set_cluster("cluster não configurado", "disabled")  # the scope says it already
    assert bar.rsync.dot_state is None
    assert bar.rsync.toolTip() == "Sincronizar 03_bands"


def pump(seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QCoreApplication.processEvents()


def test_activity_bar_has_no_plot_button(main_window):
    assert not hasattr(main_window.activity, "plot")
    assert not hasattr(ActivityBar, "plot_requested")


def bar_items(bar) -> list:
    """The activity bar from top to bottom: its buttons, "|" for a stroke, "~" for the stretch."""
    items = []
    for row in range(bar._column.count()):
        item = bar._column.itemAt(row)
        widget = item.widget()
        if widget is None:
            if item.spacerItem() is not None and item.spacerItem().sizeHint().height() == 0:
                items.append("~")
        elif widget.objectName() == "activitySeparator":
            items.append("|")
        elif not widget.isHidden():
            items.append(widget.text())
    return items


def test_activity_bar_in_groups(main_window):
    """Spec 129 R1: see (with "Gráficos", spec 135), make, cluster, then "Início" (spec 131) and the
    theme; no "Grade"."""
    window = main_window
    assert bar_items(window.activity) == [
        "Árvore", "Ajustes", "Gráficos", "|", "Plotar", "Criar", "Grids", "|", "Rsync", "Cluster",
        "~",
        "Início", "Tema"
    ]  # fmt: skip
    window.activity.set_cluster("usuario@host", "online")  # "Histórico" only with a cluster
    assert bar_items(window.activity)[-5:] == ["Cluster", "Histórico", "~", "Início", "Tema"]
    assert not hasattr(window.activity, "grid")
    for name in ("generate", "grids", "generate_requested", "grids_requested"):
        assert not hasattr(main_window.top_bar, name)


def test_the_sidebar_button_is_called_plotar(main_window):
    assert main_window.activity.generate.text() == "Plotar"
    # Ctrl+G is "Gerar Plot", which always saves: the button that may only open the panels has none
    assert "Ctrl+G" not in main_window.activity.generate.toolTip()
    assert "Ctrl+G" in main_window.params.generate_button.toolTip()


def test_generate_button_plots_and_saves(qtbot, main_window, demo_project):
    folder = demo_project / "03_bands"
    main_window.explorer.select_path(folder)
    with qtbot.waitSignal(main_window.plot_ready, timeout=10_000):
        main_window.activity.generate.click()
    with qtbot.waitSignal(main_window.export_finished, timeout=10_000):
        pass
    assert (folder / "plots").is_dir()
