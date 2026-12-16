"""What the tuning panel marks (spec 132): the label of a field with its ⓘ and its changed dot, and
the count and "Restaurar" in the header of a section with changed fields."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget

from ....core.calculations.params import ParamField
from ....i18n import _
from ...theme.manager import ThemeManager
from ..common import set_variant
from ..status_dot import DOT_PX, StatusDot
from .param_widgets import Section

INFO_PX = 12
INFO_GAP = 5
DOT_GAP = 2  # between the dot, in the section's left margin, and the label


class FieldLabel(QWidget):
    """The label of a field: its text, an ⓘ when the field is explained by a tooltip, and the dot of
    a changed value. The dot hangs at the left of the label, in the margin of the section's body, so
    that a label does not move when its field changes."""

    def __init__(self, theme: ThemeManager, text: QLabel, tooltip: str = ""):
        super().__init__()
        self.theme, self.text = theme, text
        self.changed = False
        self.dot: StatusDot | None = None
        self.info: QLabel | None = None
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setToolTip(tooltip)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(INFO_GAP)
        text.setToolTip(tooltip)
        text.setMinimumWidth(1)  # a long label is cut, the column keeps its share
        text.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        row.addWidget(text)
        if tooltip:
            self.info = QLabel()
            self.info.setToolTip(tooltip)
            row.addWidget(self.info)
            theme.theme_changed.connect(self._refresh_icon)
            self._refresh_icon()
        row.addStretch(1)

    def set_changed(self, changed: bool) -> None:
        self.changed = changed
        if changed and self.dot is None and self.parentWidget() is not None:
            self.dot = StatusDot(self.theme, "accent", self.parentWidget())
        if self.dot is not None:
            self.dot.setVisible(changed)
            self._place_dot()

    def _place_dot(self) -> None:
        if self.dot is not None:
            top = self.y() + (self.height() - DOT_PX) // 2
            self.dot.move(self.x() - DOT_PX - DOT_GAP, top)

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        self._place_dot()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place_dot()

    def _refresh_icon(self, *_args) -> None:
        if self.info is not None:
            self.info.setPixmap(self.theme.pixmap("info", "text_muted", INFO_PX))


@dataclass
class _Header:
    fields: list[ParamField]
    count: QLabel
    restore: QPushButton


class ChangeMarks:
    """The dots, counts and "Restaurar" links of one panel body."""

    def __init__(self) -> None:
        self.labels: dict[str, FieldLabel] = {}  # by parameter name
        self.headers: dict[str, _Header] = {}  # by section id

    def add_section(
        self,
        section: Section,
        fields: list[ParamField],
        on_restore: Callable[[list[ParamField]], None],
    ) -> None:
        count = set_variant(QLabel(), "changedCount")
        section.add_after_title(count)
        restore = set_variant(QPushButton(_("Restaurar")), "sectionRestore")
        restore.setCursor(Qt.CursorShape.PointingHandCursor)
        restore.clicked.connect(lambda: on_restore(fields))
        section.add_trailing(restore)
        count.hide()
        restore.hide()
        self.headers[section.id] = _Header(fields, count, restore)

    def refresh(self, changed: set[str]) -> None:
        for name, label in self.labels.items():
            label.set_changed(name in changed)
        for header in self.headers.values():
            n = sum(1 for f in header.fields if f.name in changed)
            header.count.setText(str(n))
            header.count.setVisible(n > 0)
            header.restore.setVisible(n > 0)
