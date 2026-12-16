"""Spec 136: the grid being put together in the "Grids" window, and what its cells read."""

from pathlib import Path

import pytest

from qe_studio.core.plotting.grid import GridCell, GridSpec, PlotRef, panel_letter
from qe_studio.core.plotting.grid_draft import GridDraft, default_name
from qe_studio.core.plotting.grid_figures import cell_info

A, B, C = (PlotRef(Path(f"/p/{name}"), "bands") for name in "abc")


def test_default_name_is_the_first_free_number():
    assert default_name([]) == "1"
    assert default_name(["1", "3"]) == "2"


def test_panel_letters():
    assert [panel_letter(i) for i in (0, 1, 25, 26, 35)] == ["a", "b", "z", "aa", "aj"]


def test_a_figure_goes_to_the_selection_which_moves_to_the_next_empty_cell():
    draft = GridDraft.new("g")
    assert (draft.rows, draft.cols, draft.letters, draft.selected) == (2, 2, True, (0, 0))
    draft.select((0, 1))
    draft.put(A)
    assert draft.selected == (1, 0)
    draft.put(B)
    draft.put(C)  # (1, 1): the next empty one is around, at the start
    assert draft.selected == (0, 0)
    draft.put(A)
    assert draft.selected == (0, 0)  # full: it stays
    assert draft.letters_by_position() == {(0, 0): "a", (0, 1): "b", (1, 0): "c", (1, 1): "d"}


def test_the_letters_follow_the_filled_cells():
    draft = GridDraft.new("g")
    draft.select((1, 1))
    draft.put(A)
    assert draft.letters_by_position() == {(1, 1): "a"}
    draft.letters = False
    assert draft.letters_by_position() == {}


def test_a_new_figure_in_a_cell_drops_the_title_of_the_old_one():
    draft = GridDraft.new("g")
    draft.put(A)
    draft.select((0, 0))
    draft.set_title("A")
    draft.put(A)
    assert draft.cells[(0, 0)].title == "A"
    draft.select((0, 0))
    draft.put(B)
    assert draft.cells[(0, 0)] == GridCell(0, 0, B)


def test_resize_drops_the_cells_outside_and_keeps_the_selection_inside():
    draft = GridDraft.from_spec(GridSpec("g", 2, 2, [GridCell(0, 0, A), GridCell(1, 1, B)]))
    draft.select((1, 1))
    assert draft.outside(1, 2) == [(1, 1)] and draft.outside(2, 2) == []
    draft.resize(1, 2)
    assert draft.spec().cells == [GridCell(0, 0, A)] and draft.selected == (0, 1)


@pytest.mark.parametrize(
    ("count", "rows", "cols", "left_out"),
    [(1, 1, 1, 0), (2, 1, 2, 0), (3, 2, 2, 0), (5, 2, 3, 0), (36, 6, 6, 0), (40, 6, 6, 4)],
)
def test_composed_from_a_selection(count, rows, cols, left_out):
    refs = [PlotRef(Path(f"/p/{i}"), "bands") for i in range(count)]
    draft, left = GridDraft.composed("g", refs)
    spec = draft.spec()
    assert (spec.rows, spec.cols, left) == (rows, cols, left_out)
    assert [c.ref for c in spec.cells] == refs[:36]
    assert spec.letters and draft.dirty and spec.validate() == []


def test_unsaved_changes():
    draft = GridDraft.new("g")
    assert not draft.dirty
    draft.name = "other"
    assert not draft.dirty  # no figure: nothing to lose
    draft.put(A)
    assert draft.dirty
    draft.mark_saved()
    assert not draft.dirty and draft.saved_as == "other"
    draft.letters = False
    assert draft.dirty
    draft.letters = True
    draft.select((0, 0))
    draft.remove()
    assert draft.dirty  # a saved grid emptied is a change
    draft.forget_saved()
    assert not draft.dirty and draft.saved_as is None


def test_a_saved_grid_opens_unchanged():
    spec = GridSpec("g", 1, 2, [GridCell(0, 1, B), GridCell(0, 0, A)])
    draft = GridDraft.from_spec(spec)
    assert not draft.dirty and not draft.letters
    assert [c.ref for c in draft.spec().cells] == [A, B]  # in reading order


def test_what_a_cell_reads(tmp_path):
    output = tmp_path / "relax.out"
    assert cell_info(PlotRef(output, "relax")).missing
    output.write_text("x")
    info = cell_info(PlotRef(output, "relax"))
    assert not info.missing and info.png is None  # not generated
    assert cell_info(PlotRef(tmp_path, "bands_dos", tmp_path / "gone")).missing
