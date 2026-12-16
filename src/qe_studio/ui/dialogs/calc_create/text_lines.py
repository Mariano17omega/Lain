"""Two widgets of the form (spec 147): a text of several lines (a ``lines`` field: one mesh per line) and
a line of text only the plan writes (an ``info`` field: what the series will run)."""

from __future__ import annotations

from PyQt6.QtWidgets import QLabel, QPlainTextEdit

from ....core.calc_create.types import FormField
from ...widgets.common import set_variant

LINES_SHOWN = 8


class LinesEdit(QPlainTextEdit):
    """The text as typed, with the field's example in gray while it is empty. Tab leaves it, as in the
    other fields: the numbers are separated by spaces."""

    def __init__(self, form_field: FormField):
        super().__init__()
        self.setObjectName("calcLines")
        self.setAccessibleName(form_field.label)
        self.setToolTip(form_field.tooltip)
        self.setPlaceholderText(form_field.hint)
        self.setTabChangesFocus(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._fit()

    def _fit(self) -> None:
        margin = 2 * (self.frameWidth() + int(self.contentOffset().y()) + 4)
        self.setFixedHeight(self.fontMetrics().lineSpacing() * LINES_SHOWN + margin)

    def showEvent(self, event) -> None:
        self._fit()  # the font of the style sheet is known now
        super().showEvent(event)


class InfoLine(QLabel):
    def __init__(self, form_field: FormField):
        super().__init__()
        set_variant(self, "dialogText")
        self.setWordWrap(True)
        self.setAccessibleName(form_field.label)
        self.setToolTip(form_field.tooltip)

    def show_value(self, value: object) -> None:
        """The plan's text; nothing while a field of the series has a problem."""
        self.setText(value if isinstance(value, str) else "")
