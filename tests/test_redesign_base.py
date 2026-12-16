"""The visual base of the redesign (spec 128): tokens, measures, titles and the new pieces."""

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QPushButton

from qe_studio.core.calculations import REGISTRY
from qe_studio.core.calculations.wannier90.params import SECTION_SLACK
from qe_studio.core.detection import detect_folder
from qe_studio.core.sniff import SniffCache
from qe_studio.ui.theme.manager import THEMES, ThemeManager, load_tokens
from qe_studio.ui.theme.scale import scaled
from qe_studio.ui.widgets.callout import Callout
from qe_studio.ui.widgets.common import PanelHeader
from qe_studio.ui.widgets.files.pane_tabs import PaneTabs
from qe_studio.ui.widgets.plot.param_widgets import Section, remembered_section
from qe_studio.ui.widgets.segmented import SegmentedControl
from qe_studio.ui.widgets.status_dot import StatusDot
from qe_studio.ui.widgets.stepper import Stepper

from conftest import copy_fixture

NEW_ICONS = ("search", "check", "lock", "chevron_left")


@pytest.fixture
def theme(qapp):
    manager = ThemeManager("dark")
    manager.apply()
    yield manager
    manager.set_font_scale(1.0)  # the scale is global


def detect(folder):
    return detect_folder(folder, sniff=SniffCache().sniff)


# -- tokens and badges --------------------------------------------------------------------------
@pytest.mark.parametrize("name", THEMES)
def test_the_new_tokens_are_in_both_themes(name):
    tokens = load_tokens(name)
    for token in ("badge_w90_bg", "badge_w90_fg", "badge_w90_border", "stale", "overlay"):
        assert token in tokens
    assert tokens["thumb_paper"] == "#ffffff"


def test_wannier90_and_thermo_pw_badges_have_their_own_colours(tmp_path):
    (w90,) = detect(copy_fixture("qe71_ilite_wannier", tmp_path))
    thermo = detect(copy_fixture("qe71_ilite_thermo", tmp_path))
    (tpw,) = [result for result in thermo if result.badge == "TPW"]
    assert w90.badge_token == "w90" and tpw.badge_token is None  # the generic, "other"
    figures = [module for module in REGISTRY if module.kind in w90.module.figures]
    assert len(figures) == 19 and {module.badge_token for module in figures} == {"w90"}
    for name in THEMES:
        tokens = load_tokens(name)
        assert tokens["badge_w90_fg"] != tokens["badge_other_fg"]


# -- titles -------------------------------------------------------------------------------------
def test_a_section_title_is_written_as_it_is(theme):
    section = remembered_section(theme, None, "p", SECTION_SLACK.id, SECTION_SLACK.title, True)
    assert section.header.text() == "κ_L (Slack)"


# -- measures -----------------------------------------------------------------------------------
@pytest.mark.parametrize("scale", [1.0, 1.6])
def test_buttons_are_30_px_and_the_small_ones_26(qtbot, theme, scale):
    theme.set_font_scale(scale)
    normal, small = QPushButton("Ok"), QPushButton("Ok")
    small.setProperty("compact", True)
    for button in (normal, small):
        qtbot.addWidget(button)
        button.show()
    assert normal.sizeHint().height() == scaled(28) + 2
    assert small.sizeHint().height() == scaled(24) + 2


def test_the_window_has_the_measures_of_the_model(qtbot, main_window):
    window = main_window
    window.resize(1440, 900)
    window.show()
    qtbot.waitExposed(window)
    activity = window.activity
    assert activity.width() == 64
    assert (activity.tree.width(), activity.tree.height()) == (63, 48)
    assert activity.tree.x() == 0  # the stroke of the active item is at the window's edge
    # The panel headers, and the files column's tab row (spec 129 R5), as tall as each other.
    headers = [h for h in window.findChildren((PanelHeader, PaneTabs)) if h.isVisible()]
    assert {header.height() for header in headers} == {38} and len(headers) >= 2
    tabs = window.workspace.tabs
    tabs.addTab(QLabel(), "scf.out")
    assert tabs.bar.sizeHint().height() == 38
    tree = window.explorer.tree
    assert tree.visualRect(tree.model().index(0, 0, tree.rootIndex())).height() == 26


