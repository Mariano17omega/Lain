"""Spec 110 R3: "Salvar resumo" in the context menu of a thermo_pw output."""

import shutil

import pytest
from PyQt6.QtCore import QPoint
from PyQt6.QtWidgets import QMenu

from grid_helpers import menu_texts

from conftest import FIXTURES

ITEM = "Salvar resumo"


@pytest.fixture
def menus(monkeypatch):
    shown: list[QMenu] = []
    monkeypatch.setattr(QMenu, "exec", lambda menu, pos: shown.append(menu))
    return shown


@pytest.fixture
def thermo(demo_project):
    shutil.copytree(FIXTURES / "qe71_ilite_thermo", demo_project / "06_thermo")
    shutil.copy(FIXTURES / "si_bands" / "si.scf.out", demo_project / "06_thermo")
    return demo_project / "06_thermo"


def menu_of(window, path, menus) -> QMenu:
    window.service.detect_now(path.parent)
    window._show_item_menu([path], QPoint())
    return menus[-1]


def test_only_a_thermo_pw_output_has_the_item(main_window, thermo, menus):
    texts = menu_texts(menu_of(main_window, thermo / "scf-thermo.out", menus))
    assert texts.index(ITEM) == texts.index("Resumo") + 1
    for other in ("si.scf.out", "scf.in", "thermo_control"):
        assert ITEM not in menu_texts(menu_of(main_window, thermo / other, menus))
    assert ITEM not in menu_texts(menu_of(main_window, thermo, menus))
    main_window._show_item_menu([thermo / "scf-thermo.out", thermo / "scf.in"], QPoint())
    assert ITEM not in menu_texts(menus[-1])


def save(qtbot, window, path, monkeypatch):
    monkeypatch.setattr(
        QMenu,
        "exec",
        lambda menu, pos: next(a for a in menu.actions() if a.text() == ITEM).trigger(),
    )
    window.service.detect_now(path.parent)
    with qtbot.waitSignal(window.summary_export.saved, timeout=10_000) as blocker:
        window._show_item_menu([path], QPoint())
    return blocker.args[0]


def test_it_writes_beside_the_output_and_never_overwrites(
    qtbot, main_window, thermo, monkeypatch, caplog
):
    caplog.set_level("INFO")
    output = thermo / "scf-thermo.out"
    first = save(qtbot, main_window, output, monkeypatch)
    assert first == thermo / "scf-thermo_resumo.md"
    assert "| 1 | 2044.36369 |" in first.read_text(encoding="utf-8")
    toast = main_window.toast.current
    assert toast is not None and toast.text == "Resumo salvo em scf-thermo_resumo.md"
    assert f"export: summary of {output} saved to {first}" in caplog.text
    first.write_text("edited by hand\n")
    second = save(qtbot, main_window, output, monkeypatch)
    assert second == thermo / "scf-thermo_resumo_2.md"
    assert first.read_text() == "edited by hand\n"


def test_a_failure_is_said_in_a_toast(qtbot, main_window, thermo):
    controller = main_window.summary_export
    with qtbot.waitSignal(controller.failed, timeout=10_000) as blocker:
        controller.save(thermo / "gone.out")
    message = blocker.args[0]
    assert message.startswith("Não foi possível salvar o resumo: ")
    assert main_window.toast.current is not None and main_window.toast.current.text == message
    assert not list(thermo.glob("*_resumo*.md"))


def test_closing_waits_for_the_write(qtbot, window_factory, thermo):
    window = window_factory()
    window.summary_export.save(thermo / "scf-thermo.out")
    window.close()
    assert (thermo / "scf-thermo_resumo.md").is_file()
