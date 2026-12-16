"""The sync window (PRD §5.5, spec 17 R2.3), its steps and a pull's conflicts (spec 138).

One window from the listing to the progress: a ``QStackedWidget`` of the search, preview and
transfer pages (``sync_pages.py``), switched by the controller's signals, so no dialog opens
or closes between the dry run and the preview. A stepper (Listar, Prévia, Transferir) follows the
pages and the footer says what the step did. A pull's conflicts (PRD §5.4) come after "Baixar" and
before any copy: the preview's list stays, with the conflict in a callout above it
(``sync_conflict.py``). A push (spec 27) uses the same window: its title, the preview's button and
the last step come from the scope ("Enviando para o cluster", "Enviar").
"""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...core.sync._process import RsyncRun
from ...core.sync.controller import SyncController
from ...core.sync.planner import Decision, PlanItem, SyncPlan
from ...core.sync.push_plan import PushPlan
from ...core.sync.request import SyncScope
from ...i18n import _
from ..theme.manager import ThemeManager
from ..theme.scale import scaled
from ..widgets.common import set_variant, show_only_page
from ..widgets.stepper import Stepper
from .sync_pages import PreviewPage, SearchPage, TransferPage

DRY_RUN_DONE = _("Simulação (dry run) concluída: nada foi copiado ainda.")


