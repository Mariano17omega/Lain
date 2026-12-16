"""Probe scenario of spec 146: "Exportar projeto", its three pages (what went wrong included) and the
question before replacing. Modules with texts are imported inside the function: the language is
installed before them.

The document itself is a fact: the text of ``main.tex`` without what comes from the figures. The
texts of the methods are checked one by one in ``test_figure_texts.py``."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from i18n_scenarios_55 import wait_for


def _until(condition: Callable[[], bool]) -> None:
    from PyQt6.QtTest import QTest

    for _attempt in range(500):
        if condition():
            return
        QTest.qWait(20)
    raise AssertionError("still waiting")


def project_export_window(window, project: Path) -> None:
    from PyQt6.QtWidgets import QMessageBox

    from qe_studio.core.plotting.document import export
    from qe_studio.core.plotting.document.export import Outcome, Problem
    from qe_studio.core.plotting.document.latex import LatexError
    from qe_studio.ui.dialogs.project_export import ReplaceChoice, replace

    controller = window.project_export
    window._actions["project.export"].trigger()
    _until(
        lambda: controller.dialog is not None and controller.dialog.choices.selection is not None
    )
    dialog = controller.dialog
    dialog.choices.set_latex(False)
    dialog.choices._check_every(True)
    controller.set_destination(project)  # inside the simulations: refused
    wait_for(controller.checked)
    dialog.start(export._("Gerando o PDF…"))
    folder = project / "doc"
    missing = (Problem("Bulk/notes.md", "x"),)
    dialog.show_outcome(
        Outcome(folder, folder / "a.pdf", True, missing, missing, True, LatexError("Boom", 3))
    )
    question = QMessageBox.exec
    QMessageBox.exec = lambda _box: 0  # ``ask_replace`` is modal: its texts are read by the catalog
    try:
        assert replace.ask_replace(dialog, folder, folder) is ReplaceChoice.CANCEL
    finally:
        QMessageBox.exec = question


SCENARIOS: dict[str, Callable[..., list[str] | None]] = {
    "project_export_window": project_export_window
}
