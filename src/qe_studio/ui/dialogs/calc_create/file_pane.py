"""A tab of step 2 (spec 26 R4, spec 139 R4): the fields with the plan's warnings under them, in
one column that scrolls, and, for a file, that column beside the file as it will be written."""

from __future__ import annotations

from collections.abc import Sequence

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QScrollArea, QSplitter, QVBoxLayout, QWidget

from ...theme.manager import ThemeManager
from .edit_bar import EditBar
from .form import FieldForm
from .preview import FilePreview
from .warning_list import WarningList


class FieldPane(QScrollArea):
    def __init__(self, theme: ThemeManager, form: FieldForm | None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.form = form
        self.fields_shown = form is not None
        self.warnings = WarningList(theme)
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 6, 0)
        if form is not None:
            column.addWidget(form)
        column.addWidget(self.warnings)
        column.addStretch(1)
        self.setWidget(body)

    def show_fields(self, shown: bool) -> None:
        self.fields_shown = shown
        if self.form is not None:
            self.form.setVisible(shown)

    def show_warnings(self, warnings: Sequence[str]) -> None:
        """Under the fields, but what a field shown already says right under itself."""
        said: set[str] = set()
        if self.form is not None and self.fields_shown:
            for field_id in self.form.widgets:
                said.update(self.form.advice(field_id).splitlines())
        self.warnings.show_warnings([text for text in warnings if text not in said])

    @property
    def empty(self) -> bool:
        return not self.fields_shown and not self.warnings.warnings


def file_tab(pane: FieldPane, preview: FilePreview, bar: EditBar) -> QSplitter:
    splitter = QSplitter(Qt.Orientation.Horizontal)
    splitter.setChildrenCollapsible(False)
    side = QWidget()
    column = QVBoxLayout(side)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(0)
    column.addWidget(bar)
    column.addWidget(preview, 1)
    splitter.addWidget(pane)
    splitter.addWidget(side)
    splitter.setStretchFactor(0, 2)
    splitter.setStretchFactor(1, 3)
    splitter.setSizes([440, 660])  # the window's width: a line of the band path needs room
    return splitter
