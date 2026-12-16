"""Temperatures and energies as a list of chips (spec 133): the edits of the text, then the panel of
the Wannier90 figures in the window (the fixtures' slab, whose grid is 50, 100, 200, …, 900 K)."""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

import test_wannier_panel
from figure_tab_helpers import open_figure
from qe_studio.core.calculations.value_list import added, kept, removed, tokens, was_snapped
from qe_studio.core.calculations.wannier90.energies import parse_energies
from qe_studio.core.calculations.wannier90.params import (
    chosen_temperatures,
    parse_temperatures,
    temperature_snap,
)
from qe_studio.core.plotting.plot_file import read_plot_file
from qe_studio.ui.widgets.plot.value_list import ValueList
from test_wannier_panel import field

proj = test_wannier_panel.proj  # the fixture of that file


# -- the text ---------------------------------------------------------------------------------------
def test_a_value_is_added_at_the_end_with_the_comma_as_the_decimal_point():
    assert added("300", "500", parse_temperatures) == "300, 500"
    assert added("0", " 0,5 ", parse_energies) == "0, 0.5"
    assert added("0", "-0,5", parse_energies) == "0, -0.5"
    assert added("500 100;300", "200", parse_temperatures) == "500, 100, 300, 200"


def test_a_value_already_there_does_not_come_in_again():
    assert added("300", "300.0", parse_temperatures) == "300"
    assert added("100 300", "100", parse_temperatures) == "100 300"


@pytest.mark.parametrize("typed", ["abc", "100 200", "100;200", "nan", "inf", "0", "-100", ""])
def test_what_is_not_one_temperature_is_refused(typed):
    assert added("300", typed, parse_temperatures) is None


def test_removing_keeps_the_order_and_the_pieces_the_figure_warns_about():
    assert tokens(" 100 300;500, abc ") == ["100", "300", "500", "abc"]
    assert removed("100 300;500", 1) == "100, 500"


# -- the panel --------------------------------------------------------------------------------------
def values_of(window, label: str = "Temperaturas (K)") -> ValueList:
    return field(window.params.body, label, ValueList)


def chips(widget: ValueList) -> list[str]:
    return [chip.label.text() for chip in widget.chips]


def enter(widget: ValueList, text: str) -> None:
    widget.entry.setText(text)
    widget.entry.returnPressed.emit()


def stored(window, folder, kind: str) -> dict:
    window.plot_settings.flush_now()
    params, __ = read_plot_file(folder, kind)
    return params


def curves(window) -> int:
    return sum(
        1 for line in window.current_plot().figure.axes[0].lines if len(line.get_xdata()) > 2
    )


def test_enter_adds_a_temperature_and_its_x_removes_it(qtbot, main_window, proj):
    folder = proj / "7_w90"
    open_figure(qtbot, main_window, folder, "w90_sigma")
    session = main_window.current_plot().session
    widget = values_of(main_window)
    assert chips(widget) == ["300 K"] and widget.chips[0].remove is None
    assert widget.entry.placeholderText() == "+ K"

    enter(widget, "500")
    assert chips(widget) == ["300 K", "500 K"] and widget.entry.text() == ""
    assert stored(main_window, folder, "w90_sigma")["temperatures"] == "300, 500"
    qtbot.waitUntil(lambda: curves(main_window) == 2, timeout=5000)
    marks = main_window.params.body.marks
    assert marks.labels["temperatures"].changed

    remove = widget.chips[0].remove
    assert remove is not None and remove.accessibleName() == "Remover 300 K"
    remove.click()
    assert chips(widget) == ["500 K"] and widget.chips[0].remove is None
    assert session.params.temperatures == "500"
    assert stored(main_window, folder, "w90_sigma")["temperatures"] == "500"


def test_restore_brings_the_default_chip_back(qtbot, main_window, proj):
    open_figure(qtbot, main_window, proj / "7_w90", "w90_sigma")
    widget = values_of(main_window)
    enter(widget, "500")
    main_window.params.body.marks.headers["transport"].restore.click()
    assert chips(widget) == ["300 K"]
    assert not main_window.params.body.marks.labels["temperatures"].changed


def test_an_energy_takes_a_comma_and_a_text_stays_marked(qtbot, main_window, proj):
    folder = proj / "7_w90"
    open_figure(qtbot, main_window, folder, "w90_sigma_t")
    session = main_window.current_plot().session
    widget = values_of(main_window, "Energias μ − E_F (eV)")
    enter(widget, "0,5")
    assert chips(widget) == ["0 eV", "0.5 eV"]

    enter(widget, "abc")
    assert widget.entry.text() == "abc" and widget.entry.property("invalid")
    assert chips(widget) == ["0 eV", "0.5 eV"] and session.params.energies == "0, 0.5"
    widget.entry.textEdited.emit("ab")  # typing again takes the mark away
    assert not widget.entry.property("invalid")


