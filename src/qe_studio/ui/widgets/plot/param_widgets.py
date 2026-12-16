"""Building blocks of the plot parameters panel: color swatch, accordion section, series list, and
the button of a field of kind ``"action"`` (spec 122)."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QRect, QSettings, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ....core.calculations.params import ParamField
from ....i18n import _
from ...theme.manager import ThemeManager
from ..common import set_variant

ARROW_PX = 12
SECTION_ICON_PX = 14
ARROW_GAP = 6  # between the arrow and the section's icon
# The icon of a section of the tuning panel, by its id (spec 132 R2): never by the kind of plot.
SECTION_ICONS = {
    "files": "description",
    "energy": "monitoring",
    "convergence": "monitoring",
    "transport": "monitoring",
    "x_axis": "analytics",
    "slack": "analytics",
    "projections": "bar_chart",
    "w90_dos": "bar_chart",
    "relaxation": "polyline",
    "surface": "info",
    "style": "edit",
    "legend": "view_list",
    "figure": "image",
    "export": "download",
}
OTHER_SECTION_ICON = "tune"


class ColorButton(QToolButton):
    color_changed = pyqtSignal(str)

    def __init__(self, color: str, parent: QWidget | None = None):
        super().__init__(parent)
        set_variant(self, "swatch")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_color(color)
        self.clicked.connect(self._pick)

    def set_color(self, color: str) -> None:
        self.color = color
        self.setStyleSheet(f"background: {color};")
        self.setToolTip(color)
        self.setAccessibleName(_("Cor: {color}").format(color=color))

    def _pick(self) -> None:
        chosen = QColorDialog.getColor(QColor(self.color), self, _("Escolher cor"))
        if chosen.isValid():
            self.set_color(chosen.name())
            self.color_changed.emit(chosen.name())


class _HeaderBar(QWidget):
    """A section's header row: a click on its empty part opens and closes it too."""

    clicked = pyqtSignal()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        inside = self.rect().contains(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and inside:
            self.clicked.emit()


class Section(QWidget):
    """Collapsible accordion section with a 40/60 label/field grid.

    Its header has the arrow, an optional ``icon`` of 14 px and the title, written as it is (a Greek
    symbol in capitals is another letter); ``add_after_title`` puts a widget right after the title and
    ``add_trailing`` widgets at the right of the header.
    """

    opened_changed = pyqtSignal(bool)  # the user opened or closed it

    def __init__(
        self,
        theme: ThemeManager,
        title: str,
        opened: bool = True,
        parent: QWidget | None = None,
        *,
        section_id: str = "",
        icon: str = "",
    ):
        super().__init__(parent)
        self.theme = theme
        self.title = title
        self.id = section_id
        self.icon_name = icon
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.header = set_variant(QToolButton(), "sectionHeader")
        self.header.setText(title)
        self.header.setCheckable(True)
        self.header.setChecked(opened)
        self.header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.header.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        width = ARROW_PX + (ARROW_GAP + SECTION_ICON_PX if icon else 0)
        self.header.setIconSize(QSize(width, SECTION_ICON_PX if icon else ARROW_PX))
        self.header_row = set_variant(_HeaderBar(), "sectionBar")
        self.header_row.clicked.connect(self.header.toggle)
        self.header_row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.header_row.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        row = QHBoxLayout(self.header_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(self.header, 1)
        self._header_layout = row
        self.body = set_variant(QWidget(), "sectionBody")
        self.body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.body.setVisible(opened)
        self.grid = QGridLayout(self.body)
        self.grid.setContentsMargins(10, 6, 8, 8)
        self.grid.setHorizontalSpacing(6)
        self.grid.setVerticalSpacing(4)
        self.grid.setColumnStretch(0, 2)
        self.grid.setColumnStretch(1, 3)
        layout.addWidget(self.header_row)
        layout.addWidget(self.body)
        self.header.toggled.connect(self._toggle)
        theme.theme_changed.connect(self._refresh_icon)
        self._refresh_icon()

    def add_after_title(self, widget: QWidget) -> None:
        """``widget`` right after the title, with the free space of the header after it."""
        self.header.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self._header_layout.setStretch(0, 0)
        self._header_layout.insertWidget(1, widget, 0, Qt.AlignmentFlag.AlignVCenter)
        self._header_layout.insertStretch(2, 1)

    def add_trailing(self, widget: QWidget) -> None:
        """``widget`` at the right of the header, which stays usable with the section closed."""
        self._header_layout.setContentsMargins(0, 0, 8, 0)
        self._header_layout.addWidget(widget)

    def add_row(
        self,
        label: str,
        widget: QWidget,
        tooltip: str = "",
        *,
        cell: Callable[[QLabel], QWidget] | None = None,
    ) -> QLabel:
        """A label / field row; returns the label (a row that comes and goes hides both). ``cell``
        wraps the label in what the row shows in its place."""
        row = self.grid.rowCount()
        text = set_variant(QLabel(label), "fieldLabel")
        text.setToolTip(tooltip)
        text.setMinimumWidth(0)
        text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        widget.setMinimumWidth(0)
        widget.setSizePolicy(QSizePolicy.Policy.Ignored, widget.sizePolicy().verticalPolicy())
        widget.setToolTip(tooltip or widget.toolTip())
        if not widget.accessibleName():  # a check box has no text of its own: the field's label
            widget.setAccessibleName(label)
        self.grid.addWidget(cell(text) if cell else text, row, 0)
        self.grid.addWidget(widget, row, 1)
        return text

    def add_full(self, widget: QWidget) -> None:
        self.grid.addWidget(widget, self.grid.rowCount(), 0, 1, 2)

    def _toggle(self, open_: bool) -> None:
        self.body.setVisible(open_)
        self._refresh_icon()
        self.opened_changed.emit(open_)

    def _refresh_icon(self, *_args) -> None:
        arrow = "expand_more" if self.header.isChecked() else "chevron_right"
        if not self.icon_name:
            self.header.setIcon(self.theme.icon(arrow, "text_muted", size=ARROW_PX))
            return
        self.header.setIcon(QIcon(self._arrow_and_icon(arrow)))

    def _arrow_and_icon(self, arrow: str) -> QPixmap:
        """A tool button has one icon: the arrow and the section's own, side by side."""
        ratio = self.devicePixelRatioF()
        size = self.header.iconSize()
        pixmap = QPixmap(round(size.width() * ratio), round(size.height() * ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        top = (SECTION_ICON_PX - ARROW_PX) // 2
        painter.drawPixmap(
            QRect(0, top, ARROW_PX, ARROW_PX), self.theme.pixmap(arrow, "text_muted", ARROW_PX)
        )
        painter.drawPixmap(
            QRect(ARROW_PX + ARROW_GAP, 0, SECTION_ICON_PX, SECTION_ICON_PX),
            self.theme.pixmap(self.icon_name, "text_muted", SECTION_ICON_PX),
        )
        painter.end()
        return pixmap


def remembered_section(
    theme: ThemeManager,
    settings: QSettings | None,
    prefix: str,
    section_id: str,
    title: str,
    opened: bool,
    icon: str = "",
) -> Section:
    """A ``Section`` that keeps whether it is open in ``settings`` under ``<prefix>/<section id>``.

    ``title`` is the Portuguese message; before the ids the state was kept under it, so that key is
    still read when the id has none. ``opened`` is the state when nothing was saved.
    """
    if settings is None:
        return Section(theme, _(title), opened, section_id=section_id, icon=icon)
    key = f"{prefix}/{section_id}"
    saved = key if settings.contains(key) else f"{prefix}/{title}"
    opened = settings.value(saved, opened, type=bool)
    section = Section(theme, _(title), opened, section_id=section_id, icon=icon)
    section.opened_changed.connect(lambda on: settings.setValue(key, on))
    return section


class SeriesList(QWidget):
    """Series of a plot (e.g. PDOS groups): visibility checkbox + color swatch per series."""

    changed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(2)
        self._rows: dict[str, tuple[QWidget, QCheckBox, ColorButton]] = {}
        self._hidden: list[str] = []
        self._overrides: dict[str, str] = {}

    def set_series(self, colors: dict[str, str], hidden: list[str], overrides: dict[str, str]):
        """Show ``colors`` (label → color); rows are reused while the labels stay the same.

        ``hidden`` and ``overrides`` are the parameters' own list and dict: edits go into them.
        """
        self._hidden, self._overrides = hidden, overrides
        if list(colors) != list(self._rows):
            self._build_rows(colors)
        for label, color in colors.items():
            _row, check, swatch = self._rows[label]
            check.blockSignals(True)
            check.setChecked(label not in hidden)
            check.blockSignals(False)
            swatch.set_color(color)

    def _build_rows(self, colors: dict[str, str]) -> None:
        for row, _check, _swatch in self._rows.values():
            self.layout_.removeWidget(row)
            row.deleteLater()
        self._rows.clear()
        for label, color in colors.items():
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(6)
            check = QCheckBox(label)
            swatch = ColorButton(color)
            check.toggled.connect(lambda on, name=label: self._set_visible(name, on))
            swatch.color_changed.connect(lambda c, name=label: self._set_color(name, c))
            row_layout.addWidget(swatch)
            row_layout.addWidget(check, 1)
            self.layout_.addWidget(row)
            self._rows[label] = (row, check, swatch)

    def _set_visible(self, name: str, visible: bool) -> None:
        if visible and name in self._hidden:
            self._hidden.remove(name)
        elif not visible and name not in self._hidden:
            self._hidden.append(name)
        self.changed.emit()

    def _set_color(self, name: str, color: str) -> None:
        self._overrides[name] = color
        self.changed.emit()


def action_button(field: ParamField) -> QPushButton:
    """The button of a field of kind ``"action"``: off, with the reason as its tooltip, when its
    ``PanelAction.unavailable`` says why it cannot run."""
    button = QPushButton(field.label)
    button.setAccessibleName(field.label)
    unavailable = field.action.unavailable if field.action is not None else ""
    button.setEnabled(not unavailable)
    button.setToolTip(unavailable or field.tooltip)
    return button
