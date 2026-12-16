"""The one tab of a calculation with several figures (spec 134): a ``PlotView`` whose session changes,
with ‹ name › and "Exportar todas" on its bar and the thumbnail strip below (spec 135).

It holds the sessions generated so far (each with its own parameters, ``.plot`` and export) and shows
one. It decides nothing: ``FigureTabs`` loads, changes the figure and exports.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import partial
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QWidget

from ....core.calculations.base import CalculationModule
from ....core.plotting.figure_list import FigureList
from ....core.plotting.session import PlotSession, plot_key
from ....core.qe.wannier90.sources import Sources
from ....i18n import _
from ...theme.manager import ThemeManager
from ..common import IconButton
from .figure_nav import FigureNav
from .figure_strip import FigureStrip
from .plot_view import PlotView


class FigureSetView(PlotView):
    step_requested = pyqtSignal(int)  # -1 the previous figure, 1 the next
    end_requested = pyqtSignal(int)  # -1 the first figure, 1 the last
    figure_requested = pyqtSignal(str)  # a kind picked in the list
    export_all_requested = pyqtSignal()

    def __init__(
        self,
        theme: ThemeManager,
        session: PlotSession,
        calculation: CalculationModule[Any, Any],
        parent: QWidget | None = None,
    ):
        super().__init__(theme, session, parent)
        self.calculation = calculation  # the module whose ``figures`` these are
        self.generated: dict[str, PlotSession] = {session.kind: session}  # by kind
        self.wanted = session.kind  # the figure asked for; shown when its session is there
        self.sources: Sources | None = None  # the other folders a figure still to generate reads
        self._reasons: dict[str, str] = {}  # kind → why it cannot open, with those sources
        self.strip = FigureStrip(theme)  # filled by ``FigureStrips`` (spec 135 R5)
        layout = self.layout()
        assert layout is not None
        layout.addWidget(self.strip)
        self.strip.figure_requested.connect(self.figure_requested)
        self.nav = FigureNav(theme)
        self.toolbar.row.insertWidget(0, self.nav)
        self.export_all = IconButton(
            theme,
            "download",
            _("Salvar em plots/ cada figura já gerada (Ctrl+Shift+E)"),
            "plotTool",
            "text_secondary",
            "accent",
            15,
        )
        self.export_all.setText(_("Exportar todas"))
        self.export_all.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.toolbar.row.addWidget(self.export_all)
        self.canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # ← → Home End work on it
        for key, signal, value in (
            ("Left", self.step_requested, -1),
            ("Right", self.step_requested, 1),
            ("Home", self.end_requested, -1),
            ("End", self.end_requested, 1),
        ):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(partial(signal.emit, value))
        self.nav.step_requested.connect(self.step_requested)
        self.nav.figure_requested.connect(self.figure_requested)
        self.export_all.clicked.connect(self.export_all_requested)
        self._update_nav()

    @property
    def folder(self) -> Path:
        return self.session.folder

    @property
    def figures(self) -> FigureList:
        """The order and what cannot open; a figure already generated can always be shown."""
        left = {k: r for k, r in self._reasons.items() if k not in self.generated}
        return FigureList.of(self.calculation, left)

    @property
    def sessions(self) -> tuple[PlotSession, ...]:
        """Every generated figure, in the order of the groups."""
        order = self.figures.order()
        return tuple(self.generated[kind] for kind in order if kind in self.generated)

    @property
    def load_keys(self) -> tuple[str, ...]:
        return tuple(plot_key(str(self.folder), kind) for kind in self.calculation.figures)

    def set_sources(self, sources: Sources | None, reasons: Mapping[str, str]) -> None:
        self.sources, self._reasons = sources, dict(reasons)
        self._update_nav()

    def put(self, session: PlotSession) -> None:
        """Keep a figure just loaded; one of the figure on show replaces its drawing."""
        self.generated[session.kind] = session
        if session.kind == self.session.kind:
            self.set_session(session)
        else:
            self._update_nav()

    def show_figure(self, kind: str) -> None:
        if self.generated[kind] is not self.session:
            self.set_session(self.generated[kind])
            self._update_nav()

    def _update_nav(self) -> None:
        self.nav.show_figure(self.figures, self.session.kind)

    @staticmethod
    def shortcut_help() -> list[tuple[str, str, str]]:
        where = _("Gráfico com várias figuras")
        return [
            (_("Figura anterior / próxima"), "← / →", where),
            (_("Primeira / última do contêiner"), "Home / End", where),
        ]
