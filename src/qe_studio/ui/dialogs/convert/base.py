"""What the conversion windows share (spec 144 R1): the file and "Escolher…", what was read in it, the
options of the subclass, the converted text with its changed lines painted and the name of the new file.

Not modal, and it never reads a file: the controller's workers hand it the ``Source`` (``set_source``)
and, at each ``conversion_requested``, the ``Preview`` (``set_preview``). "Salvar" is on only for the
preview of the options on screen. A subclass builds its options, says when they change
(``options_changed``) and gives the function the worker runs (``conversion``).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ....core.calc_create.convert import CifSource, Preview, Source, read_source
from ....i18n import _
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ...widgets.common import clear_layout, set_variant
from ..calc_create.labels import NO_FILE, message_label, show_message
from ..calc_create.preview import FilePreview
from ..calc_create.scf_list import INPUT_FILTER
from ..calc_create.warning_list import WarningList

READING = _("Lendo o input…")
CONVERTING = _("Convertendo…")
CHOOSE_FILE = _("Escolha um input do pw.x")
NO_CHANGE = _("Nada a converter: o input já está assim")


def choose_input(parent: QWidget, start: Path) -> Path | None:
    path, _filter = QFileDialog.getOpenFileName(
        parent, _("Escolher input do pw.x"), str(start), INPUT_FILTER
    )
    return Path(path) if path else None


class FactsView(QWidget):
    """``(label, value)`` rows; hidden while there is none."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.facts: tuple[tuple[str, str], ...] = ()
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(12)
        self._grid.setVerticalSpacing(4)
        self._grid.setColumnStretch(1, 1)
        self.hide()

    def show_facts(self, facts: Sequence[tuple[str, str]]) -> None:
        if tuple(facts) != self.facts:
            self.facts = tuple(facts)
            clear_layout(self._grid)
            for row, (name, value) in enumerate(self.facts):
                label = set_variant(QLabel(name), "dialogText")
                text = QLabel(value)
                text.setWordWrap(True)
                text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                self._grid.addWidget(label, row, 0, Qt.AlignmentFlag.AlignTop)
                self._grid.addWidget(text, row, 1)
        self.setVisible(bool(self.facts))


