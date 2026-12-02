"""Detecting, plotting, tuning and exporting, and the Grids (PRD §3, §4, spec 23).

- ``plot_workflow``: detect → choose or map → load → plot tab → render → export.
- ``plot_button``: the activity bar's "Plot"; ``generate_plot``: the panel's "Gerar Plot" (Ctrl+G).
- ``figure_set``: the figures of a calculation with several (a Wannier90 run, spec 114);
  ``figure_choice``: the panel's "Tipo de gráfico", which of them "Gerar Plot" makes (spec 121).
- ``plot_settings``: the ``<kind>.plot`` files, written off the GUI thread.
- ``plot_export``: saving into ``<simulation>/plots/`` without blocking the window.
- ``grids_controller``: the "Grids" button and window; ``grid_loader``: the sessions of its cells.
- ``panel_actions``: the buttons of the panel, such as "Salvar grandezas" (spec 122).

Their widgets are in ``ui/widgets/plot``. ``plot_controllers`` builds the controllers the main
window only creates (``main_window.py`` has no room for a line each).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .figure_choice import FigureChoiceController
from .grids_controller import GridsController
from .panel_actions import PanelActionController

if TYPE_CHECKING:
    from ..main_window import MainWindow


def plot_controllers(
    window: MainWindow,
) -> tuple[GridsController, FigureChoiceController, PanelActionController]:
    return (
        GridsController.for_window(window),
        FigureChoiceController.for_window(window),
        PanelActionController.for_window(window),
    )
