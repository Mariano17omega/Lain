"""Probe scenario of spec 145: the window that converts a CIF, on a disordered one (every warning)
and on one that is refused. Modules with texts are imported inside the function: the language is
installed before them."""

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


def convert_cif_window(window, project: Path) -> None:
    from cif_helpers import ALTERNATIVE, DISORDERED, write
    from qe_studio.ui.dialogs.convert import CifDialog

    folder = project / "145_cif"
    folder.mkdir()
    controller = window.convert
    controller.open_cif()
    dialog = controller.dialogs["cif"]
    assert isinstance(dialog, CifDialog)
    controller.load(dialog, write(folder, ALTERNATIVE, "split.cif"))
    _until(lambda: dialog.source is not None)
    assert dialog.source is not None and dialog.source.problem
    controller.load(dialog, write(folder, DISORDERED, "clay.cif"))
    wait_for(controller.converted)
    assert dialog.preview is not None and dialog.preview.can_save


SCENARIOS: dict[str, Callable[..., list[str] | None]] = {"convert_cif_window": convert_cif_window}
