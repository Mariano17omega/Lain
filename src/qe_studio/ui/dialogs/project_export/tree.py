"""The project's folders with their notes and figures, each with a box (spec 146 R1). The boxes show a
``Selection`` (``core/plotting/document``) and change it: what a click means is decided there."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtGui import QBrush
from PyQt6.QtWidgets import QAbstractItemView, QHeaderView, QTreeWidget, QTreeWidgetItem, QWidget

from ....core.plotting.document.outline import NOTES_NAME, FigureItem, FigureKey, FolderNode
from ....core.plotting.document.selection import Check, Selection, TextKind
from ....core.plotting.thumbs import FigureState
from ....i18n import _
from ...theme.manager import ThemeManager
from ...theme.scale import scaled

NAME, STATE, DESCRIPTION, METHOD = range(4)
TEXT_COLUMNS = {DESCRIPTION: TextKind.DESCRIPTION, METHOD: TextKind.METHOD}
HEADERS = (_("Figura"), _("Estado"), _("Descrição"), _("Método"))
STATES = {
    FigureState.GENERATED: _("gerada"),
    FigureState.STALE: _("desatualizada"),
    FigureState.NONE: _("não gerada"),
    FigureState.UNAVAILABLE: _("indisponível"),
}
TIPS = {
    FigureState.STALE: _("Os arquivos mudaram: a figura sai com os dados atuais"),
    FigureState.NONE: _("É desenhada com os ajustes padrão"),
}
CHECKS = {
    Check.NONE: Qt.CheckState.Unchecked,
    Check.PARTIAL: Qt.CheckState.PartiallyChecked,
    Check.ALL: Qt.CheckState.Checked,
}
ICON_PX = 16


class _Row(QTreeWidgetItem):
    """A folder; its note when ``note``; one of its figures with ``figure``."""

    def __init__(self, text: str, folder: Path, figure: FigureItem | None = None, note=False):
        super().__init__([text])
        self.folder, self.figure, self.note = folder, figure, note

    @property
    def icon_name(self) -> str:
        return "bar_chart" if self.figure else "description" if self.note else "folder"


class ExportTree(QTreeWidget):
    changed = pyqtSignal()  # the user checked or unchecked something

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme = theme
        self.selection: Selection | None = None
        self._rows: list[_Row] = []
        self.setObjectName("exportTree")
        self.setColumnCount(len(HEADERS))
        self.setHeaderLabels(HEADERS)
        self.setUniformRowHeights(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setMinimumHeight(scaled(220))
        header = self.header()
        assert header is not None
        header.setStretchLastSection(False)
        header.setSectionResizeMode(NAME, QHeaderView.ResizeMode.Stretch)
        for column in (STATE, DESCRIPTION, METHOD):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.itemChanged.connect(self._on_item_changed)
        theme.theme_changed.connect(self._paint)

    def show_selection(self, selection: Selection | None) -> None:
        """The rows of another project, all open; none without one."""
        self.selection = selection
        with QSignalBlocker(self):
            self._rows = []
            self.clear()
            if selection is not None and not selection.tree.empty:
                self._add_folder(selection.tree, None)
        self._paint()
        self.refresh()
        self.expandAll()

    def refresh(self) -> None:
        """Every box as the selection is now."""
        selection = self.selection
        if selection is None:
            return
        texts = {column: selection.texts(kind) for column, kind in TEXT_COLUMNS.items()}
        with QSignalBlocker(self):
            for row in self._rows:
                if row.figure is not None:
                    self._refresh_figure(row, row.figure.key, texts)
                elif row.note:
                    row.setCheckState(NAME, _box(row.folder in selection.notes))
                elif selection.has_choices(row.folder):
                    row.setCheckState(NAME, CHECKS[selection.folder_state(row.folder)])
        viewport = self.viewport()
        if viewport is not None:
            viewport.update()  # the blocked signals are what repaints a changed box

    def _refresh_figure(self, row: _Row, key: FigureKey, texts: dict[int, set[FigureKey]]) -> None:
        if row.isDisabled() or self.selection is None:
            return
        chosen = key in self.selection.figures
        row.setCheckState(NAME, _box(chosen))
        for column, found in texts.items():
            if chosen:
                row.setCheckState(column, _box(key in found))
            else:  # nothing comes out with a figure left out: no box
                row.setData(column, Qt.ItemDataRole.CheckStateRole, None)

    # -- the rows ------------------------------------------------------------------------------
    def _add_folder(self, node: FolderNode, parent: _Row | None) -> None:
        row = self._add(_Row(node.name, node.folder), parent)
        row.setToolTip(NAME, str(node.folder))
        if node.has_note:
            note = self._add(_Row(_("Notas"), node.folder, note=True), row)
            note.setToolTip(NAME, NOTES_NAME)
        for figure in node.figures:
            line = self._add(_Row(figure.name, node.folder, figure), row)
            line.setText(STATE, STATES[figure.state])
            tip = TIPS.get(figure.state, "") if figure.available else figure.reason
            line.setToolTip(NAME, tip or figure.name)
            line.setToolTip(STATE, tip)
            line.setDisabled(not figure.available)
        for child in node.children:
            self._add_folder(child, row)

    def _add(self, row: _Row, parent: _Row | None) -> _Row:
        if parent is None:
            self.addTopLevelItem(row)
        else:
            parent.addChild(row)
        self._rows.append(row)
        return row

    def _paint(self) -> None:
        """The icons and the colour of the states, in the theme's colours."""
        meta = QBrush(self.theme.color("text_meta"))
        with QSignalBlocker(self):
            for row in self._rows:
                row.setIcon(NAME, self.theme.icon(row.icon_name, "text_muted", size=ICON_PX))
                row.setForeground(STATE, meta)

    # -- the user ------------------------------------------------------------------------------
    def _on_item_changed(self, item: QTreeWidgetItem | None, column: int) -> None:
        if not isinstance(item, _Row) or self.selection is None:
            return
        checked = item.checkState(column) is not Qt.CheckState.Unchecked
        if item.figure is not None and column in TEXT_COLUMNS:
            self.selection.set_text(TEXT_COLUMNS[column], item.figure.key, checked)
        elif column != NAME:
            return
        elif item.figure is not None:
            self.selection.set_figure(item.figure.key, checked)
        elif item.note:
            self.selection.set_note(item.folder, checked)
        else:
            self.selection.set_folder(item.folder, checked)
        self.refresh()
        self.changed.emit()


def _box(checked: bool) -> Qt.CheckState:
    return Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
