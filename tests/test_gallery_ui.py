"""The "Gráficos" tab, the thumbnails and the stale warning in the window (spec 135)."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from PIL import Image
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QPushButton, QWidget

from figure_tab_helpers import WAIT_MS, figure_tabs, loaded, open_figure
from qe_studio.core.plotting import thumbs
from qe_studio.core.plotting.thumbs import FigureState
from qe_studio.ui.dialogs.overwrite import OverwriteChoice
from toast_helpers import told_texts

from wannier_helpers import FINGERPRINT, answer_2d, wannier_project, write_fingerprint

DEMO_FIGURES = (
    ("01_relax", "relax"),
    ("02_scf", "scf"),
    ("03_bands", "bands"),
    ("04_pdos", "pdos"),
)


def seed(folder: Path, *kinds: str) -> None:
    """An image of each of ``kinds`` in ``plots/``, as an export leaves: what puts it in the tab."""
    (folder / "plots").mkdir(exist_ok=True)
    for kind in kinds:
        Image.new("RGB", (240, 180), "white").save(folder / "plots" / f"p-{kind}.png")


def seed_demo(project: Path) -> None:
    for name, kind in DEMO_FIGURES:
        seed(project / name, kind)


def settled(qtbot, window) -> None:
    gallery = window.gallery

    def done() -> bool:
        return (
            loaded(window)
            and not gallery.scanning
            and not gallery.thumbnails.busy
            and not gallery.reader.busy
            and not window.plot_workflow.exporting
        )

    gallery.thumbnails.flush_now()
    qtbot.waitUntil(done, timeout=WAIT_MS)


def show_gallery(qtbot, window):
    window.gallery.show_tab()
    settled(qtbot, window)
    return window.gallery


def card_of(window, folder: Path):
    return window.gallery.panel.cards[folder]


def generate(qtbot, window, folder: Path) -> None:
    window.generate_plot_for(folder, auto_export=False)
    qtbot.waitUntil(lambda: window.current_plot() is not None and loaded(window), timeout=WAIT_MS)
    settled(qtbot, window)


def touch(path: Path) -> None:
    later = path.stat().st_mtime + 10
    os.utime(path, (later, later))


def listing(folder: Path) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*"))


def test_generating_leaves_a_thumbnail_in_the_cache_only(qtbot, main_window, demo_project):
    folder = demo_project / "03_bands"
    before = listing(folder)
    generate(qtbot, main_window, folder)
    assert thumbs.read_thumbnail(folder, "bands").state is FigureState.GENERATED
    assert listing(folder) == before


def test_the_tab_has_a_container_per_folder(qtbot, main_window, demo_project):
    seed_demo(demo_project)
    gallery = show_gallery(qtbot, main_window)
    names = sorted(f.name for f in gallery.panel.cards)
    assert names == ["01_relax", "02_scf", "03_bands", "04_pdos"]
    assert main_window.activity.plots.isChecked()
    assert not gallery.collapse.isHidden() and main_window.files.sort_button.isHidden()
    main_window.files.show_tab("files")
    assert not main_window.activity.plots.isChecked() and gallery.collapse.isHidden()


def test_only_an_export_brings_a_figure_into_the_tab(qtbot, main_window, demo_project):
    folder = demo_project / "01_relax"
    generate(qtbot, main_window, folder)  # drawn, not exported
    gallery = show_gallery(qtbot, main_window)
    assert not gallery.panel.cards
    assert gallery.panel.notice.text() == "Nenhum gráfico exportado no projeto."
    assert main_window.export_plot()
    qtbot.waitUntil(lambda: folder in gallery.panel.cards, timeout=WAIT_MS)  # no F5
    settled(qtbot, main_window)
    assert list(gallery.panel.cards) == [folder] and gallery.panel.notice.text() == ""


def test_clicking_a_figure_opens_it_without_exporting(qtbot, main_window, demo_project):
    folder = demo_project / "03_bands"
    seed(folder, "bands")
    before = listing(folder)
    gallery = show_gallery(qtbot, main_window)
    card = card_of(main_window, folder)
    card.header.clicked.emit()
    qtbot.mouseClick(card.thumbs["bands"], Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: main_window.current_plot() is not None, timeout=WAIT_MS)
    settled(qtbot, main_window)
    assert main_window.current_plot().session.folder == folder
    assert card.thumbs["bands"].current and card.property("selected")
    assert listing(folder) == before, "opening does not export"
    assert gallery.opened >= {str(folder)}


def test_a_changed_file_marks_the_figure_until_it_is_exported_again(
    qtbot, main_window, demo_project, monkeypatch
):
    """ "Regenerar" draws the open figure again and does not export: the tab shows the export."""
    monkeypatch.setattr(
        "qe_studio.ui.plot.plot_export.ask_overwrite",
        lambda *_: (OverwriteChoice.OVERWRITE, False),
    )
    folder = demo_project / "03_bands"
    now = time.time()  # the data, then the export, then a change: all in the past
    for path in folder.iterdir():
        os.utime(path, (now - 200, now - 200))
    generate(qtbot, main_window, folder)
    assert main_window.export_plot()
    settled(qtbot, main_window)
    (image,) = (folder / "plots").glob("*bands.png")
    os.utime(image, (now - 100, now - 100))
    show_gallery(qtbot, main_window)
    card = card_of(main_window, folder)
    assert card.dot.isHidden()
    os.utime(folder / "bands.dat.gnu", (now - 50, now - 50))  # newer than the export
    main_window.refresh()
    view = main_window.current_plot()
    stale = main_window.gallery.stale

    def warned() -> bool:
        notice = stale.notice_of(view)
        return notice is not None and not notice.isHidden()

    qtbot.waitUntil(warned, timeout=WAIT_MS)
    settled(qtbot, main_window)
    qtbot.waitUntil(lambda: not card.dot.isHidden(), timeout=WAIT_MS)
    assert card.thumbs["bands"].state is FigureState.STALE
    stale.notice_of(view).button.click()
    qtbot.waitUntil(lambda: main_window.current_plot() is not view, timeout=WAIT_MS)
    settled(qtbot, main_window)
    notice = stale.notice_of(main_window.current_plot())
    assert notice is None or notice.isHidden()
    assert not card.dot.isHidden(), "the export is still the old one"
    assert main_window.export_plot()
    qtbot.waitUntil(lambda: card.dot.isHidden(), timeout=WAIT_MS)


def test_the_selection_exports_each_figure_to_its_folder(qtbot, main_window, demo_project):
    for name, kind in (("01_relax", "relax"), ("03_bands", "bands")):
        seed(demo_project / name, kind)
    gallery = show_gallery(qtbot, main_window)
    for name, kind in (("01_relax", "relax"), ("03_bands", "bands")):
        card = card_of(main_window, demo_project / name)
        gallery.open_container(card.folder)
        qtbot.mouseClick(
            card.thumbs[kind], Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier
        )
    assert len(gallery.selection.picked) == 2 and not gallery.panel.selection.isHidden()
    gallery.panel.selection.export.click()
    qtbot.waitUntil(lambda: not gallery.exports.busy, timeout=WAIT_MS)
    settled(qtbot, main_window)
    assert list((demo_project / "03_bands" / "plots").glob("*03_bands-bands.png"))
    assert list((demo_project / "01_relax" / "plots").glob("*01_relax-relax*.png"))
    assert any("Exportadas 2 figuras" in text for text in told_texts(main_window))
    gallery.panel.selection.clear.click()
    assert not gallery.selection.picked and gallery.panel.selection.isHidden()


def test_ctrl_shift_g_shows_the_selected_folders_container_open(qtbot, main_window, demo_project):
    proj = wannier_project(demo_project)
    folder = proj / "7_w90"
    write_fingerprint(folder)
    seed(folder, "w90_seebeck")
    main_window.explorer.select_path(folder)
    qtbot.waitUntil(lambda: main_window.current_folder() == folder, timeout=WAIT_MS)
    assert main_window._actions["plot.gallery"].shortcut().toString() == "Ctrl+Shift+G"
    main_window._actions["plot.gallery"].trigger()
    settled(qtbot, main_window)
    assert main_window.files.shows_tab("plots")
    card = card_of(main_window, folder)
    assert card.is_open and "w90_seebeck" in card.thumbs


def test_collapsed_and_view_are_remembered(qtbot, window_factory, demo_project):
    folder = demo_project / "03_bands"
    seed(folder, "bands")
    window = window_factory()
    gallery = show_gallery(qtbot, window)
    card_of(window, folder).header.clicked.emit()
    gallery.modes.buttons["list"].click()
    window.close()
    again = window_factory()
    show_gallery(qtbot, again)
    card = card_of(again, folder)
    assert card.is_open and card.as_list and again.gallery.as_list
    again.gallery.collapse.click()
    assert not card.is_open and card.body.isHidden() and not card.thumbs


def test_a_folder_scanned_again_during_the_scan_does_not_keep_it_waiting(
    qtbot, main_window, demo_project
):
    """``scan_one`` while that folder's task is still queued: two asks, one answer."""
    seed_demo(demo_project)
    gallery = main_window.gallery
    gallery.scan()
    assert gallery.scanning and gallery.panel.notice.text()  # "Procurando gráficos…"
    qtbot.waitUntil(lambda: bool(gallery.folders), timeout=WAIT_MS)
    folder = next(iter(gallery.folders))
    gallery.scan_one(folder)
    gallery.scan_one(folder)
    settled(qtbot, main_window)
    assert not gallery.scanning
    assert gallery.panel.notice.text() == ""


