"""The chips of a field of kind ``"values"`` (spec 133): one per value, with a × that removes it, and
a small field that adds one with Enter. The edits themselves are ``core/calculations/value_list``."""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QToolButton, QWidget

from ....core.calculations.params import ParamField
from ....core.calculations.value_list import joined, kept, removed, tokens, was_snapped
from ....i18n import _
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ..common import set_variant
from ..flow_layout import FlowLayout

CHIP_H = 24  # px at the base font (the redesign's model)
ADD_W = 72
REMOVE_PX = 18
ICON_PX = 12


class Chip(QWidget):
    """ "300 K" and, unless it is the only one, its ×."""

    def __init__(self, text: str, removable: bool, parent: QWidget):
        super().__init__(parent)
        set_variant(self, "valueChip")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(scaled(CHIP_H))
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 0, 3 if removable else 8, 0)
        row.setSpacing(2)
        self.label = QLabel(text)
        row.addWidget(self.label)
        self.remove: QToolButton | None = None
        if removable:
            self.remove = set_variant(QToolButton(), "valueRemove")
            self.remove.setCursor(Qt.CursorShape.PointingHandCursor)
            self.remove.setFixedSize(scaled(REMOVE_PX), scaled(REMOVE_PX))
            self.remove.setIconSize(QSize(ICON_PX, ICON_PX))
            self.remove.setToolTip(_("Remover"))
            self.remove.setAccessibleName(_("Remover {value}").format(value=text))
            row.addWidget(self.remove)


class ValueList(QWidget):
    """The values of one text parameter. ``default`` is what an empty text stands for."""

    edited = pyqtSignal(str)  # the new text, after a value came in or went out

    def __init__(
        self,
        theme: ThemeManager,
        field: ParamField,
        text: str,
        default: str,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        assert field.parse is not None
        self.theme, self.unit, self.parse = theme, field.suffix, field.parse
        self.snap = field.snap
        self.default = default
        self.chips: list[Chip] = []
        self._text = ""
        self.flow = FlowLayout(self)
        self.entry = set_variant(QLineEdit(), "valueAdd")
        self.entry.setPlaceholderText(f"+ {self.unit}")
        self.entry.setFixedWidth(scaled(ADD_W))  # its height is the QSS's (``chip_h``)
        self.entry.setAccessibleName(_("Acrescentar: {name}").format(name=field.label))
        self.entry.returnPressed.connect(self._add)
        self.entry.textEdited.connect(self._clear_mark)
        theme.theme_changed.connect(self._refresh_icons)
        self.set_text(text)

    def set_text(self, text: str) -> None:
        text = text or self.default
        rebuild = not self.flow.count() or tokens(text) != tokens(self._text)
        self._text = text
        if rebuild:
            self._build()

    # -- edits ----------------------------------------------------------------------------------
    def _add(self) -> None:
        typed = self.entry.text()
        if not typed.strip():
            return
        token = kept(typed, self.parse, self.snap)
        if token is None:
            self._mark(True)
            return
        self._mark(False)
        text = joined(self._text, token)
        if text != self._text:
            self.entry.clear()
            self._change(text)
        elif was_snapped(typed, token):
            self.entry.setText(token)  # 302 became the 300 that is there: show it
            self.entry.selectAll()
        else:
            self.entry.clear()

    def _remove(self) -> None:
        for index, chip in enumerate(self.chips):
            if chip.remove is self.sender():
                self.entry.setFocus()  # the button goes away with its chip
                self._change(removed(self._text, index))
                return

    def _change(self, text: str) -> None:
        self.set_text(text)
        self.edited.emit(text)

    def _mark(self, invalid: bool) -> None:
        if bool(self.entry.property("invalid")) != invalid:
            self.entry.setProperty("invalid", invalid)
            style = self.entry.style()
            if style is not None:
                style.unpolish(self.entry)
                style.polish(self.entry)

    def _clear_mark(self, _text: str) -> None:
        self._mark(False)

    # -- chips ----------------------------------------------------------------------------------
    def _build(self) -> None:
        while self.flow.count():
            self.flow.takeAt(0)
        for chip in self.chips:
            chip.hide()
            chip.deleteLater()
        shown = tokens(self._text)
        self.chips = [Chip(f"{token} {self.unit}", len(shown) > 1, self) for token in shown]
        previous: QWidget | None = None
        for chip in self.chips:
            if chip.remove is not None:
                chip.remove.clicked.connect(self._remove)
                if previous is not None:
                    QWidget.setTabOrder(previous, chip.remove)
                previous = chip.remove
            self.flow.addWidget(chip)
            chip.show()
        if previous is not None:
            QWidget.setTabOrder(previous, self.entry)
        self.flow.addWidget(self.entry)
        self._refresh_icons()
        self.flow.invalidate()
        self._fit()

    def _refresh_icons(self, *_args) -> None:
        for chip in self.chips:
            if chip.remove is not None:
                chip.remove.setIcon(self.theme.icon("close", "accent_text", size=ICON_PX))

    def _fit(self) -> None:
        """The rows the chips take at this width: a grid inside a scroll area does not ask."""
        self.setMinimumHeight(self.flow.heightForWidth(max(self.width(), 1)))
        self.updateGeometry()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._fit()
