"""Probe scenario of spec 144: the two windows that convert a ready pw.x input, each after a conversion
with notes, so every kind of text of theirs is on screen. Modules with texts are imported inside the
function: the language is installed before them."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from i18n_scenarios_55 import wait_for

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def convert_windows(window, project: Path) -> None:
    """The units of an ``alat`` input, whose alat changes, and the ilite with ``ibrav = 0``."""
    from convert_helpers import ALAT, ILITE  # it imports the app's modules
    from qe_studio.ui.dialogs.convert import IbravDialog, UnitsDialog

    folder = project / "144_convert"
    folder.mkdir()
    (folder / "alat.in").write_text(ALAT, encoding="utf-8")
    controller = window.convert

    controller.open_units()
    units = controller.dialogs["units"]
    assert isinstance(units, UnitsDialog)
    controller.load(units, folder / "alat.in")
    wait_for(controller.converted)
    units.cell.setCurrentIndex(units.cell.findText("angstrom"))
    units.positions.setCurrentIndex(units.positions.findText("crystal"))
    units.options_changed()
    wait_for(controller.converted)
    assert units.preview is not None and units.preview.can_save

    controller.open_ibrav()
    ibrav = controller.dialogs["ibrav"]
    assert isinstance(ibrav, IbravDialog)
    controller.load(ibrav, FIXTURES / ILITE)
    wait_for(controller.converted)
    assert ibrav.preview is not None and ibrav.preview.can_save


SCENARIOS: dict[str, Callable[..., list[str] | None]] = {"convert_windows": convert_windows}
