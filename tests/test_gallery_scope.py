"""Spec 143: the "Gráficos" tab shows only the folder open in "Arquivos" and the ones below it."""

from __future__ import annotations

from pathlib import Path

import pytest
from PyQt6.QtCore import Qt

from figure_tab_helpers import WAIT_MS
from qe_studio.core.plotting.gallery import container_of, scope_folders, scope_name
from test_gallery_ui import card_of, seed, seed_demo, settled, show_gallery
from test_palette_figures import figure_rows, scanned

from wannier_helpers import wannier_project, write_fingerprint


@pytest.fixture
def demo_project(demo_project):
    seed_demo(demo_project)
    return demo_project


def go(qtbot, window, folder: Path) -> None:
    window.explorer.select_path(folder)
    qtbot.waitUntil(lambda: window.current_folder() == folder, timeout=WAIT_MS)


def names(window) -> list[str]:
    return sorted(f.name for f in window.gallery.panel.cards)


# -- the pure part ----------------------------------------------------------------------------------
def test_scope_helpers(tmp_path):
    root = tmp_path
    a, b, deep = root / "a", root / "a" / "b", root / "a" / "b" / "c"
    other, orbitals = root / "z", root / "a" / "orbitals"
    folders = [a, b, deep, other]
    parts = {orbitals: a}
    assert container_of(a, folders, parts) == a
    assert container_of(orbitals, folders, parts) == a
    assert container_of(root / "a" / "empty", folders, parts) is None  # no borrowed container
    assert scope_folders(folders, parts, a) == [a, b, deep]
    assert scope_folders(folders, parts, b) == [b, deep]
    assert scope_folders(folders, parts, orbitals) == [a]
    assert scope_folders(folders, parts, root / "a" / "empty") == []
    assert scope_folders(folders, parts, root) == sorted(folders)
    assert scope_name(root, root) == "" and scope_name(deep, root) == "a/b/c"


# -- R1, R2 -----------------------------------------------------------------------------------------
def test_a_folder_shows_only_its_container_open_and_the_root_all(qtbot, main_window, demo_project):
    gallery = show_gallery(qtbot, main_window)
    assert names(main_window) == ["01_relax", "02_scf", "03_bands", "04_pdos"]
    assert gallery.panel.scope.text() == "Em: todo o projeto"
    go(qtbot, main_window, demo_project / "03_bands")
    assert names(main_window) == ["03_bands"]
    assert card_of(main_window, demo_project / "03_bands").is_open
    assert gallery.panel.scope.text() == "Em: 03_bands"
    go(qtbot, main_window, demo_project)
    assert names(main_window) == ["01_relax", "02_scf", "03_bands", "04_pdos"]


def test_a_parent_folder_shows_the_containers_below_it_at_any_depth(
    qtbot, main_window, demo_project
):
    wannier = wannier_project(demo_project)
    write_fingerprint(wannier / "7_w90")
    seed(wannier / "7_w90", "w90_seebeck")
    gallery = show_gallery(qtbot, main_window)
    go(qtbot, main_window, wannier)
    assert names(main_window) and all(f.is_relative_to(wannier) for f in gallery.panel.cards)
    assert wannier / "7_w90" in gallery.panel.cards
    assert demo_project / "03_bands" not in gallery.panel.cards


def test_switching_folders_scans_nothing_again(qtbot, main_window, demo_project, monkeypatch):
    gallery = show_gallery(qtbot, main_window)
    calls: list[str] = []
    real = gallery._scans.submit
    monkeypatch.setattr(
        gallery._scans, "submit", lambda *a, **k: calls.append(a[0]) or real(*a, **k)
    )
    for folder in (demo_project / "03_bands", demo_project / "04_pdos", demo_project):
        go(qtbot, main_window, folder)
        assert "Procurando" not in gallery.panel.notice.text()
    assert calls == []


def test_a_part_of_folder_shows_the_container_above(qtbot, main_window, demo_project):
    gallery = show_gallery(qtbot, main_window)
    go(qtbot, main_window, demo_project / "04_pdos" / "orbitals")
    assert names(main_window) == ["04_pdos"]
    assert gallery.panel.scope.text() == "Em: 04_pdos/orbitals"


def test_a_folder_without_calculations_says_so(qtbot, main_window, demo_project):
    gallery = show_gallery(qtbot, main_window)
    empty = demo_project / "03_bands" / "tmp"  # the tree hides it: the signal is the way in
    main_window.explorer.folder_selected.emit(empty)
    assert not gallery.panel.cards
    assert gallery.panel.notice.text() == "Nenhum gráfico exportado nesta pasta nem nas subpastas."
    assert gallery.panel.scope.text() == "Em: 03_bands/tmp"


def test_a_project_without_figures_says_so(qtbot, main_window, demo_project):
    gallery = show_gallery(qtbot, main_window)
    gallery.folders.clear()
    gallery._show()
    assert gallery.panel.notice.text() == "Nenhum gráfico exportado no projeto."


def test_the_folder_chosen_with_the_tab_hidden_opens_when_it_arrives(
    qtbot, main_window, demo_project
):
    go(qtbot, main_window, demo_project / "03_bands")
    gallery = show_gallery(qtbot, main_window)
    assert names(main_window) == ["03_bands"] and card_of(main_window, gallery.scope).is_open
    assert str(demo_project / "03_bands") in gallery.opened


# -- R3, R4 -----------------------------------------------------------------------------------------
def test_the_selection_loses_the_figures_that_leave_the_view(qtbot, main_window, demo_project):
    gallery = show_gallery(qtbot, main_window)
    for name, kind in (("01_relax", "relax"), ("03_bands", "bands")):
        card = card_of(main_window, demo_project / name)
        gallery.open_container(card.folder)
        qtbot.mouseClick(
            card.thumbs[kind], Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier
        )
    assert len(gallery.selection.picked) == 2
    go(qtbot, main_window, demo_project / "03_bands")
    assert gallery.selection.picked == {(demo_project / "03_bands", "bands")}


def test_the_palette_still_finds_a_figure_of_another_folder(qtbot, main_window, demo_project):
    go(qtbot, main_window, demo_project / "03_bands")
    scanned(qtbot, main_window)
    settled(qtbot, main_window)
    assert main_window.gallery.panel.cards.keys() <= {demo_project / "03_bands"}
    assert figure_rows(main_window, "#relax")
