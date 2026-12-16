"""Spec 26 R4.3, spec 27-2 and spec 150: the band path text of "Criar cálculo" (typed, never
suggested)."""

import pytest
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import QPushButton

from qe_studio.core.calc_create.kpath import (
    KPath,
    KPoint,
    distribute,
    format_path,
    parse_path,
    to_card,
)
from qe_studio.ui.dialogs.calc_create.kpath_editor import EXAMPLE, KPathEditor
from qe_studio.ui.theme.manager import ThemeManager

from calc_helpers import AL_PATH, al, hex_cell, hex_path


@pytest.fixture
def theme(qtbot):
    return ThemeManager("dark")


@pytest.fixture
def editor(qtbot, theme):
    widget = KPathEditor(theme, al().crystal.cell)
    qtbot.addWidget(widget)
    return widget


@pytest.fixture
def hex_editor(qtbot, theme):
    widget = KPathEditor(theme, hex_cell())
    qtbot.addWidget(widget)
    return widget


def type_text(editor: KPathEditor, text: str) -> None:
    editor.text_box.setPlainText(text)


def marked(editor: KPathEditor) -> list[int]:
    """The lines drawn in a mark's color."""
    return [s.cursor.blockNumber() for s in editor.text_box.extraSelections()]


def mark_color(editor: KPathEditor):
    return editor.text_box.extraSelections()[0].format.foreground().color()


def test_empty_editor_is_an_empty_path(editor):
    assert editor.value() == KPath(())
    assert not editor.has_text()
    assert editor.text_box.placeholderText() == EXAMPLE
    assert editor.message.isHidden() and not editor.distribute_button.isEnabled()


def test_there_is_no_suggestion(editor):
    texts = [button.text() for button in editor.findChildren(QPushButton)]
    assert texts == ["Distribuir pelo comprimento", "Restaurar o calculado"]


def test_the_example_is_what_one_types(editor):
    changes = []
    editor.changed.connect(changes.append)
    type_text(editor, EXAMPLE)
    assert [(p.label, p.frac) for p in editor.value().points] == [
        ("X", (0.5, 0.0, 0.0)),
        ("GAMMA", (0.0, 0.0, 0.0)),
    ]
    assert changes == [True] and editor.has_text()


def test_set_path_is_not_a_user_edit_and_keeps_the_path(editor):
    changes = []
    editor.changed.connect(changes.append)
    editor.set_path(AL_PATH)
    assert editor.value() == AL_PATH  # the number of the last point is not in the text
    assert changes == [False]
    assert editor.text_box.toPlainText() == format_path(AL_PATH)
    editor.refresh_marks()
    assert changes == [False]


def test_a_point_typed_after_an_automatic_path_makes_no_break(editor):
    """Wannier90's path from the bands folder ends with ``npts`` = 1 (``wannier/kpath.py``)."""
    points = (KPoint("G", (0.0, 0.0, 0.0), 30), KPoint("X", (0.5, 0.0, 0.0), 1))
    editor.set_path(KPath(points))
    cursor = editor.text_box.textCursor()
    cursor.movePosition(QTextCursor.MoveOperation.End)
    cursor.insertText("\n0.5 0.5 0 20 ! M")
    assert editor.value().breaks == frozenset() and editor.value().weights() == [30, 20, 1]


def test_an_edit_is_read_from_the_text_and_undone_to_the_shown_path(editor):
    editor.set_path(AL_PATH)
    changes = []
    editor.changed.connect(changes.append)
    cursor = editor.text_box.textCursor()
    cursor.movePosition(QTextCursor.MoveOperation.End)
    cursor.insertText("X")  # the label of the last point
    assert editor.value().points[-1].label == "GammaX" and changes == [True]
    editor.text_box.undo()
    assert editor.value() == AL_PATH


def test_a_line_that_cannot_be_read_is_marked_and_named(editor, theme):
    type_text(editor, "0 0 0 20 ! G\nmeio 0 0 20\n0.5 0 0 20 ! X")
    assert marked(editor) == [1] and mark_color(editor) == theme.color("error")
    assert editor.message.text() == "Linha 2: Valor inválido: meio"
    assert editor.message.property("variant") == "dialogError"
    assert editor.value().problems() == ["Linha 2: Valor inválido: meio"]
    assert not editor.distribute_button.isEnabled()
    type_text(editor, "0 0 0 20 ! G\n0.5 0 0 20 ! X")
    assert marked(editor) == [] and editor.message.isHidden()
    assert editor.distribute_button.isEnabled()


def test_the_messages_under_the_box_are_few(editor):
    type_text(editor, "\n".join(["x"] * 40))
    assert len(marked(editor)) == 40 and editor.message.text().count("Linha ") == 5