class SyncDialog(QDialog):
    """Locks the window while a pull (or a push) runs. Cancelar (or Esc, or the close button)
    cancels it; on the preview page it declines the plan, and with a conflict open it is the
    conflict's "cancel" decision (nothing more is copied: unlike the old conflict dialog, whose Esc
    kept the local file and went on; "Manter o local" is the button for that). The coordinator closes it (``finish``) at the end, and binds a
    pull's conflicts (``bind_conflicts``)."""

    decided = pyqtSignal(object)  # Decision: the open conflict's

    def __init__(
        self,
        theme: ThemeManager,
        controller: RsyncRun,
        scope: SyncScope,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("syncDialog")
        self.setWindowTitle(scope.window_title)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(scaled(460))
        self.controller = controller
        title = QLabel(scope.title)
        title.setObjectName("syncScope")
        title.setWordWrap(True)
        self.scope_label = title
        last = _("Enviar") if scope.push else _("Transferir")
        self.stepper = Stepper(theme, [_("Listar"), _("Prévia"), last])
        self._copying = _("Enviando…") if scope.push else _("Copiando…")
        self._confirmed = False  # "Baixar" was clicked: the preview no longer asks for the plan
        paths = set_variant(
            QLabel(
                _("Local: {local}\nCluster: {remote}").format(
                    local=scope.local_text, remote=scope.remote
                )
            ),
            "mono",
        )
        paths.setWordWrap(True)
        paths.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.search = SearchPage(theme)
        self.preview = PreviewPage(theme)
        self.transfer = TransferPage()
        self.pages = QStackedWidget()
        for page in (self.search, self.preview, self.transfer):
            self.pages.addWidget(page)
        self.spinner = self.search.spinner
        self.conflict = self.preview.conflict
        self.conflict.decided.connect(self.decided)
        self.note = set_variant(QLabel(""), "meta")  # what the step did (spec 138 R2)
        self.note.setWordWrap(True)
        self.cancel_button = set_variant(QPushButton(_("Cancelar")), "danger")
        self.cancel_button.setAutoDefault(False)  # Enter never cancels a pull
        self.cancel_button.clicked.connect(self.request_cancel)
        self.download_button = set_variant(QPushButton(scope.confirm_text), "primary")
        self.download_button.clicked.connect(self.download)
        self.download_button.hide()

        buttons = QHBoxLayout()
        buttons.addWidget(self.note, 1)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.download_button)
        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(self.stepper)
        layout.addWidget(paths)
        layout.addSpacing(8)
        layout.addWidget(self.pages, 1)
        layout.addLayout(buttons)

        controller.stage_changed.connect(self._stage)
        controller.progress_changed.connect(self._progress)
        controller.plan_ready.connect(self.show_plan)
        controller.transfer_started.connect(self._transfer_started)
        self._show_page(self.search)

    # -- pages ------------------------------------------------------------------------------------
    def show_plan(self, plan: SyncPlan | PushPlan) -> None:
        self.preview.set_plan(plan)
        self._show_page(self.preview)
        self.download_button.setDefault(True)
        self.download_button.setFocus()

    def download(self) -> None:
        """ "Baixar" / "Enviar": conflicts, if any, then the transfer, on the transfer page. The
        first conflict arrives inside ``confirm_plan`` and brings the preview back before any
        paint."""
        self._confirmed = True
        self.download_button.setDefault(False)
        self.transfer.stage.setText(_("Preparando transferência…"))
        self._show_page(self.transfer)
        self.controller.confirm_plan(True)

    # -- a pull's conflicts (spec 138 R3) ---------------------------------------------------------
    def bind_conflicts(self, controller: SyncController) -> None:
        controller.conflict_needed.connect(self.show_conflict)
        controller.conflicts_resolved.connect(self._end_conflicts)
        self.decided.connect(controller.resolve)

    def show_conflict(self, item: PlanItem) -> None:
        """The list stays, the conflict above it; the transfer waits for its decision."""
        self._show_page(self.preview)
        self.conflict.show_item(item)
        self.conflict.show()
        if self.isVisible():
            self._grow()
        self.conflict.setFocus()  # the callout, never a button: Enter decides nothing

    def _end_conflicts(self) -> None:
        self.conflict.hide()
        self.transfer.stage.setText(_("Preparando transferência…"))
        self._show_page(self.transfer)

    def _transfer_started(self, _files: int) -> None:
        self._show_page(self.transfer)

    def _show_page(self, page: QWidget) -> None:
        """Only the current page counts for the size, and the window only grows: the preview
        makes it bigger, the progress keeps that size. The stepper and the footer follow."""
        show_only_page(self.pages, page)
        self.download_button.setVisible(page is self.preview and not self._confirmed)
        self.stepper.set_current((self.search, self.preview, self.transfer).index(page))
        if page is self.preview:
            self.note.setText(DRY_RUN_DONE)
        else:
            self.note.setText(self._copying if page is self.transfer else "")
        if self.isVisible():  # before the first show, show() takes the size hint by itself
            self._grow()

    def _grow(self) -> None:
        """Grow to fit the current page. The height is asked for the real width: the size
        hint of word-wrapped labels guesses a narrow one, which would make it too tall."""
        width = max(self.width(), self.sizeHint().width())
        layout = self.layout()
        if layout is not None and layout.hasHeightForWidth():
            height = layout.totalHeightForWidth(width)
        else:
            height = self.sizeHint().height()
        self.resize(width, max(self.height(), height))

    def current_page(self) -> QWidget | None:
        return self.pages.currentWidget()

    # -- controller -------------------------------------------------------------------------------
    def _stage(self, text: str) -> None:
        page = self.pages.currentWidget()
        if page is self.transfer:
            self.transfer.stage.setText(text)
        elif page is self.search:
            self.search.stage.setText(text)

    def _progress(self, percent: int, detail: str) -> None:
        if self.pages.currentWidget() is self.transfer:
            self.transfer.set_progress(percent, detail)
        else:
            self.search.set_progress(percent, detail)

    def request_cancel(self) -> None:
        if self.conflict.pending:  # what "Cancelar sincronização" did: nothing more is copied
            self.cancel_button.setEnabled(False)
            self.conflict.decide(Decision.CANCEL)
            return
        if self.pages.currentWidget() is self.preview and not self._confirmed:
            self.download_button.setEnabled(False)
            self.controller.confirm_plan(False)  # ends as CANCELLED, nothing transferred
            return
        self.cancel_button.setEnabled(False)
        self._stage(_("Cancelando…"))
        self.controller.cancel()

    def reject(self) -> None:  # Esc or close: cancel the run, close when rsync has stopped
        if self.controller.running:
            self.request_cancel()
        else:
            super().reject()

    def finish(self) -> None:
        """The run ended (its report was shown when it needs attention): close."""
        self.spinner.stop()
        self.accept()