def test_a_stored_text_opens_as_chips_and_is_not_written_again(qtbot, window_factory, proj):
    folder = proj / "7_w90"
    window = window_factory()
    open_figure(qtbot, window, folder, "w90_sigma")
    window.params.set_param("temperatures", "100 300;500")  # as it could be typed before
    window.plot_settings.flush_now()
    window.close()

    window = window_factory()
    open_figure(qtbot, window, folder, "w90_sigma")
    assert chips(values_of(window)) == ["100 K", "300 K", "500 K"]
    assert window.current_plot().session.params.temperatures == "100 300;500"
    assert stored(window, folder, "w90_sigma")["temperatures"] == "100 300;500"


def test_a_typed_temperature_off_the_grid_becomes_the_nearest_one(qtbot, main_window, proj):
    folder = proj / "7_w90"
    open_figure(qtbot, main_window, folder, "w90_sigma")
    widget = values_of(main_window)
    enter(widget, "250")  # as near 200 as 300: the lower, as the figure takes it
    assert chips(widget) == ["300 K", "200 K"]
    assert stored(main_window, folder, "w90_sigma")["temperatures"] == "300, 200"
    qtbot.waitUntil(lambda: curves(main_window) == 2, timeout=5000)
    assert "não está na grade" not in main_window.params.body.notes.text()


def test_a_stored_temperature_off_the_grid_keeps_its_chip_and_the_panel_warns(
    qtbot, main_window, proj
):
    open_figure(qtbot, main_window, proj / "7_w90", "w90_sigma")
    main_window.params.set_param("temperatures", "250")  # as an older .plot could hold it
    main_window.params.body.refresh_values()
    assert chips(values_of(main_window)) == ["250 K"]
    note = "T = 250 K não está na grade do BoltzWann: usada 200 K"
    notes = main_window.params.body.notes
    qtbot.waitUntil(lambda: note in notes.text(), timeout=5000)


def test_a_temperature_that_snaps_onto_one_in_the_list_shows_it(qtbot, main_window, proj):
    open_figure(qtbot, main_window, proj / "7_w90", "w90_sigma")
    widget = values_of(main_window)
    enter(widget, "302")  # the 300 K that is there
    assert chips(widget) == ["300 K"]
    assert widget.entry.text() == "300" and widget.entry.selectedText() == "300"
    enter(widget, "300")  # the same value as the one there: nothing to show
    assert chips(widget) == ["300 K"] and widget.entry.text() == ""


def test_an_empty_text_shows_the_default_the_figure_uses(qtbot, main_window, proj):
    open_figure(qtbot, main_window, proj / "7_w90", "w90_sigma")
    main_window.params.set_param("temperatures", "")
    main_window.params.body.refresh_values()
    assert chips(values_of(main_window)) == ["300 K"]
    assert not main_window.params.body.marks.labels["temperatures"].changed


# -- the temperature snaps to the grid of the data ------------------------------------------------
GRID = np.array([50.0, 100.0, 200.0, 300.0, 400.0, 500.0, 600.0, 700.0, 800.0, 900.0])


def test_a_typed_temperature_becomes_the_nearest_of_the_grid():
    snap = temperature_snap(GRID)
    assert snap is not None
    assert added("300", "250", parse_temperatures, snap) == "300, 200"  # two as near: the lower
    assert added("300", "10", parse_temperatures, snap) == "300, 50"
    assert added("300", "5000", parse_temperatures, snap) == "300, 900"
    assert added("300", "520,5", parse_temperatures, snap) == "300, 500"
    assert added("300", "303", parse_temperatures, snap) == "300"  # lands on one already there


def test_only_a_temperature_the_parser_takes_is_a_point_to_snap_to():
    assert temperature_snap(None) is None
    assert temperature_snap(np.array([])) is None
    assert temperature_snap(np.array([np.nan, np.inf, 0.0, -5.0])) is None
    snap = temperature_snap(np.array([0.0, np.nan, 50.0, 100.0]))
    assert snap is not None and snap(10) == 50.0


def test_a_snap_the_parser_refuses_leaves_the_value_as_typed():
    assert added("300", "10", parse_temperatures, lambda value: 0.0) == "300, 10"


def test_what_was_typed_is_told_from_what_is_kept():
    snap = temperature_snap(GRID)
    assert kept("302", parse_temperatures, snap) == "300"
    assert was_snapped("302", "300")
    assert not was_snapped("300", "300") and not was_snapped("300,0", "300")
    assert kept("abc", parse_temperatures, snap) is None


@given(st.floats(min_value=0.1, max_value=1e5))
def test_the_chip_is_the_curve(value):
    snap = temperature_snap(GRID)
    assert snap is not None
    indices, __ = chosen_temperatures(repr(value), GRID)
    assert snap(value) == GRID[indices[0]]