def test_the_active_item_has_a_stroke_at_the_edge(qtbot, main_window):
    main_window.show()
    qtbot.waitExposed(main_window)
    button = main_window.activity.tree
    accent = main_window.theme.color("accent").name()
    edge = (1, button.height() // 2)
    button.setChecked(True)
    assert button.grab().toImage().pixelColor(*edge).name() == accent
    button.setChecked(False)
    assert button.grab().toImage().pixelColor(*edge).name() != accent


def test_the_selected_row_of_the_tree_has_a_stroke(qtbot, main_window):
    main_window.show()
    qtbot.waitExposed(main_window)
    tree = main_window.explorer.tree
    index = tree.model().index(0, 0, tree.rootIndex())
    tree.setCurrentIndex(index)
    y = tree.visualRect(index).top() + 2  # above the arrow of the indentation
    image = tree.viewport().grab().toImage()
    assert image.pixelColor(0, y).name() == main_window.theme.color("accent").name()
    # One layer of accent_soft along the whole row, indentation included.
    right = tree.viewport().width() - 3
    assert image.pixelColor(6, y).name() == image.pixelColor(right, y).name()


# -- the pieces ---------------------------------------------------------------------------------
def test_a_segmented_control_keeps_one_option_on(qtbot, theme):
    control = SegmentedControl()
    qtbot.addWidget(control)
    control.add("a", "Padrão")
    control.add("b", "Avançado")
    assert control.checked() == ["a"]
    with qtbot.waitSignals([control.toggled, control.toggled]):
        control.set_checked("b")
    assert control.checked() == ["b"]
    control.buttons["b"].click()  # a click on the one that is on changes nothing
    assert control.checked() == ["b"]


def test_a_segmented_control_may_have_several_on(qtbot, theme):
    control = SegmentedControl(exclusive=False)
    qtbot.addWidget(control)
    control.add("tree", "Árvore")
    control.add("grid", "Grade")
    assert control.checked() == []
    control.set_checked("tree")
    control.set_checked("grid")
    with qtbot.waitSignal(control.toggled) as blocker:
        control.buttons["tree"].click()
    assert blocker.args == ["tree", False] and control.checked() == ["grid"]


def test_a_callout_has_its_level_and_its_action(qtbot, theme):
    callout = Callout(theme, "warn", "Precisa do thermo_pw")
    qtbot.addWidget(callout)
    assert callout.property("level") == "warn" and callout.button.isHidden()
    callout.set_action("Definir pasta…")
    callout.set_level("error")
    assert callout.property("level") == "error" and not callout.button.isHidden()
    with qtbot.waitSignal(callout.action):
        callout.button.click()
    with pytest.raises(ValueError):
        callout.set_level("loud")


def test_a_stepper_marks_what_is_done(qtbot, theme):
    stepper = Stepper(theme, ["Listar", "Prévia", "Transferir"])
    qtbot.addWidget(stepper)
    assert [mark.state for mark in stepper.marks] == ["current", "todo", "todo"]
    stepper.set_current(1)
    assert [mark.state for mark in stepper.marks] == ["done", "current", "todo"]
    assert [label.property("state") for label in stepper.names] == ["done", "current", "todo"]
    stepper.set_current(3)
    assert {mark.state for mark in stepper.marks} == {"done"}
    stepper.grab()  # paints


def test_a_status_dot_takes_any_token(qtbot, theme):
    dot = StatusDot(theme)
    qtbot.addWidget(dot)
    assert (dot.width(), dot.height()) == (7, 7)
    assert dot.grab().toImage().pixelColor(3, 3).name() == theme.color("stale").name()
    dot.set_token("accent")
    assert dot.grab().toImage().pixelColor(3, 3).name() == theme.color("accent").name()


def test_a_section_takes_an_icon_and_something_at_its_right(qtbot, theme):
    plain = Section(theme, "Energia")
    section = Section(theme, "Energia", icon="bolt")
    for widget in (plain, section):
        qtbot.addWidget(widget)
        widget.resize(300, 100)
        widget.show()
    assert plain.header.iconSize().width() == 12
    assert (section.header.iconSize().width(), section.header.iconSize().height()) == (32, 14)
    assert section.header_row.height() == 34  # whatever room the section is given
    note = QLabel("2")
    section.add_trailing(note)
    assert note.parentWidget() is section.header_row
    qtbot.waitUntil(note.isVisible)  # a layout shows a late child on the next event loop turn
    qtbot.mouseClick(section.header, Qt.MouseButton.LeftButton)
    assert not section.body.isVisible() and note.isVisible()


@pytest.mark.parametrize("name", NEW_ICONS)
def test_the_new_icons_render(theme, name):
    image = theme.pixmap(name, "text", 20).toImage()
    assert any(
        image.pixelColor(x, y).alpha() for x in range(image.width()) for y in range(image.height())
    )
