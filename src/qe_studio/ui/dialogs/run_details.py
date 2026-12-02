"""The dialogs of the run history panel (spec 119): "Detalhes…" of a row (R3.4), every field of
it, read only, and the question of "Limpar histórico" (R4.1).

The stored values are tokens and dates (spec 118 R2.2); they are translated here. "Copiar" puts
the form on the clipboard, one field per line.
"""

from __future__ import annotations

import logging

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from ...core.remote.history.store import (
    CRASH,
    DONE,
    FAILED,
    FOLDER_MISSING,
    FROM_LAIN,
    FROM_NOTICED,
    FROM_OUTPUT,
    FROM_QSTATUS,
    JOB_FAILED,
    JOB_LOG,
    JOB_LOG_UNREAD,
    NO_JOB_LOG,
    Run,
)
from ...i18n import N_, _
from ..widgets.cluster.history_panel import status_text

log = logging.getLogger(__name__)

MISSING = "—"
REASON_TEXT = {
    JOB_LOG: N_("o log do job não lista só as máquinas"),
    CRASH: N_("arquivo CRASH"),
    FOLDER_MISSING: N_("pasta não encontrada no cluster"),
    JOB_LOG_UNREAD: N_("o log do job passa de 1 MB"),
}
SOURCE_TEXT = {
    FROM_LAIN: N_("pelo Lain"),
    FROM_QSTATUS: N_("pelo qstatus"),
    FROM_OUTPUT: N_("das saídas"),
    FROM_NOTICED: N_("quando o Lain percebeu"),
}


def reason_text(run: Run) -> str:
    """Why the row failed or is undefined, in the language of the window; "" for none."""
    if run.reason is None:
        return ""
    if run.reason == JOB_FAILED:
        return run.detail or ""  # the job's own line: "Job failed: scf.out (status 1)"
    if run.reason == NO_JOB_LOG:
        log_name = f"{run.job_name}.o{run.job_id}"
        return _("o job não deixou {log}").format(log=log_name)
    return _(REASON_TEXT[run.reason]) if run.reason in REASON_TEXT else run.reason


def _dated(date: str | None, source: str | None) -> str:
    if date is None:
        return MISSING
    if source in SOURCE_TEXT:
        return f"{date} ({_(SOURCE_TEXT[source])})"
    return date


def fields(run: Run) -> list[tuple[str, str]]:
    """(label, value) of every field of ``run``, in the order of the form."""
    ended = {DONE: _("Conclusão"), FAILED: _("Falha")}.get(run.status, _("Fim"))
    cores = _("não informado") if run.cores is None else str(run.cores)
    return [
        (_("Estado"), status_text(run.status)),
        (_("Job"), run.job_name),
        (_("ID do job"), run.job_id),
        (_("Conta"), run.account),
        (_("Núcleos"), cores),
        (_("Pasta no cluster"), run.remote_dir),
        (_("Script"), run.script),
        (_("Envio"), _dated(run.submitted_at, run.submitted_from)),
        (_("Início"), run.started_at or MISSING),
        (ended, _dated(run.ended_at, run.ended_from)),
        (_("Motivo"), reason_text(run) or MISSING),
        (_("Log avaliado"), run.evaluated_log or MISSING),
        (_("Última atualização"), run.updated_at),
    ]


class RunDetailsDialog(QDialog):
    def __init__(self, run: Run, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(_("Detalhes da execução"))
        self.run = run
        self._fields = fields(run)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for label, value in self._fields:
            shown = QLabel(value)
            shown.setTextFormat(Qt.TextFormat.PlainText)
            shown.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            shown.setWordWrap(True)
            form.addRow(f"{label}:", shown)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.copy_button = buttons.addButton(_("Copiar"), QDialogButtonBox.ButtonRole.ActionRole)
        close = buttons.button(QDialogButtonBox.StandardButton.Close)
        if close is not None:
            close.setText(_("Fechar"))
        assert self.copy_button is not None
        self.copy_button.clicked.connect(self.copy)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def text(self) -> str:
        """The form as text: one ``label: value`` per line."""
        return "\n".join(f"{label}: {value}" for label, value in self._fields)

    def copy(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.text())


def ask_clear_history(parent: QWidget | None, finished: int, active: int) -> bool:
    """True when the user confirmed deleting the ``finished`` runs from the history; "Cancelar" is
    the default."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(_("Limpar histórico"))
    box.setText(
        _(
            "Apagar do histórico as {n} execuções terminadas (concluídas, com falha ou "
            "indefinidas)? As {m} na fila ou em execução continuam no histórico."
        ).format(n=finished, m=active)
    )
    clear = box.addButton(_("Limpar"), QMessageBox.ButtonRole.DestructiveRole)
    cancel = box.addButton(_("Cancelar"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    accepted = box.clickedButton() is clear
    box.deleteLater()
    log.info("confirm: clear history accepted=%s", accepted)
    return accepted
