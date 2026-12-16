"""The "Grids" window (spec 23 R3, spec 136): put figures into a grid by clicking a cell and then the
figure, save it by name, reopen it and generate it.

Not modal: plots can still be opened while it is up (``activated`` asks for the figures again).
"Gerar" saves the grid and asks for its tab (``generate_requested``), then closes. The window reads
nothing from disk but its saved grids: figures and cell pictures come from ``GridsController``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...core.plotting.gallery import FolderFigures
from ...core.plotting.grid import MAX_SIZE, GridSpec, PlotRef
from ...core.plotting.grid_draft import GridDraft, default_name
from ...core.plotting.grid_figures import CellInfo
from ...core.project.grid_store import GridStore
from ...i18n import _, ngettext
from ..theme.manager import ThemeManager
from ..theme.scale import scaled
from ..widgets.common import set_variant
from ..widgets.plot.grid_board import BoardCell, GridBoard
from ..widgets.plot.grid_picker import GridPicker, OpenPlot
from ..widgets.plot.grid_side import CountStepper, SavedGrids

log = logging.getLogger(__name__)

MISSING = _(" (pasta não encontrada)")
SIZE = (1100, 680)
LEFT_WIDTH = 220
RIGHT_WIDTH = 300


def ask_confirm(parent: QWidget, title: str, text: str, accept: str) -> bool:
    """A question with ``accept`` and "Cancelar" (the default)."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(title)
    box.setText(text)
    yes = box.addButton(accept, QMessageBox.ButtonRole.DestructiveRole)
    no = box.addButton(_("Cancelar"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(no)
    box.setEscapeButton(no)
    box.exec()
    accepted = box.clickedButton() is yes
    box.deleteLater()
    return accepted


class GridDialog(QDialog):
    generate_requested = pyqtSignal(object)  # GridSpec
    cells_needed = pyqtSignal(object)  # list[PlotRef]: pictures to read
    activated = pyqtSignal()

    def __init__(
        self,
        theme: ThemeManager,
        store: GridStore,
        label_of: Callable[[PlotRef], str],
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle(_("Grids"))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.theme, self.store, self._label_of = theme, store, label_of
        self.draft = GridDraft.new(default_name(store.names()))
        self._infos: dict[PlotRef, CellInfo] = {}

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addLayout(self._header())
        body = QHBoxLayout()
        body.setSpacing(16)
        body.addWidget(self._left())
        body.addLayout(self._middle(), 1)
        body.addWidget(self._right())
        layout.addLayout(body, 1)
        layout.addLayout(self._footer())
        self._resize_to_screen()

        self.name.textChanged.connect(self._on_name)
        self.rows.stepped.connect(self._on_rows)
        self.cols.stepped.connect(self._on_cols)
        self.letters.toggled.connect(self._on_letters)
        self.saved.chosen.connect(self.open_grid)
        self.board.cell_clicked.connect(self.select)
        self.picker.figure_picked.connect(self.put)
        self.title.textChanged.connect(self._on_title)
        self.remove_button.clicked.connect(self.remove)
        self.delete_button.clicked.connect(self.delete)
        self.close_button.clicked.connect(self.close)
        self.save_button.clicked.connect(self.save)
        self.generate_button.clicked.connect(self.generate)
        self.show_draft(self.draft)

    # -- building ----------------------------------------------------------------------------------
    def _header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(set_variant(QLabel(_("Grids")), "dialogTitle"))
        row.addWidget(
            set_variant(QLabel(_("Combine figuras numa só, como num artigo")), "gridNote")
        )
        row.addStretch(1)
        return row

    def _left(self) -> QWidget:
        side = QWidget()
        side.setFixedWidth(scaled(LEFT_WIDTH))
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        self.name = QLineEdit()
        self.name.setPlaceholderText(_("nome da grade"))
        name = QVBoxLayout()
        name.setSpacing(4)
        name.addWidget(set_variant(QLabel(_("Nome")), "fieldLabel"))
        name.addWidget(self.name)
        column.addLayout(name)
        sizes = QHBoxLayout()
        sizes.setSpacing(8)
        self.rows = CountStepper(self.theme, _("Linhas"), 1, MAX_SIZE)
        self.cols = CountStepper(self.theme, _("Colunas"), 1, MAX_SIZE)
        sizes.addWidget(self.rows, 1)
        sizes.addWidget(self.cols, 1)
        column.addLayout(sizes)
        self.letters = QCheckBox(_("Letras (a), (b)…"))
        column.addWidget(self.letters)
        column.addWidget(set_variant(QLabel(_("Grades salvas")), "gridHeading"))
        self.saved = SavedGrids(self.theme)
        column.addWidget(self.saved, 1)
        return side

    def _middle(self) -> QVBoxLayout:
        under = QWidget()  # right under the cells
        lines = QVBoxLayout(under)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(8)
        self.hint = set_variant(QLabel(), "gridNote")
        self.hint.setWordWrap(True)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        lines.addWidget(self.hint)
        self.cell_row = QWidget()
        row = QHBoxLayout(self.cell_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.title = QLineEdit()
        self.title.setPlaceholderText(_("o do gráfico"))
        self.remove_button = QPushButton(_("Tirar da célula"))
        self.remove_button.setAutoDefault(False)
        row.addWidget(set_variant(QLabel(_("Título")), "fieldLabel"))
        row.addWidget(self.title, 1)
        row.addWidget(self.remove_button)
        lines.addWidget(self.cell_row)
        self.problem = set_variant(QLabel(), "warning")
        self.problem.setWordWrap(True)
        lines.addWidget(self.problem)
        self.info = set_variant(QLabel(), "dialogText")
        self.info.setWordWrap(True)
        self.info.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        lines.addWidget(self.info)
        column = QVBoxLayout()
        self.board = GridBoard(self.theme, under)
        column.addWidget(self.board)
        return column

    def _right(self) -> QWidget:
        side = QWidget()
        side.setFixedWidth(scaled(RIGHT_WIDTH))
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        column.addWidget(set_variant(QLabel(_("Figuras (por contêiner)")), "gridHeading"))
        self.picker = GridPicker(self.theme)
        column.addWidget(self.picker, 1)
        return side

    def _footer(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.delete_button = set_variant(QPushButton(_("Excluir")), "danger")
        self.close_button = QPushButton(_("Fechar"))
        self.save_button = QPushButton(_("Salvar"))
        self.generate_button = set_variant(QPushButton(_("Gerar")), "primary")
        for button in (self.delete_button, self.close_button, self.save_button):
            button.setAutoDefault(False)
        self.generate_button.setDefault(True)
        row.addWidget(self.delete_button)
        row.addStretch(1)
        for button in (self.close_button, self.save_button, self.generate_button):
            row.addWidget(button)
        return row

    def _resize_to_screen(self) -> None:
        width, height = scaled(SIZE[0]), scaled(SIZE[1])
        screen = self.screen()
        if screen is not None:
            area = screen.availableGeometry()
            width, height = min(width, area.width() - 40), min(height, area.height() - 60)
        self.resize(width, height)

    # -- the grid ----------------------------------------------------------------------------------
    def spec(self) -> GridSpec:
        return self.draft.spec()

    def refs(self) -> list[PlotRef]:
        return [cell.ref for cell in self.draft.spec().cells if cell.ref is not None]

    def show_draft(self, draft: GridDraft, left_out: int = 0) -> None:
        """Show another grid; ``left_out`` figures of a selection did not fit in it."""
        self.draft = draft
        self.name.setText(draft.name)
        self.info.setText(
            ngettext(
                "{n} figura ficou de fora: a grade vai até {size} × {size}.",
                "{n} figuras ficaram de fora: a grade vai até {size} × {size}.",
                left_out,
            ).format(n=left_out, size=MAX_SIZE)
            if left_out
            else ""
        )
        self._fill_saved()
        self._render()
        if refs := self.refs():
            self.cells_needed.emit(refs)

    def select(self, row: int, col: int) -> None:
        self.draft.select((row, col))
        self._render()

    def put(self, ref: PlotRef, png: bytes | None = None) -> None:
        """A figure of the right column into the selected cell."""
        if png is not None or ref not in self._infos:
            self._infos[ref] = CellInfo(png)
        self.draft.put(ref)
        self.info.clear()
        self._render()

    def remove(self) -> None:
        self.draft.remove()
        self._render()

    def may_discard(self) -> bool:
        """Whether the grid on screen can give way to another (asks when something is unsaved)."""
        if not self.draft.dirty:
            return True
        name = self.draft.name.strip()
        accepted = ask_confirm(
            self,
            _("Mudanças não salvas"),
            _("A grade “{name}” tem mudanças não salvas. Descartá-las?").format(name=name),
            _("Descartar"),
        )
        log.info("confirm: discard the changes of grid %r accepted=%s", name, accepted)
        return accepted

    def open_grid(self, name: str) -> bool:
        """Show the saved grid ``name``; False when it cannot be read or the one on screen is
        kept."""
        if not self.may_discard():
            self._fill_saved()
            return False
        spec = self.store.get(name)
        if spec is None:
            self.info.setText(_("Não foi possível abrir a grade “{name}”.").format(name=name))
            self._fill_saved()
            return False
        self.show_draft(GridDraft.from_spec(spec))
        self.info.setText(_("Grade “{name}” aberta.").format(name=spec.name))
        return True

    def save(self) -> bool:
        """Save the grid under its name (asking before replacing another one); whether it was."""
        spec = self.spec()
        if spec.validate() or not self._may_replace(spec.name):
            return False
        self.store.save(spec)
        log.info("file: grid %r saved", spec.name)
        self.draft.mark_saved()
        self._fill_saved()
        self.info.setText(_("Grade “{name}” salva.").format(name=spec.name))
        return True

    def delete(self) -> None:
        name = self.name.text().strip()
        if name not in self.store.names():
            self.info.setText(_("Não há grade salva com o nome “{name}”.").format(name=name))
            return
        answer = QMessageBox.question(
            self, _("Excluir grade"), _("Excluir a grade salva “{name}”?").format(name=name)
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.store.delete(name)
        log.info("file: grid %r deleted", name)
        if name == self.draft.saved_as:
            self.draft.forget_saved()
        self._fill_saved()
        self.info.setText(_("Grade “{name}” excluída.").format(name=name))

    def generate(self) -> None:
        """Save, ask for the grid's tab and close."""
        if not self.save():
            return
        self.generate_requested.emit(self.spec())
        self.close()

    def _may_replace(self, name: str) -> bool:
        if name == self.draft.saved_as or name not in self.store.names():
            return True
        answer = QMessageBox.question(
            self,
            _("Substituir grade"),
            _("Já existe uma grade “{name}”. Substituir?").format(name=name),
        )
        return answer == QMessageBox.StandardButton.Yes

    # -- what the controller reads -----------------------------------------------------------------
    def set_open_plots(self, plots: Sequence[OpenPlot]) -> None:
        self.picker.set_open_plots(plots)

    def set_figures(self, folders: Sequence[FolderFigures], root: Path) -> None:
        self.picker.set_folders(folders, root)

    def set_cell_infos(self, infos: Mapping[PlotRef, CellInfo]) -> None:
        self._infos.update(infos)
        self._render()

    # -- reactions ---------------------------------------------------------------------------------
    def _on_name(self, text: str) -> None:
        self.draft.name = text
        self._validate()

    def _on_title(self, text: str) -> None:
        self.draft.set_title(text)

    def _on_letters(self, on: bool) -> None:
        self.draft.letters = on
        self._render()

    def _on_rows(self, rows: int) -> None:
        self._resize_grid(rows, self.draft.cols)

    def _on_cols(self, cols: int) -> None:
        self._resize_grid(self.draft.rows, cols)

    def _resize_grid(self, rows: int, cols: int) -> None:
        lost = len(self.draft.outside(rows, cols))
        if lost:
            accepted = ask_confirm(
                self,
                _("Diminuir a grade"),
                ngettext(
                    "{n} figura fica fora da nova grade. Tirá-la?",
                    "{n} figuras ficam fora da nova grade. Tirá-las?",
                    lost,
                ).format(n=lost),
                _("Tirar"),
            )
            log.info("confirm: shrink a grid over %d figures accepted=%s", lost, accepted)
            if not accepted:
                return
        self.draft.resize(rows, cols)
        self._render()

    def _render(self) -> None:
        draft = self.draft
        self.rows.set_value(draft.rows)
        self.cols.set_value(draft.cols)
        self.letters.blockSignals(True)
        self.letters.setChecked(draft.letters)
        self.letters.blockSignals(False)
        letters = draft.letters_by_position()
        cells = {
            position: self._board_cell(cell.ref, letters.get(position, ""))
            for position, cell in draft.cells.items()
            if cell.ref is not None
        }
        self.board.show_grid(draft.rows, draft.cols, cells, draft.selected)
        row, col = draft.selected
        self.hint.setText(
            _(
                "Célula selecionada: {row},{col} · clique numa figura à direita para colocá-la."
            ).format(row=row + 1, col=col + 1)
        )
        current = draft.current
        self.cell_row.setVisible(current is not None)
        title = current.title if current is not None else ""
        if self.title.text() != title:
            self.title.setText(title)
        self._validate()

    def _board_cell(self, ref: PlotRef, letter: str) -> BoardCell:
        info = self._infos.get(ref, CellInfo())
        name = self._label_of(ref) + (MISSING if info.missing else "")
        return BoardCell(name, info.png, letter)

    def _validate(self) -> None:
        errors = self.spec().validate()
        # That an empty grid needs a figure the hint says already: shown only with another problem.
        shown = errors if self.draft.cells or len(errors) > 1 else []
        self.problem.setText("\n".join(shown))
        self.problem.setVisible(bool(shown))
        self.generate_button.setEnabled(not errors)
        self.save_button.setEnabled(not errors)

    def _fill_saved(self) -> None:
        self.saved.show_names(self.store.names(), self.draft.saved_as)

    def event(self, event: QEvent | None) -> bool:
        if event is not None and event.type() == QEvent.Type.WindowActivate:
            self.activated.emit()  # figures made or plots opened meanwhile
        return super().event(event)
