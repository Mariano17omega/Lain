"""A ``table`` field (spec 142): the read-only table the plan fills (``FieldTable`` in ``CalcPlan.auto``).

Its title goes above it, the whole width of the form, as the atoms' table. The rows fit without a scroll
bar up to ``MAX_ROWS``; numbers are right-aligned.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QAbstractItemView, QHeaderView, QLabel, QTableWidget, QTableWidgetItem

from ....core.calc_create.types import FieldTable, FormField
from ...widgets.common import hide_vertical_header, set_variant

MAX_ROWS = 8  # rows shown before the table scrolls


def _number(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


class FieldTableView(QTableWidget):
    def __init__(self, form_field: FormField):
        super().__init__(0, 0)
        self.setAccessibleName(form_field.label)
        self.setToolTip(form_field.tooltip)
        hide_vertical_header(self)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        header = self.horizontalHeader()
        assert header is not None
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)  # the columns share the width
        self._shown: FieldTable | None = None
        self.set_table(None)

    def set_table(self, table: FieldTable | None) -> None:
        """Show ``table`` (None: no rows, the heads kept); the same table again changes nothing."""
        if table is not None and table == self._shown:
            return
        if table is not None:
            self._shown = table
            self.setColumnCount(len(table.headers))
            self.setHorizontalHeaderLabels(list(table.headers))
        rows = table.rows if table is not None else ()
        self.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                item = QTableWidgetItem(text)
                if _number(text):
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                self.setItem(r, c, item)
        if table is None:
            self._shown = None
        self._fit()

    def rows(self) -> list[tuple[str, ...]]:
        """The texts shown, row by row."""
        return [
            tuple(
                (item.text() if (item := self.item(r, c)) is not None else "")
                for c in range(self.columnCount())
            )
            for r in range(self.rowCount())
        ]

    def _fit(self) -> None:
        """As tall as its rows, up to ``MAX_ROWS``."""
        header = self.horizontalHeader()
        vertical = self.verticalHeader()
        head = header.sizeHint().height() if header is not None else 0
        row = vertical.defaultSectionSize() if vertical is not None else 0
        shown = max(1, min(self.rowCount(), MAX_ROWS))
        self.setFixedHeight(head + row * shown + 2 * self.frameWidth() + 2)


def table_title(form_field: FormField, label: str) -> QLabel:
    title = set_variant(QLabel(label), "fieldLabel")
    title.setToolTip(form_field.tooltip)
    return title
