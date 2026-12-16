"""The pages of the "Exportar projeto" window (spec 146): what to export and where (R1), the progress
(R6) and what came out (R2, R6)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ....core.plotting.document.export import Outcome, Problem
from ....core.plotting.document.selection import Check, Selection, TextKind
from ....core.plotting.document.target import Target
from ....i18n import _, ngettext
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ...widgets.common import clear_layout, set_variant
from ..calc_create.labels import message_label, show_message
from .tree import CHECKS, ExportTree

READING = _("Lendo o projeto…")
NOTHING = _("Nenhuma figura nem nota neste projeto")
NO_LATEX = _("LaTeX não encontrado: serão criados só o main.tex e as imagens.")
NO_FOLDER = _("Nenhuma pasta escolhida")
CHOOSE_FOLDER = _("Escolha onde salvar")
CHOOSE_FIGURE = _("Marque ao menos uma figura ou nota")
TEXT_BOXES = {
    TextKind.DESCRIPTION: _("Incluir descrições"),
    TextKind.METHOD: _("Incluir métodos e equações"),
}
TEXT_TIPS = {
    TextKind.DESCRIPTION: _("O que a figura mostra, o que se espera ver e como interpretar"),
    TextKind.METHOD: _("De onde vêm os dados, as contas feitas e as equações, com as referências"),
}


class ChoicePage(QWidget):
    project_chosen = pyqtSignal(str)
    folder_chosen = pyqtSignal(object)  # Path: "Salvar em"
    changed = pyqtSignal()  # what is checked, the destination or whether it can be exported

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.selection: Selection | None = None
        self.target: Target | None = None
        self._reading = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addLayout(self._project_row())
        layout.addLayout(self._boxes_row())
        self.tree = ExportTree(theme)
        layout.addWidget(self.tree, 1)
        self.status = message_label()
        layout.addWidget(self.status)
        layout.addLayout(self._folder_row())
        self.folder_problem = message_label("error")
        self.no_latex = message_label("warning")
        layout.addWidget(self.folder_problem)
        layout.addWidget(self.no_latex)
        self.tree.changed.connect(self.refresh)
        self.projects.textActivated.connect(self.project_chosen)
        self.refresh()

    # -- building ------------------------------------------------------------------------------
    def _project_row(self) -> QHBoxLayout:
        self.projects = QComboBox()
        self.projects.setMinimumWidth(scaled(220))
        self.check_all = set_variant(QPushButton(_("Marcar todas")), "link")
        self.uncheck_all = set_variant(QPushButton(_("Desmarcar todas")), "link")
        self.check_all.clicked.connect(self._on_check_all)
        self.uncheck_all.clicked.connect(self._on_uncheck_all)
        row = QHBoxLayout()
        row.addWidget(QLabel(_("Projeto")))
        row.addWidget(self.projects)
        row.addStretch(1)
        for button in (self.check_all, self.uncheck_all):
            button.setAutoDefault(False)
            row.addWidget(button)
        return row

    def _boxes_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(18)
        self.notes = QCheckBox(_("Incluir notas"))
        self.notes.setToolTip(_("O arquivo notes.md de cada pasta"))
        self.notes.clicked.connect(self._on_notes)
        row.addWidget(self.notes)
        self.texts = {kind: QCheckBox(text) for kind, text in TEXT_BOXES.items()}
        for kind, box in self.texts.items():
            box.setToolTip(TEXT_TIPS[kind])
            row.addWidget(box)
        self.texts[TextKind.DESCRIPTION].clicked.connect(self._on_descriptions)
        self.texts[TextKind.METHOD].clicked.connect(self._on_methods)
        row.addStretch(1)
        return row

    def _folder_row(self) -> QHBoxLayout:
        self.folder = set_variant(QLineEdit(), "mono")  # not a label: a long path scrolls
        self.folder.setReadOnly(True)
        self.folder.setPlaceholderText(NO_FOLDER)
        self.choose = QPushButton(_("Escolher…"))
        self.choose.setAutoDefault(False)
        self.choose.clicked.connect(self._on_choose)
        row = QHBoxLayout()
        row.addWidget(QLabel(_("Salvar em")))
        row.addWidget(self.folder, 1)
        row.addWidget(self.choose)
        return row

    # -- from the controller -------------------------------------------------------------------
    def set_projects(self, names: Sequence[str], current: str) -> None:
        self.projects.clear()
        self.projects.addItems(names)
        self.projects.setCurrentText(current)

    def set_reading(self) -> None:
        self._show(None, reading=True)

    def set_selection(self, selection: Selection | None) -> None:
        """What was read in the project; None: it could not be."""
        self._show(selection, reading=False)

    def _show(self, selection: Selection | None, reading: bool) -> None:
        self.selection, self._reading = selection, reading
        self.tree.show_selection(selection)
        self.refresh()

    def set_latex(self, found: bool) -> None:
        show_message(self.no_latex, "" if found else NO_LATEX)

    def set_folder(self, folder: Path) -> None:
        """The destination chosen, not checked yet."""
        self.target = None
        self.folder.setText(str(folder))
        show_message(self.folder_problem, "")
        self.refresh()

    def set_target(self, target: Target) -> None:
        self.target = target
        show_message(self.folder_problem, target.error)
        self.refresh()

    # -- what it says --------------------------------------------------------------------------
    @property
    def missing(self) -> str:
        """What is missing before it can be exported; empty when nothing is."""
        if self._reading:
            return READING
        if self.selection is None or self.selection.empty:
            return CHOOSE_FIGURE
        if self.target is None:
            return CHOOSE_FOLDER
        return self.target.error

    @property
    def summary(self) -> str:
        if self.selection is None or self.selection.empty:
            return ""
        figures, notes = len(self.selection.figures), len(self.selection.notes)
        parts = []
        if figures:
            parts.append(ngettext("{n} figura", "{n} figuras", figures).format(n=figures))
        if notes:
            parts.append(ngettext("{n} nota", "{n} notas", notes).format(n=notes))
        return " · ".join(parts)

    def refresh(self) -> None:
        """The boxes at the top as the selection is now."""
        selection = self.selection
        usable = selection is not None and not selection.tree.empty
        for button in (self.check_all, self.uncheck_all):
            button.setEnabled(usable)
        has_notes = selection is not None and any(n.has_note for n in selection.tree.walk())
        self.notes.setEnabled(has_notes)
        self.notes.setCheckState(CHECKS[selection.notes_state() if selection else Check.NONE])
        for kind, box in self.texts.items():
            box.setEnabled(selection is not None and bool(selection.figures))
            box.setCheckState(CHECKS[selection.texts_state(kind) if selection else Check.NONE])
        status = READING if self._reading else ""
        if selection is not None and selection.tree.empty:
            status = NOTHING
        show_message(self.status, status)
        self.changed.emit()

    # -- the user ------------------------------------------------------------------------------
    def _on_check_all(self) -> None:
        self._check_every(True)

    def _on_uncheck_all(self) -> None:
        self._check_every(False)

    def _check_every(self, checked: bool) -> None:
        if self.selection is not None:
            self.selection.set_all(checked)
            self._selection_changed()

    def _on_notes(self) -> None:
        if self.selection is not None:
            self.selection.set_all_notes(self.selection.notes_state() is not Check.ALL)
            self._selection_changed()

    def _on_descriptions(self) -> None:
        self._toggle_texts(TextKind.DESCRIPTION)

    def _on_methods(self) -> None:
        self._toggle_texts(TextKind.METHOD)

    def _toggle_texts(self, kind: TextKind) -> None:
        """A box in between turns them all on, as a folder's does."""
        if self.selection is not None:
            on = self.selection.texts_state(kind) is not Check.ALL
            self.selection.set_all_texts(kind, on)
            self._selection_changed()

    def _selection_changed(self) -> None:
        self.tree.refresh()
        self.refresh()

    def _on_choose(self) -> None:
        start = self.folder.text() or str(Path.home())
        found = QFileDialog.getExistingDirectory(self, _("Salvar em"), start)
        if found:
            self.folder_chosen.emit(Path(found))


