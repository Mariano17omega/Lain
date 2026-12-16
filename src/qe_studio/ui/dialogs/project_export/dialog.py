"""The "Exportar projeto" window (spec 146): choose, wait, see what came out. Not modal, and it never
touches the disk: ``ui/tools/project_export_controller.py`` reads the project and exports it.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QKeyEvent
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ....core.plotting.document.export import Outcome
from ....i18n import _
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ...widgets.common import set_variant
from ..calc_create.labels import message_label, show_message
from .pages import ChoicePage, ProgressPage, ResultPage

TITLE = _("Exportar projeto")


class ProjectExportDialog(QDialog):
    export_requested = pyqtSignal()
    cancel_requested = pyqtSignal()  # the export under way
    closed = pyqtSignal()

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(TITLE)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(scaled(760), scaled(640))
        self._outcome: Outcome | None = None
        self.choices, self.progress, self.outcome = ChoicePage(theme), ProgressPage(), ResultPage()
        self.pages = QStackedWidget()
        for page in (self.choices, self.progress, self.outcome):
            self.pages.addWidget(page)
        self.notice = message_label("warning")  # under the choices: the last export was cancelled
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addWidget(set_variant(QLabel(TITLE), "dialogTitle"))
        layout.addWidget(self.pages, 1)
        layout.addWidget(self.notice)
        layout.addLayout(self._footer())
        self.choices.changed.connect(self._refresh)
        self._show(self.choices)

    def _footer(self) -> QHBoxLayout:
        self.summary = set_variant(QLabel(), "dialogText")
        self.close_button = QPushButton(_("Fechar"))
        self.close_button.clicked.connect(self.close)
        self.cancel_button = QPushButton(_("Cancelar"))
        self.cancel_button.clicked.connect(self.cancel_requested)
        self.back_button = QPushButton(_("Voltar"))
        self.back_button.clicked.connect(self.show_choices)
        self.folder_button = QPushButton(_("Abrir pasta"))
        self.folder_button.clicked.connect(self._open_folder)
        self.pdf_button = set_variant(QPushButton(_("Abrir PDF")), "primary")
        self.pdf_button.clicked.connect(self._open_pdf)
        self.export_button = set_variant(QPushButton(_("Exportar")), "primary")
        self.export_button.clicked.connect(self.export_requested)
        row = QHBoxLayout()
        row.addWidget(self.summary, 1)
        for button in (
            self.back_button,
            self.close_button,
            self.cancel_button,
            self.folder_button,
            self.pdf_button,
            self.export_button,
        ):
            button.setAutoDefault(False)  # Enter in a box never starts an export
            row.addWidget(button)
        return row

    # -- the pages -----------------------------------------------------------------------------
    @property
    def exporting(self) -> bool:
        return self.pages.currentWidget() is self.progress

    def show_choices(self, notice: object = None) -> None:
        """Back to what was checked, which stays as it was."""
        show_message(self.notice, notice if isinstance(notice, str) else "")
        self._show(self.choices)

    def start(self, text: str) -> None:
        """The export begins."""
        show_message(self.notice, "")
        self.progress.set_progress(text, 0, 0)
        self._show(self.progress)

    def show_outcome(self, outcome: Outcome) -> None:
        self._outcome = outcome
        self.outcome.show_outcome(outcome)
        self._show(self.outcome)

    def show_failure(self, text: str) -> None:
        self._outcome = None
        self.outcome.show_failure(text)
        self._show(self.outcome)

    def _show(self, page: QWidget) -> None:
        self.pages.setCurrentWidget(page)
        choosing, done = page is self.choices, page is self.outcome
        outcome = self._outcome if done else None
        self.export_button.setVisible(choosing)
        self.cancel_button.setVisible(page is self.progress)
        self.close_button.setVisible(page is not self.progress)
        self.back_button.setVisible(done)
        self.folder_button.setVisible(outcome is not None and outcome.folder is not None)
        self.pdf_button.setVisible(outcome is not None and outcome.pdf is not None)
        self._refresh()

    def _refresh(self) -> None:
        choosing = self.pages.currentWidget() is self.choices
        missing = self.choices.missing
        self.summary.setText(self.choices.summary if choosing else "")
        self.export_button.setEnabled(not missing)
        self.export_button.setToolTip(missing)

    # -- the result ----------------------------------------------------------------------------
    def _open_folder(self) -> None:
        if self._outcome is not None:
            _open(self._outcome.folder)

    def _open_pdf(self) -> None:
        if self._outcome is not None:
            _open(self._outcome.pdf)

    # -- closing -------------------------------------------------------------------------------
    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        """Esc does not drop an export under way: "Cancelar" and closing the window do."""
        if event is not None and event.key() == Qt.Key.Key_Escape and self.exporting:
            event.accept()
            return
        super().keyPressEvent(event)

    def done(self, result: int) -> None:
        self.closed.emit()
        super().done(result)


def _open(path: Path | None) -> None:
    if path is not None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