def test_a_folder_gone_from_the_disk_is_dropped_by_the_scan(qtbot, main_window, demo_project):
    import shutil

    gallery = show_gallery(qtbot, main_window)
    shutil.rmtree(demo_project / "04_pdos")
    gallery.scan()
    settled(qtbot, main_window)
    assert sorted(f.name for f in gallery.folders) == ["01_relax", "02_scf", "03_bands"]


def test_the_ways_in_are_off_in_the_cluster_mode(qtbot, main_window):
    """The switch itself, without a cluster: what ``RemoteController`` does to the column."""
    show_gallery(qtbot, main_window)
    remote = main_window.remote
    was, remote.active = remote.active, True
    main_window.files.show_alternate(QWidget())
    remote.mode_changed.emit()
    assert not main_window.gallery.shown
    assert not main_window._actions["plot.gallery"].isEnabled()
    assert not main_window._actions["view.plots"].isEnabled()
    assert not main_window.activity.plots.isEnabled()
    assert "modo cluster" in main_window.activity.plots.toolTip()
    assert not main_window.workspace.empty.cards["plot.gallery"].isEnabled()
    remote.active = was
    main_window.files.show_alternate(None)
    remote.mode_changed.emit()
    assert main_window.gallery.shown and main_window.activity.plots.isChecked()
    assert main_window._actions["plot.gallery"].isEnabled()


