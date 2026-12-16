"""Detecting, plotting, tuning and exporting, and the Grids (PRD §3, §4, spec 23).

- ``plot_workflow``: detect → choose or map → load → plot tab → render → export.
- ``plot_button``: the activity bar's "Plot"; ``generate_plot``: the panel's "Gerar Plot" (Ctrl+G).
- ``plot_tabs``: which workspace tab shows which plot.
- ``figure_set``: the figures of a calculation with several (a Wannier90 run, spec 114);
  ``figure_tabs``: the one tab of each folder that holds them (spec 134).
- ``plot_settings``: the ``<kind>.plot`` files, written off the GUI thread.
- ``plot_export``: saving into ``<simulation>/plots/`` without blocking the window.
- ``grids_controller``: the "Grids" button and window (spec 136), and "Montar grade";
  ``grid_loader``: the sessions of its cells.
- ``panel_actions``: the buttons of the panel, such as "Salvar grandezas" (spec 122).
- ``gallery_controller``: the "Gráficos" tab (spec 135), with ``thumbnails`` (one of every figure
  drawn), ``stale_figures`` (the warning of changed files), ``figure_strips`` (under a folder's tab),
  ``figure_open`` (what a click opens) and ``selection_export``.

Their widgets are in ``ui/widgets/plot``. ``plot_controllers`` builds the controllers the main
window only creates (``main_window.py`` has no room for a line each).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .gallery_controller import GalleryController
from .grids_controller import GridsController
from .panel_actions import PanelActionController

if TYPE_CHECKING:
    from ..main_window import MainWindow


def plot_controllers(
    window: MainWindow,
) -> tuple[GridsController, PanelActionController, GalleryController]:
    grids = GridsController.for_window(window)
    panel_actions = PanelActionController.for_window(window)
    gallery = GalleryController.for_window(window)
    gallery.compose_requested.connect(grids.compose)
    return grids, panel_actions, gallery
