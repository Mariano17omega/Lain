"""Spec 140: the command palette finds a figure by name ("# Gráficos") and opens it."""

from __future__ import annotations

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap

from figure_tab_helpers import WAIT_MS, figure_tabs
from qe_studio.core.plotting.thumbs import FigureState
from qe_studio.ui.widgets.shell.command_palette import IMAGE_ROLE, MAX_ROWS
from test_command_palette import open_palette, type_query
from test_gallery_ui import settled

from wannier_helpers import FINGERPRINT, answer_2d, wannier_project, write_fingerprint


@pytest.fixture
def wannier(main_window, demo_project):
    folder = wannier_project(demo_project) / "7_w90"
    write_fingerprint(folder)
    answer_2d(main_window.memory, folder)
    return folder


def figure_rows(window, query: str):
    return [row for row in window.command_palette.rows_for(query) if row.figure]


def scanned(qtbot, window) -> None:
    """Open the palette and wait for the scan it asks for (the tab was never shown)."""
    open_palette(window)
    qtbot.waitUntil(
        lambda: not window.gallery.scanning and bool(window.gallery.folders), timeout=WAIT_MS
    )


def test_hash_lists_the_seebeck_figures_of_the_wannier_folder(qtbot, main_window, wannier):
    scanned(qtbot, main_window)
    rows = figure_rows(main_window, "#seebeck")
    assert [r.label for r in rows] == ["Seebeck (S)", "Seebeck (S) × T"]
    assert {r.trail for r in rows} == {"7_w90"}
    assert all(r.key.startswith("figure:w90_seebeck") for r in rows)
    assert main_window.command_palette.rows_for("#seebeck") == rows  # only figures


def test_the_folder_name_is_searched_too(qtbot, main_window, wannier):
    scanned(qtbot, main_window)
    assert figure_rows(main_window, "#7_w90")
    assert not figure_rows(main_window, "#nenhuma-pasta-assim")


def test_unavailable_figures_are_left_out(qtbot, main_window, demo_project):
    folder = wannier_project(demo_project) / "7_w90"
    write_fingerprint(
        folder,
        "".join(line for line in FINGERPRINT.splitlines(keepends=True) if "thermo_pw" not in line),
    )
    answer_2d(main_window.memory, folder)
    scanned(qtbot, main_window)
    data = main_window.gallery.folders[folder]
    locked = {e.name for e in data.figures() if e.thumb.state is FigureState.UNAVAILABLE}
    assert locked
    assert not locked & {r.label for r in figure_rows(main_window, "#")}
    assert figure_rows(main_window, "#seebeck")


def test_without_a_prefix_the_group_follows_the_actions_and_has_at_most_eight(
    qtbot, main_window, wannier
):
    scanned(qtbot, main_window)
    rows = main_window.command_palette.rows_for("g")
    figures = [i for i, r in enumerate(rows) if r.figure]
    assert 0 < len(figures) <= 8
    assert figures == list(range(figures[0], figures[0] + len(figures)))  # one block
    actions = [i for i, r in enumerate(rows) if r.key.startswith("action:")]
    assert actions and max(actions) < figures[0]
    assert len(rows) <= MAX_ROWS
    assert len(figure_rows(main_window, "#")) > 8  # with the prefix there is no such limit


def test_nothing_or_another_prefix_shows_no_figure(qtbot, main_window, wannier):
    scanned(qtbot, main_window)
    for query in ("", ">", "/", "@", ">seebeck", "@seebeck"):
        assert not figure_rows(main_window, query), query


def test_no_figures_in_the_cluster_mode(qtbot, main_window, wannier):
    scanned(qtbot, main_window)
    assert figure_rows(main_window, "#")
    main_window.remote.active = True
    assert not figure_rows(main_window, "#")
    main_window.remote.active = False


def test_a_row_shows_its_thumbnail_and_a_missing_one_the_frame(qtbot, main_window, wannier):
    scanned(qtbot, main_window)
    palette = open_palette(main_window)
    type_query(qtbot, main_window, "#seebeck")
    assert all(r.png is None for r in palette.rows())  # nothing generated yet
    palette.view.grab()  # paints the frame of a figure not generated
    main_window.gallery.open_figure(wannier, "w90_seebeck")
    settled(qtbot, main_window)
    qtbot.waitUntil(
        lambda: any(r.png for r in figure_rows(main_window, "#seebeck")), timeout=WAIT_MS
    )
    open_palette(main_window)
    type_query(qtbot, main_window, "#seebeck")
    row = next(r for r in palette.rows() if r.png)
    index = palette.model.index(palette.rows().index(row), 0)
    assert not index.data(IMAGE_ROLE).isNull()
    assert isinstance(palette.view.grab(), QPixmap)


def test_enter_opens_a_figure_not_generated_in_the_folder_tab(qtbot, main_window, wannier):
    scanned(qtbot, main_window)
    palette = open_palette(main_window)
    assert type_query(qtbot, main_window, "#seebeck")[0] == "Seebeck (S)"
    assert not figure_tabs(main_window)
    qtbot.keyClick(palette.edit, Qt.Key.Key_Return)
    assert not palette.isVisible()
    qtbot.waitUntil(lambda: bool(figure_tabs(main_window)), timeout=WAIT_MS)
    settled(qtbot, main_window)
    (view,) = figure_tabs(main_window)
    assert [s.kind for s in view.sessions] == ["w90_seebeck"]
    assert view.session.dataset is not None  # drawn


def test_a_list_that_grows_while_choosing_keeps_the_chosen_row(qtbot, main_window, wannier):
    scanned(qtbot, main_window)
    palette = main_window.command_palette.palette
    type_query(qtbot, main_window, "#")
    keys = [row.key for row in palette.rows()]
    assert len(keys) > 2
    palette.view.setCurrentIndex(palette.model.index(2, 0))
    assert palette.current_key() == keys[2]
    main_window.gallery.changed.emit()  # a scan burst or a thumbnail arrived
    assert palette.current_key() == keys[2]
    type_query(qtbot, main_window, "#seebeck")  # a new query still starts from the first row
    assert palette.current_key() == palette.rows()[0].key