def test_the_collapsing_segment_is_marked_and_the_mark_follows_the_edits(hex_editor, theme):
    hex_editor.set_path(hex_path())
    assert marked(hex_editor) == [4]  # A→L
    assert mark_color(hex_editor) == theme.color("warning")
    assert hex_editor.message.text().startswith("Segmento A→L colapsa no eixo x do bands.x")
    lines = hex_editor.text_box.toPlainText().split("\n")
    lines[4] = lines[4].replace("  20  !", " 150  !")  # the step shrinks to the one before it
    type_text(hex_editor, "\n".join(lines))
    assert marked(hex_editor) == [] and hex_editor.message.isHidden()
    type_text(hex_editor, "! a comment moves the lines\n" + "\n".join(to_card(hex_path())[1][1:]))
    assert marked(hex_editor) == [5]


def test_the_mark_follows_the_theme(hex_editor, theme):
    hex_editor.set_path(hex_path())
    theme.set_mode("light")
    assert mark_color(hex_editor) == theme.color("warning")


def test_no_marks_without_a_cell(qtbot, theme):
    editor = KPathEditor(theme)
    qtbot.addWidget(editor)
    editor.set_path(hex_path())
    assert marked(editor) == []


def test_distribute_changes_only_the_numbers_of_points(hex_editor):
    text = (
        "! hexagonal\n"
        "0 0 0 20 ! Gamma\n"
        "0.5 0 0      20   # M\n"
        "\n"
        "0.333333333 0.333333333 0 1 ! K\n"
        "0 0 0 20 ! Gamma\n"
        "0 0 0.5 20 ! A"
    )
    type_text(hex_editor, text)
    before = hex_editor.value()
    changes = []
    hex_editor.changed.connect(changes.append)
    hex_editor.distribute_button.click()
    after = hex_editor.value()
    assert changes == [True]
    assert to_card(after) == to_card(distribute(before, hex_cell(), 25))
    lines, was = hex_editor.text_box.toPlainText().split("\n"), text.split("\n")
    assert len(lines) == len(was)
    for index in (0, 3, 4, 6):  # the comment, the blank, the jump and the last point
        assert lines[index] == was[index]
    assert lines[1].endswith(" ! Gamma") and lines[2].endswith("   # M")
    assert lines[1].startswith("0 0 0 ") and lines[2].startswith("0.5 0 0 ")
    hex_editor.text_box.undo()
    assert hex_editor.text_box.toPlainText() == text


def test_distribute_keeps_the_columns(hex_editor):
    hex_editor.set_path(hex_path())
    was = hex_editor.text_box.toPlainText()
    hex_editor.distribute_button.click()
    now = hex_editor.text_box.toPlainText()
    assert now != was
    assert [line.index("!") for line in now.split("\n")] == [
        line.index("!") for line in was.split("\n")
    ]
    assert marked(hex_editor) == []


def test_distribute_uses_the_density_field(hex_editor):
    hex_editor.set_path(hex_path())
    assert hex_editor.density.value() == 25
    hex_editor.density.setValue(10)
    hex_editor.distribute_button.click()
    assert to_card(hex_editor.value()) == to_card(distribute(hex_path(), hex_cell(), 10))


def test_distribute_button_needs_a_cell_and_two_points(qtbot, theme, editor):
    assert not editor.distribute_button.isEnabled()  # no points
    type_text(editor, "0 0 0 20")
    assert not editor.distribute_button.isEnabled()  # one
    type_text(editor, "0 0 0 20\n0.5 0 0 20")
    assert editor.distribute_button.isEnabled()
    assert "comprimento" in editor.distribute_button.toolTip()
    unreadable = KPathEditor(theme)
    qtbot.addWidget(unreadable)
    unreadable.set_path(AL_PATH)
    assert not unreadable.distribute_button.isEnabled()
    assert unreadable.distribute_button.toolTip() == "Estrutura do SCF não legível"
    unreadable.distribute_by_length()  # a click that cannot happen does nothing
    assert unreadable.value() == AL_PATH


def test_restaurar_shows_only_for_an_auto_path_and_empties_the_box(qtbot, editor):
    """Spec 112: an ``auto`` path goes back to the plan's when emptied, and the button does it."""
    assert editor.restore_button.isHidden()
    editor.set_auto(True)
    assert not editor.restore_button.isHidden()
    editor.set_path(AL_PATH)
    with qtbot.waitSignal(editor.changed) as blocker:
        editor.restore_button.click()
    assert blocker.args == [True] and editor.value().points == ()
    assert not editor.has_text()


def test_an_empty_path_shows_an_empty_box(editor):
    editor.set_path(AL_PATH)
    editor.set_path(KPath(()))
    assert editor.text_box.toPlainText() == "" and editor.value() == parse_path("").path