class ConvertDialog(QDialog):
    file_chosen = pyqtSignal(object, object)  # this dialog, the Path
    conversion_requested = pyqtSignal(object)  # this dialog: run ``conversion()`` on ``source``
    save_requested = pyqtSignal(object)  # this dialog: write ``preview``
    closed = pyqtSignal(object)  # this dialog

    kind = ""  # of the window, one open per kind
    title = ""
    file_caption = _("Input do pw.x")
    reading_text, choose_text = READING, CHOOSE_FILE
    reader: Callable[[Path], Source | CifSource] = staticmethod(read_source)  # in the worker
    saved_text = _("{name} criado")  # the toast after "Salvar"

    def __init__(self, theme: ThemeManager, start: Path, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme, self.start = theme, start
        self.source: Source | CifSource | None = None
        self.preview: Preview | None = None  # of the options on screen; None while they change
        self._saving = False
        self.setWindowTitle(self.title)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(scaled(1080), scaled(680))
        layout = QVBoxLayout(self)
        layout.addWidget(set_variant(QLabel(self.title), "dialogTitle"))
        layout.addLayout(self._file_row())

        self.facts = FactsView()
        self.options = QWidget()
        self._build_options(self.options)
        self.problem = message_label("error")
        self.status = message_label()
        self.report = FactsView()
        self.notes = WarningList(theme)
        self.code = FilePreview(theme, "pw_input")
        body = QSplitter(Qt.Orientation.Horizontal)
        body.setChildrenCollapsible(False)
        preview_pane = self._preview_pane()  # before the side column: it may take the notes
        body.addWidget(self._side())
        body.addWidget(preview_pane)
        body.setStretchFactor(1, 1)
        body.setSizes([scaled(400), scaled(680)])
        layout.addWidget(body, 1)

        self.target = set_variant(QLabel(), "mono")
        self.target.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.close_button = QPushButton(_("Fechar"))
        self.close_button.setAutoDefault(False)
        self.close_button.clicked.connect(self.close)
        self.save_button = set_variant(QPushButton(_("Salvar")), "primary")
        self.save_button.setAutoDefault(False)  # Enter in an option never writes a file
        self.save_button.clicked.connect(self._save)
        footer = QHBoxLayout()
        footer.addWidget(self.target, 1)
        footer.addWidget(self.close_button)
        footer.addWidget(self.save_button)
        layout.addLayout(footer)
        self._refresh()

    def _file_row(self) -> QHBoxLayout:
        self.file_label = set_variant(QLabel(NO_FILE), "mono")
        self.choose_button = QPushButton(_("Escolher…"))
        self.choose_button.setAutoDefault(False)
        self.choose_button.clicked.connect(self._choose)
        row = QHBoxLayout()
        row.addWidget(QLabel(self.file_caption))
        row.addWidget(self.file_label, 1)
        row.addWidget(self.choose_button)
        return row

    def _side(self) -> QScrollArea:
        """The left column: what was read, the options and what the conversion says."""
        content = QWidget()
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 12, 0)
        column.setSpacing(12)
        for widget in (self.facts, self.options, self.problem, self.status, self.report):
            column.addWidget(widget)
        if self.notes.parentWidget() is None:
            column.addWidget(self.notes)
        column.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        scroll.setMinimumWidth(scaled(320))
        return scroll

    # -- for the subclass ----------------------------------------------------------------------
    def _preview_pane(self) -> QWidget:
        """The right side: the text the new file gets."""
        return self.code

    def _ask_file(self) -> Path | None:
        return choose_input(self, self.start)

    def _build_options(self, box: QWidget) -> None:
        """Lay the options out in ``box``."""
        raise NotImplementedError

    def _show_source(self, source) -> None:
        """Start the options from a new ``source``, without calling ``options_changed``."""

    def conversion(self) -> Callable[..., Preview]:
        """What the worker runs for the options on screen."""
        raise NotImplementedError

    def options_changed(self) -> None:
        """The preview is no longer of the options on screen: ask for another."""
        self.invalidate()
        if self.source is not None and not self.source.problem:
            self.conversion_requested.emit(self)

    def invalidate(self) -> None:
        """ "Salvar" waits for the preview of the options on screen."""
        self.preview = None
        self._refresh(CONVERTING if self.source is not None and not self.source.problem else "")

    # -- from the controller -------------------------------------------------------------------
    def set_reading(self, path: Path) -> None:
        self.source = self.preview = None
        self.file_label.setText(path.name)
        self.file_label.setToolTip(str(path))
        self.start = path.parent
        self._refresh(self.reading_text)

    def set_source(self, source: Source | CifSource) -> None:
        self.source, self.preview = source, None
        self.code.set_text(source.text)
        self.facts.show_facts(source.facts())
        self.options.setEnabled(not source.problem)
        self._show_source(source)
        if source.problem:
            self._refresh()
        else:
            self.options_changed()

    def set_failure(self, text: str) -> None:
        """The file could not be read, or not written: why, in place of the last problem."""
        self._saving = False
        self._refresh()
        show_message(self.problem, text)

    def set_preview(self, preview: Preview) -> None:
        self.preview = preview
        self.code.set_text(preview.text, preview.changed)
        self._refresh()

    def set_saving(self, saving: bool) -> None:
        self._saving = saving
        self._refresh()

    # -- internals -----------------------------------------------------------------------------
    def _refresh(self, status: str = "") -> None:
        """The texts and buttons that follow ``source`` and ``preview``."""
        preview = self.preview
        problem = self.source.problem if self.source is not None else ""
        if preview is not None:
            problem = problem or preview.problem
            if not problem and not preview.can_save:
                status = NO_CHANGE
        elif self.source is None and not status:
            status = self.choose_text
        show_message(self.problem, problem)
        show_message(self.status, status)
        if preview is not None or self.source is None or problem:  # else the last one stays shown
            self.report.show_facts(preview.report if preview is not None else ())
            self.notes.show_warnings(preview.notes if preview is not None else ())
        if self.source is None:
            self.facts.show_facts(())
            self.code.set_text("")
            self.options.setEnabled(False)
        target = preview.target if preview is not None else ""
        self.target.setText(_("Cria {name}").format(name=target) if target else "")
        ready = preview is not None and preview.can_save and not self._saving
        self.save_button.setEnabled(ready)
        self.save_button.setToolTip("" if ready else problem or status)

    def _choose(self) -> None:
        path = self._ask_file()
        if path is not None:
            self.file_chosen.emit(self, path)

    def _save(self) -> None:
        if self.preview is not None and self.preview.can_save:
            self.save_requested.emit(self)

    def done(self, result: int) -> None:
        self.closed.emit(self)
        super().done(result)
