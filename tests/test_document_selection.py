"""What is checked in "Exportar projeto" (spec 146 R1, R5, R8), without widgets."""

from pathlib import Path

import pytest

from document_helpers import item, node
from qe_studio.core.plotting.document.outline import FigureKey
from qe_studio.core.plotting.document.selection import Check, Selection, TextKind
from qe_studio.core.plotting.thumbs import FigureState

ROOT = Path("/raiz/ilita")
BULK, SURFACES = ROOT / "Bulk", ROOT / "Surfaces"
O1 = SURFACES / "001/O1"
BANDS, O1_BANDS = FigureKey(BULK / "1_bands", "bands"), FigureKey(O1 / "1_bands", "bands")
PDOS = FigureKey(BULK / "2_PDOS", "pdos")
DESCRIPTION, METHOD = TextKind.DESCRIPTION, TextKind.METHOD


@pytest.fixture
def selection() -> Selection:
    """Bulk: bands generated, PDOS not generated, a note. Surfaces/001/O1: bands stale and a figure
    that cannot open."""
    return Selection(
        node(
            ROOT,
            node(
                BULK,
                node(BULK / "1_bands", figures=[item(*BANDS)]),
                node(BULK / "2_PDOS", figures=[item(*PDOS, FigureState.NONE)]),
                note=True,
            ),
            node(
                SURFACES,
                node(
                    SURFACES / "001",
                    node(
                        O1,
                        node(
                            O1 / "1_bands",
                            figures=[
                                item(*O1_BANDS, FigureState.STALE),
                                item(O1 / "1_bands", "w90_zt", FigureState.UNAVAILABLE),
                            ],
                        ),
                    ),
                ),
            ),
        )
    )


def test_the_generated_and_the_stale_start_checked(selection):
    assert selection.figures == {BANDS, O1_BANDS}
    assert selection.notes == {BULK}


def test_a_folder_checks_what_is_below_it(selection):
    selection.set_all(False)
    assert selection.empty
    selection.set_folder(SURFACES, True)
    assert selection.figures == {O1_BANDS}
    assert selection.folder_state(SURFACES) is Check.ALL
    assert selection.folder_state(ROOT) is Check.PARTIAL


def test_unchecking_one_leaves_the_folders_above_in_between(selection):
    selection.set_all(True)
    assert selection.folder_state(ROOT) is Check.ALL
    selection.set_figure(PDOS, False)
    assert selection.folder_state(BULK / "2_PDOS") is Check.NONE
    assert selection.folder_state(BULK) is Check.PARTIAL
    assert selection.folder_state(ROOT) is Check.PARTIAL
    assert selection.folder_state(SURFACES) is Check.ALL


def test_a_figure_that_cannot_open_is_never_checked(selection):
    selection.set_all(True)
    selection.set_figure(FigureKey(O1 / "1_bands", "w90_zt"), True)
    assert {key.kind for key in selection.figures} == {"bands", "pdos"}


def test_the_notes_are_checked_together(selection):
    selection.set_all_notes(False)
    assert selection.notes == set() and selection.notes_state() is Check.NONE
    selection.set_all_notes(True)
    assert selection.notes == {BULK} and selection.notes_state() is Check.ALL
    selection.set_note(SURFACES, True)  # it has none
    assert selection.notes == {BULK}


@pytest.mark.parametrize("kind", TextKind)
def test_a_text_starts_in_the_first_figure_of_each_type(selection, kind):
    selection.set_all(True)
    assert selection.texts(kind) == {BANDS, PDOS}
    assert selection.texts_state(kind) is Check.PARTIAL


def test_the_first_is_the_first_one_checked(selection):
    selection.set_figure(BANDS, False)
    assert selection.texts(DESCRIPTION) == {O1_BANDS}


def test_one_box_the_user_touched_stays_as_they_left_it(selection):
    selection.set_text(DESCRIPTION, BANDS, False)
    assert selection.texts(DESCRIPTION) == set()
    assert selection.texts(METHOD) == {BANDS}  # each text has its own boxes
    selection.set_text(DESCRIPTION, O1_BANDS, True)
    selection.set_figure(BANDS, False)
    selection.set_figure(BANDS, True)
    assert selection.texts(DESCRIPTION) == {O1_BANDS}


def test_include_all_covers_the_figures_checked_later(selection):
    selection.set_all_texts(METHOD, True)
    assert selection.texts(METHOD) == {BANDS, O1_BANDS}
    selection.set_figure(PDOS, True)
    assert selection.texts(METHOD) == {BANDS, O1_BANDS, PDOS}
    assert selection.texts_state(METHOD) is Check.ALL
    selection.set_all_texts(METHOD, False)
    assert selection.texts(METHOD) == set()
    assert selection.texts(DESCRIPTION) == {BANDS, PDOS}


def test_include_all_forgets_the_boxes_touched_before(selection):
    selection.set_text(METHOD, BANDS, False)
    selection.set_all_texts(METHOD, True)
    assert BANDS in selection.texts(METHOD)


def test_the_text_of_a_figure_left_out_is_left_out(selection):
    selection.set_all_texts(DESCRIPTION, True)
    selection.set_all(False)
    assert selection.texts(DESCRIPTION) == set()


def test_the_document_has_what_is_checked(selection):
    assert [s.title for s in selection.sections()] == [
        "Bulk",
        "1_bands",
        "Surfaces",
        "001",
        "O1",
        "1_bands",
    ]
    selection.set_all(False)
    selection.set_note(BULK, True)
    assert [(s.title, s.note, s.figures) for s in selection.sections()] == [("Bulk", True, ())]