class ProgressPage(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.stage = QLabel()
        self.stage.setObjectName("syncStage")
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch(1)
        layout.addWidget(self.stage)
        layout.addWidget(self.bar)
        layout.addStretch(2)

    def set_progress(self, text: str, done: int, total: int) -> None:
        """``total`` 0: how long it takes is unknown."""
        self.stage.setText(text)
        self.bar.setRange(0, total)
        self.bar.setValue(done)


class ResultPage(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.title = set_variant(QLabel(), "dialogTitle")
        self.title.setWordWrap(True)
        self.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        content = QWidget()
        self.lines = QVBoxLayout(content)
        self.lines.setContentsMargins(0, 0, 8, 0)
        self.lines.setSpacing(6)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self.title)
        layout.addWidget(scroll, 1)

    def show_outcome(self, outcome: Outcome) -> None:
        clear_layout(self.lines)
        if outcome.folder is None:
            self.title.setText(_("Nada foi criado: nenhuma figura pôde ser desenhada"))
        else:
            self.title.setText(_("Projeto exportado em {folder}").format(folder=outcome.folder))
        self._latex(outcome)
        self._problems(_("Ficaram de fora:"), outcome.left_out)
        self._problems(_("Nas notas:"), outcome.as_text)
        self.lines.addStretch(1)

    def show_failure(self, text: str) -> None:
        clear_layout(self.lines)
        self.title.setText(_("O projeto não foi exportado"))
        self._line(text, "error")
        self.lines.addStretch(1)

    def _latex(self, outcome: Outcome) -> None:
        if outcome.no_latex and outcome.folder is not None:
            self._line(_("LaTeX não encontrado: o PDF não foi criado."), "warning")
        if outcome.latex_error is not None:
            error = outcome.latex_error
            self._line(_("O LaTeX parou, e o PDF não foi criado:"), "warning")
            where = _("main.tex, linha {n}: ").format(n=error.line) if error.line else ""
            self._line(where + error.text, "error")
            self._line(_("O registro completo está em main.log."))
        if outcome.old_pdf:
            self._line(_("O PDF que está na pasta é da exportação anterior."), "warning")

    def _problems(self, title: str, problems: Sequence[Problem]) -> None:
        if problems:
            self._line(title, "warning")
        for problem in problems:
            self._line(f"{problem.where}: {problem.reason}")

    def _line(self, text: str, level: str = "hint") -> None:
        label = message_label(level)
        label.setTextFormat(Qt.TextFormat.PlainText)  # names and LaTeX's own words
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lines.addWidget(label)
        show_message(label, text)
