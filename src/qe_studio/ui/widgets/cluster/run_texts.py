"""What a run of the history says, in the language of the window: its state, why it failed, and the
seal of its row (spec 137 R3).

The stored values are tokens (spec 118 R2.2): translated here, when shown. The history panel, its
rows, the details dialog and the notices of the controller all read them from this module.
"""

from __future__ import annotations

from ....core.remote.history.store import (
    CRASH,
    DONE,
    FAILED,
    FOLDER_MISSING,
    JOB_FAILED,
    JOB_LOG,
    JOB_LOG_UNREAD,
    NO_JOB_LOG,
    RUNNING,
    UNDEFINED,
    WAITING,
    Run,
)
from ....i18n import N_, _

STATUS_TEXT = {
    WAITING: N_("Esperando na fila"),
    RUNNING: N_("Executando"),
    DONE: N_("Concluída"),
    FAILED: N_("Falha"),
    UNDEFINED: N_("Indefinido"),
}
# The seal of a row is short: "Na fila" where the state says "Esperando na fila".
BADGE_TEXT = {**STATUS_TEXT, WAITING: N_("Na fila")}
# The colour family of a seal (``badge_<token>_*`` of the themes), as the model's b-scf, b-calc…
BADGE_TOKEN = {
    RUNNING: "scf",
    WAITING: "calc",
    DONE: "relax",
    FAILED: "error",
    UNDEFINED: "other",
}
REASON_TEXT = {
    JOB_LOG: N_("o log do job não lista só as máquinas"),
    CRASH: N_("arquivo CRASH"),
    FOLDER_MISSING: N_("pasta não encontrada no cluster"),
    JOB_LOG_UNREAD: N_("o log do job passa de 1 MB"),
}


def status_text(status: str) -> str:
    """The state of a run, in the language of the window."""
    return _(STATUS_TEXT[status]) if status in STATUS_TEXT else status


def badge_text(status: str) -> str:
    """The seal of a row of the history."""
    return _(BADGE_TEXT[status]) if status in BADGE_TEXT else status


def reason_text(run: Run) -> str:
    """Why the run failed or is undefined, in the language of the window; "" for none."""
    if run.reason is None:
        return ""
    if run.reason == JOB_FAILED:
        return run.detail or ""  # the job's own line: "Job failed: scf.out (status 1)"
    if run.reason == NO_JOB_LOG:
        log_name = f"{run.job_name}.o{run.job_id}"
        return _("o job não deixou {log}").format(log=log_name)
    return _(REASON_TEXT[run.reason]) if run.reason in REASON_TEXT else run.reason