# -- the strip under a folder's tab (R5) ----------------------------------------------------------
@pytest.fixture
def wannier(main_window, demo_project):
    folder = wannier_project(demo_project) / "7_w90"
    write_fingerprint(folder)
    answer_2d(main_window.memory, folder)
    return folder


def test_a_chip_opens_the_collapsed_strip_with_its_group(qtbot, main_window, wannier):
    open_figure(qtbot, main_window, wannier, "w90_seebeck")
    settled(qtbot, main_window)
    (view,) = figure_tabs(main_window)
    strip = view.strip
    qtbot.waitUntil(lambda: strip.data is not None and not strip.isHidden(), timeout=WAIT_MS)
    assert [c.text() for c in strip.chips.values()][0] == "Todas" and len(strip.thumbs) == 19
    qtbot.waitUntil(
        lambda: strip.thumbs["w90_bands"].state is FigureState.GENERATED, timeout=WAIT_MS
    )
    assert strip.thumbs["w90_seebeck"].current
    strip.toggle.click()
    assert strip.area.isHidden() and not main_window.gallery.strips.is_open
    next(c for c in strip.chips.values() if c.text() == "Transporte × T").click()
    assert not strip.area.isHidden() and main_window.gallery.strips.is_open
    assert len(strip.thumbs) == 7 and all(k.endswith("_t") for k in strip.thumbs)
    strip.thumbs["w90_pf_t"].activate()
    qtbot.waitUntil(lambda: view.session.kind == "w90_pf_t", timeout=WAIT_MS)


def test_a_thumbnail_of_a_closed_folder_generates_only_that_figure(qtbot, main_window, wannier):
    seed(wannier, "w90_sigma")
    show_gallery(qtbot, main_window)
    card = card_of(main_window, wannier)
    main_window.gallery.open_container(wannier)
    card.thumbs["w90_sigma"].activate()
    qtbot.waitUntil(lambda: bool(figure_tabs(main_window)), timeout=WAIT_MS)
    settled(qtbot, main_window)
    (view,) = figure_tabs(main_window)
    assert [s.kind for s in view.sessions] == ["w90_sigma"]
    assert card.thumbs["w90_sigma"].state is FigureState.GENERATED
    assert list(card.thumbs) == ["w90_sigma"], "the others were not exported"


def test_a_figure_that_cannot_open_is_not_listed(qtbot, main_window, demo_project):
    folder = wannier_project(demo_project) / "7_w90"
    write_fingerprint(
        folder,
        "".join(line for line in FINGERPRINT.splitlines(keepends=True) if "thermo_pw" not in line),
    )
    answer_2d(main_window.memory, folder)
    seed(folder, "w90_seebeck", "w90_kappa_l")  # kappa_l exported when thermo_pw was there
    gallery = show_gallery(qtbot, main_window)
    gallery.open_container(folder)
    card = card_of(main_window, folder)
    assert list(card.thumbs) == ["w90_seebeck"]
    texts = [b.text() for b in card.findChildren(QPushButton)]
    assert "Definir pasta…" not in texts and texts.count("Abrir grupo") == 1


def test_a_single_figure_tab_has_no_strip(qtbot, main_window, demo_project):
    generate(qtbot, main_window, demo_project / "03_bands")
    assert not hasattr(main_window.current_plot(), "strip")
