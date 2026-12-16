"""Walking the figures of a calculation with several (spec 134): ‹ name › and the list by group at the
start of the tab's bar (``FigureNav``), and the same ‹ › under "Gerar Plot" in the panel
(``FigureLine``). Both only say what the user asked; ``FigureTabs`` changes the figure."""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QResizeEvent
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QWidget,
    QWidgetAction,
)

from ....core.calculations import figure_parent, module_for
from ....core.plotting.figure_list import FigureList
from ....core.plotting.session import PlotSession
from ....i18n import _
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ..common import IconButton, set_variant
from ..elided_label import ElidedLabel

NAME_WIDTH = 320  # the widest the name in the bar may be, at the base font size
NAME_MIN_WIDTH = 90  # the narrowest it gets before the bar's other buttons give way


class _FigureName(QPushButton):
    """ "group › figure" in the width there is: whole, else the figure alone, else the figure cut."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._group = self._name = ""

    def show_name(self, group: str, name: str) -> None:
        self._group, self._name = group, name
        self.setAccessibleName(self.full_text())
        hint = _("Todas as figuras desta pasta")  # outside the f-string: babel on 3.11 misses it
        self.setToolTip(f"{self.full_text()}\n{hint}")
        self.updateGeometry()
        self._fit()

    def full_text(self) -> str:
        return f"{self._group} › {self._name}" if self._group else self._name

    def sizeHint(self) -> QSize:
        width = self.fontMetrics().horizontalAdvance(self.full_text()) + self._around()
        return QSize(min(width, scaled(NAME_WIDTH)), super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        return QSize(scaled(NAME_MIN_WIDTH), super().minimumSizeHint().height())

    def resizeEvent(self, event: QResizeEvent | None) -> None:
        super().resizeEvent(event)
        self._fit()

    def _around(self) -> int:
        """The padding and the menu's arrow: what the style adds to the text."""
        return scaled(34)

    def _fit(self) -> None:
        metrics, room = self.fontMetrics(), self.width() - self._around()
        text = self.full_text()
        if metrics.horizontalAdvance(text) > room:
            text = metrics.elidedText(self._name, Qt.TextElideMode.ElideRight, room)
        self.setText(text.replace("&", "&&"))


class FigureNav(QWidget):
    """‹, "group › figure" (a menu of every figure by group) and ›."""

    step_requested = pyqtSignal(int)  # -1 the previous figure, 1 the next
    figure_requested = pyqtSignal(str)  # a kind picked in the list

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme = theme
        self._figures: FigureList | None = None
        self._current = ""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(2)
        self.previous = IconButton(
            theme, "chevron_left", _("Anterior (←)"), "plotTool", "text_secondary", "accent", 15
        )
        self.name = set_variant(_FigureName(), "figureName")
        self.menu_of_figures = QMenu(self.name)
        self.name.setMenu(self.menu_of_figures)
        self.next = IconButton(
            theme, "chevron_right", _("Próxima (→)"), "plotTool", "text_secondary", "accent", 15
        )
        for widget in (self.previous, self.name, self.next):
            layout.addWidget(widget)
        self.previous.clicked.connect(self._step_back)
        self.next.clicked.connect(self._step_on)
        self.menu_of_figures.aboutToShow.connect(self.fill_menu)

    def show_figure(self, figures: FigureList, current: str) -> None:
        self._figures, self._current = figures, current
        self.name.show_name(figures.group_of(current), module_for(current).display_name)

    def fill_menu(self) -> None:
        """The list: each group's name (with why it cannot open) over its figures, ✓ on the one on
        show. Filled when it opens: what can open changes with the sources."""
        menu, figures = self.menu_of_figures, self._figures
        menu.clear()
        if figures is None:
            return
        for group, kinds in figures.groups:
            if group:
                reason = figures.group_reason(kinds)
                menu.addAction(_header(menu, f"{group} · {reason}" if reason else group))
            for kind in kinds:
                action = menu.addAction(module_for(kind).display_name)
                assert action is not None
                action.setData(kind)
                action.setEnabled(kind not in figures.unavailable)
                if kind == self._current:
                    action.setIcon(self.theme.icon("check", "accent"))
                action.triggered.connect(
                    lambda _checked=False, k=kind: self.figure_requested.emit(k)
                )

    def _step_back(self) -> None:
        self.step_requested.emit(-1)

    def _step_on(self) -> None:
        self.step_requested.emit(1)


def _header(menu: QMenu, text: str) -> QWidgetAction:
    """A group's name in the list: a label, so it does not look like a figure that cannot open."""
    action = QWidgetAction(menu)
    action.setText(text)
    label = QLabel(text.replace("&", "&&"))
    label.setObjectName("figureGroup")
    action.setDefaultWidget(label)
    action.setEnabled(False)
    return action


class FigureLine(QFrame):
    """The panel's line: the name of the figure on show and ‹ ›. Hidden for a plot that is not one
    of several."""

    step_requested = pyqtSignal(int)

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("figureLine")
        self.theme = theme
        layout = QHBoxLayout(self)
        layout.setContentsMargins(9, 4, 4, 4)
        layout.setSpacing(6)
        self.icon = QLabel()
        self.name = ElidedLabel()
        self.name.setObjectName("figureLineName")
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.previous = IconButton(theme, "chevron_left", _("Figura anterior"), size=14)
        self.next = IconButton(theme, "chevron_right", _("Próxima figura"), size=14)
        layout.addWidget(self.icon)
        layout.addWidget(self.name, 1)
        layout.addWidget(self.previous)
        layout.addWidget(self.next)
        self.previous.clicked.connect(self._step_back)
        self.next.clicked.connect(self._step_on)
        theme.theme_changed.connect(self._refresh_icon)
        self._refresh_icon()
        self.hide()

    def show_for(self, session: PlotSession | None) -> None:
        parent = figure_parent(session.kind) if session is not None else None
        if session is None or parent is None or len(parent.figures) < 2:
            self.hide()
            return
        self.name.set_full_text(session.module.display_name)
        self.show()

    def resizeEvent(self, event: QResizeEvent | None) -> None:
        super().resizeEvent(event)
        self.name.set_budget(self.name.width())

    def _refresh_icon(self) -> None:
        size = QSize(scaled(16), scaled(16))
        self.icon.setPixmap(self.theme.pixmap("bubble_chart", "text_muted", size.width()))

    def _step_back(self) -> None:
        self.step_requested.emit(-1)

    def _step_on(self) -> None:
        self.step_requested.emit(1)
