"""Plot parameters panel (PRD §2.1.2 plot mode): one tuning body per open plot."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QSettings, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QLabel,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ....core.calculations.base import Dataset
from ....core.calculations.params import CommonParams
from ....core.plotting.session import PlotSession
from ....i18n import _
from ...theme.manager import ThemeManager
from ..common import IconButton, PanelHeader, set_variant
from .figure_nav import FigureLine
from .panel_bars import GenerateButton, PanelFooter
from .params_body import ParamsBody


class ParamsPanel(QWidget):
    """Header, "Gerar Plot", the line of the figure on show (a calculation with several, spec 134), a
    stack of per-session bodies (switching tabs keeps each plot's widgets) and the footer (spec
    132).

    A body is built the first time its session is bound and dropped by ``discard`` when the plot
    tab closes (or rebuilt by ``bind`` when its schema changed). Every body sits in its own scroll
    area, which keeps the scroll position too.
    """

    changed = pyqtSignal(str)  # parameter name
    back_requested = pyqtSignal()
    remap_requested = pyqtSignal()
    generate_requested = pyqtSignal()
    restore_requested = pyqtSignal()
    export_requested = pyqtSignal()
    sources_requested = pyqtSignal()  # the other folders of the current plot (spec 114)
    action_requested = pyqtSignal(object, str)  # a panel button: session, field name (spec 122)
    figure_step_requested = pyqtSignal(int)  # the ‹ › of the figure's line (spec 134)

    def __init__(
        self,
        theme: ThemeManager,
        parent: QWidget | None = None,
        settings: QSettings | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("paramsPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.theme, self.settings = theme, settings
        self.session: PlotSession[Dataset, CommonParams] | None = None
        self._bodies: dict[str, ParamsBody] = {}  # by plot key
        self._scrolls: dict[str, QScrollArea] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = PanelHeader(theme, _("Ajuste do gráfico"), "tune")
        self.back_button = header.add_button(
            IconButton(theme, "account_tree", _("Voltar à árvore"))
        )
        self.back_button.clicked.connect(self.back_requested)
        layout.addWidget(header)
        # Plots and saves the selected folder whatever ``ui.auto_generate_plot`` says (the sidebar
        # "Plot"), or the bands + DOS figure of two folders selected in the grid (``GeneratePlot``).
        self.generate_button = GenerateButton(theme)
        self.generate_button.setToolTip(
            _(
                "Detectar o tipo de cálculo, plotar a pasta selecionada e salvar em plots/ (Ctrl+G).\n"
                "Com uma pasta de bandas e uma de PDOS selecionadas na grade: Bandas com DOS."
            )
        )
        self.generate_button.clicked.connect(self.generate_requested)
        bar = QWidget()
        bar_layout = QVBoxLayout(bar)
        bar_layout.setContentsMargins(10, 8, 10, 4)
        bar_layout.setSpacing(8)
        bar_layout.addWidget(self.generate_button)
        self.figure_line = FigureLine(theme)
        self.figure_line.step_requested.connect(self.figure_step_requested)
        bar_layout.addWidget(self.figure_line)
        layout.addWidget(bar)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self._placeholder_page = self._placeholder()
        self.stack.addWidget(self._placeholder_page)
        self.footer = PanelFooter(theme)
        self.footer.restore_requested.connect(self.restore_requested)
        self.footer.export_requested.connect(self.export_requested)
        self.footer.hide()
        layout.addWidget(self.footer)

    @property
    def body(self) -> QWidget:
        """The widget on screen: the current plot's body, or the "generate a plot" hint."""
        body = self._bodies.get(self.session.key) if self.session is not None else None
        return body if body is not None else self._placeholder_page

    # -- binding --------------------------------------------------------------------------------
    def bind(self, session: PlotSession[Dataset, CommonParams] | None) -> None:
        """Show the body of ``session`` (built if new or if its schema changed) with fresh values."""
        self.session = session
        self.figure_line.show_for(session)
        if session is None:
            self.stack.setCurrentWidget(self._placeholder_page)
            self.footer.hide()
            return
        key = session.key
        body = self._bodies.get(key)
        if body is not None and (
            body.session is not session
            or body.schema != session.module.param_schema(session.dataset)
        ):
            self.discard(key)
            self.session = session
            self.figure_line.show_for(session)
            body = None
        if body is None:
            body = self._build(session)
        self.stack.setCurrentWidget(self._scrolls[session.key])
        body.refresh_values()
        self.footer.show_for(session.kind, session.module.plot_file)

    def discard(self, key: str) -> None:
        """Drop the body of the plot ``key`` (its tab closed or it is being regenerated)."""
        body = self._bodies.pop(key, None)
        scroll = self._scrolls.pop(key, None)
        if body is None or scroll is None:
            return
        if self.session is not None and self.session.key == key:
            self.session = None
            self.figure_line.show_for(None)
            self.stack.setCurrentWidget(self._placeholder_page)
            self.footer.hide()
        self.stack.removeWidget(scroll)
        scroll.deleteLater()

    def refresh_values(self) -> None:
        """Push current parameter values into the widgets (after pan/zoom, reference change)."""
        body = self._current()
        if body is not None:
            body.refresh_values()

    def set_param(self, name: str, value: Any) -> None:
        """Edit a parameter of the current plot as if the user had changed its widget."""
        body = self._current()
        if body is not None:
            body.set_param(name, value)

    def update_readout(self) -> None:
        body = self._current()
        if body is not None:
            body.update_readout()

    # -- construction ---------------------------------------------------------------------------
    def _current(self) -> ParamsBody | None:
        return self._bodies.get(self.session.key) if self.session is not None else None

    def _build(self, session: PlotSession[Dataset, CommonParams]) -> ParamsBody:
        body = ParamsBody(self.theme, session, self.settings)
        body.changed.connect(self.changed)
        body.remap_requested.connect(self.remap_requested)
        body.sources_requested.connect(self.sources_requested)
        body.action_requested.connect(self.action_requested)
        scroll = QScrollArea()
        scroll.setObjectName("paramsScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        self.stack.addWidget(scroll)
        self._bodies[session.key] = body
        self._scrolls[session.key] = scroll
        return body

    def _placeholder(self) -> QWidget:
        page = QWidget()
        page.setObjectName("paramsBody")
        layout = QVBoxLayout(page)
        hint = set_variant(
            QLabel(_("Gere um gráfico (botão “Gerar Plot”)\npara ajustar os parâmetros.")),
            "fieldLabel",
        )
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
        layout.addWidget(hint)
        layout.addStretch(1)
        return page
