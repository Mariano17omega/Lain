"""The one tab of a calculation with several figures (spec 134), as the tests look at it."""

from __future__ import annotations

from qe_studio.core.calculations import module_for
from qe_studio.ui.widgets.plot.figure_view import FigureSetView

FIGURES = module_for("wannier90").figures
WAIT_MS = 30_000


def figure_tabs(window) -> list[FigureSetView]:
    return [w for __, w in window.workspace.items() if isinstance(w, FigureSetView)]


def figures_open(window) -> list[str]:
    """The kinds generated, in every tab of figures."""
    return sorted(s.kind for view in figure_tabs(window) for s in view.sessions)


def loaded(window) -> bool:
    """Nothing of a plot is still being read."""
    workflow = window.plot_workflow
    return not workflow._loading and not workflow.figure_set._pending


def open_figure(qtbot, window, folder, kind: str) -> None:
    """ "Gerar gráfico" on ``folder``, its tab opening on ``kind`` (the figure last seen there)."""
    window.memory.set_last_figure(folder, kind)
    window.generate_plot_for(folder, auto_export=False)

    def shown() -> bool:
        view = window.current_plot()
        return view is not None and view.session.kind == kind and loaded(window)

    qtbot.waitUntil(shown, timeout=WAIT_MS)
