"""Submitting a ``.qsub`` from the cluster mode (spec 69 R2, spec 71 R3): ``cd`` to its folder,
``chmod a+x`` and ``cluster.submit_command`` (``qsub``), never while a job of the user runs in that
folder or a job Lain submitted from it is still in the queue.

The only link the cluster gives between a job and a folder is the scheduler's output, ``<name>.o<id>``,
which ``#$ -cwd`` and ``#$ -j y`` put in the folder the job was submitted from when it starts. So
the folder is listed again (never the cache) and the queue asked again (``cluster.jobs_command``):
a running job of the user with its ``.o`` in the folder blocks the submission, and so does a queue
that could not be read. A job that still waits leaves nothing in the folder, but the ones Lain
submitted are in its log (``submit_log``): one of this folder still in the queue blocks too. All of
it is checked when the plan is made and again right before ``qsub``: a job may have started while
the confirmation was open.

A job of the user with the script's name (``#$ -N``), running or waiting anywhere, does not block:
the plan carries it and the user is asked first (spec 71 R3); one that shows up after that question
blocks. A forgotten ``<prefix>.EXIT`` (spec 70) is only reported: pw.x would stop at its first check.

An answer that never came (the time limit, or a connection lost after the line was sent) says nothing
about the job: ``qsub`` may have taken it. The queue is asked once more, and the one new job of the
script's name is the one just sent; without it the answer is ``SubmitUnsure``, never a plain failure.

Everything here blocks: it runs in a worker.
"""

from __future__ import annotations

import logging
import re
import shlex
from dataclasses import dataclass, replace

from ...i18n import _
from ..config import AppConfig
from ..sync.command import CommandResult
from ..sync.rsync_errors import SSH_FAILED
from .actions import checked_dir, checked_name, run_action
from .cluster_jobs import Job, JobsSnapshot, fetch_jobs, running_in, same_job_name
from .failure import RemoteFailure, classify_failure, explained
from .history.update import record_submission
from .inputs import fetch_job_name
from .listing import list_remote
from .submit_log import Logged, log_for_check, logged_here, record

log = logging.getLogger(__name__)

SETTING = "cluster.submit_command"
_SUBMITTED = re.compile(
    r'^Your job(?:-array)? (\d+)(?:\.\S+)? \("(.*)"\) has been submitted', re.MULTILINE
)
# ssh's own words when it never connected: the line was not sent.
_NEVER_SENT = ("ssh: connect to host", "Could not resolve hostname")


@dataclass(frozen=True)
class Submitted:
    job_id: str
    name: str
    log_error: str = ""  # why the job could not be written in the log of submitted jobs
    history_error: str = ""  # why it could not be written in the run history (spec 118 R3.2)


@dataclass(frozen=True)
class SubmitBlocked:
    message: str


@dataclass(frozen=True)
class SubmitUnsure:
    """The line was sent and its answer never came: the job may be in the queue."""

    message: str
    failure: RemoteFailure | None = None  # why the queue could not be asked; None: it answered


@dataclass(frozen=True)
class SubmitPlan:
    remote_dir: str
    script: str
    steps: tuple[str, ...]  # what runs on the cluster, in order (the dialog shows one per line)
    exit_files: tuple[str, ...]  # a forgotten EXIT in the folder: pw.x would stop at once
    job_name: str = ""  # what SGE will call the job: its ``#$ -N``, else the script's name
    same_name: tuple[Job, ...] = ()  # the user's jobs of that name, running or waiting

    @property
    def line(self) -> str:
        """The exact text that goes to ssh."""
        return " && ".join(self.steps)


@dataclass(frozen=True)
class FolderState:
    exit_files: tuple[str, ...]
    snapshot: JobsSnapshot  # the queue asked for the check


def submit_steps(config: AppConfig, remote_dir: str, script: str) -> tuple[str, str, str]:
    """``cd``, ``chmod a+x`` and the submission; ``ValueError`` for a name or folder refused by
    ``core/remote/actions.py``."""
    folder = checked_dir(config, remote_dir)
    name = shlex.quote(checked_name(script))
    return (f"cd {folder}", f"chmod a+x {name}", f"{config.cluster.submit_command} {name}")


def parse_submitted(stdout: str) -> Submitted | None:
    """The job of ``Your job <id> ("<name>") has been submitted`` (``Your job-array <id>.<range>``
    for an array), on any line; None otherwise."""
    match = _SUBMITTED.search(stdout)
    return Submitted(match.group(1), match.group(2)) if match else None


def same_name(snapshot: JobsSnapshot, user: str, name: str) -> tuple[Job, ...]:
    """The jobs of ``user`` called ``name``, running first, then waiting."""
    return tuple(job for job in (*snapshot.mine(user), *snapshot.queued(user)) if job.name == name)


def _logged_block(
    config: AppConfig, remote_dir: str, snapshot: JobsSnapshot, entries: list[Logged]
) -> str:
    """Why a job Lain submitted from ``remote_dir`` blocks a new one; "" when none is in the queue."""
    user = config.cluster.user
    logged = logged_here(entries, config.cluster.account, remote_dir)
    for job in (*snapshot.mine(user), *snapshot.queued(user)):
        if not any(i == job.job_id and same_job_name(job.name, n) for i, n in logged):
            continue
        if job.running:
            message = _(
                "O job {job_id} ({name}), que o Lain submeteu desta pasta, ainda está em execução. "
                "Espere ele terminar ou cancele-o antes de submeter outro script."
            )
        else:
            message = _(
                "O job {job_id} ({name}), que o Lain submeteu desta pasta, ainda está na fila. "
                "Espere ele terminar ou cancele-o pela fila antes de submeter outro script."
            )
        return message.format(job_id=job.job_id, name=job.name)
    return ""


def folder_check(
    config: AppConfig, remote_dir: str, password: str | None = None
) -> FolderState | SubmitBlocked | RemoteFailure:
    """The EXIT files of ``remote_dir``, listed again, and the queue, asked again, when no job of the
    user runs in the folder and none Lain submitted from it is in the queue."""
    listing = list_remote(config, remote_dir, password)
    if isinstance(listing, RemoteFailure):
        return listing
    jobs = fetch_jobs(config, password)
    if isinstance(jobs, RemoteFailure):
        message = _(
            "Não foi possível conferir se já roda um job nesta pasta: {message}. Nada foi submetido."
        )
        return explained(jobs, message)
    names = [entry.name for entry in listing if not entry.is_dir]
    running = running_in(names, jobs, config.cluster.user)
    if running:
        message = _(
            "Já há um job seu em execução nesta pasta: {name} (job {job_id}). Espere ele terminar "
            "ou cancele-o antes de submeter outro script."
        )
        return SubmitBlocked(message.format(name=running[0].name, job_id=running[0].job_id))
    entries = log_for_check(_("Nada foi submetido."))
    if isinstance(entries, RemoteFailure):
        return entries
    blocked = _logged_block(config, remote_dir, jobs, entries)
    if blocked:
        return SubmitBlocked(blocked)
    exits = tuple(name for name in names if name == "EXIT" or name.endswith(".EXIT"))
    return FolderState(exits, jobs)


def plan_submit(
    config: AppConfig, remote_dir: str, script: str, password: str | None = None
) -> SubmitPlan | SubmitBlocked | RemoteFailure:
    """What "Submeter…" will run, after the folder check and with the script's job name read;
    nothing runs that changes the cluster."""
    try:
        steps = submit_steps(config, remote_dir, script)
    except ValueError as exc:
        return RemoteFailure(str(exc), local=True)
    checked = folder_check(config, remote_dir, password)
    if isinstance(checked, SubmitBlocked | RemoteFailure):
        return checked
    name = fetch_job_name(config, remote_dir, script, password)
    if isinstance(name, RemoteFailure):
        return name
    same = same_name(checked.snapshot, config.cluster.user, name)
    return SubmitPlan(remote_dir, script, steps, checked.exit_files, name, same)


def _logged(config: AppConfig, plan: SubmitPlan, submitted: Submitted) -> Submitted:
    """``submitted``, written in the log of submitted jobs and in the run history (spec 118 R3);
    why it could not be, in ``log_error`` and ``history_error``: neither undoes the job."""
    try:
        record(
            config.cluster.account, submitted.job_id, submitted.name, plan.remote_dir, plan.script
        )
    except (OSError, ValueError) as exc:
        log.error("file: cannot log the submitted job %s: %s", submitted.job_id, exc)
        submitted = replace(submitted, log_error=str(exc))
    error = record_submission(
        config, submitted.job_id, submitted.name, plan.remote_dir, plan.script
    )
    return replace(submitted, history_error=error) if error else submitted


def _may_have_run(result: CommandResult, failure: RemoteFailure) -> bool:
    """Whether the cluster may have run a line whose answer is ``failure``: the time limit, or ssh
    itself failing after it connected. An error of ``qsub`` has a code of its own."""
    if result.timed_out:
        return True
    lost = failure.connection and result.code == SSH_FAILED
    return lost and not any(words in result.stderr for words in _NEVER_SENT)


def _without_answer(
    config: AppConfig,
    plan: SubmitPlan,
    before: JobsSnapshot,
    failure: RemoteFailure,
    password: str | None,
) -> Submitted | SubmitUnsure:
    """Look in the queue for the job of a line that got no answer: the one job of the user with the
    script's name that was not there ``before``."""
    jobs = fetch_jobs(config, password)
    if isinstance(jobs, JobsSnapshot):
        user = config.cluster.user
        known = {job.job_id for job in (*before.mine(user), *before.queued(user))}
        new = [
            job
            for job in (*jobs.mine(user), *jobs.queued(user))
            if job.job_id not in known and same_job_name(job.name, plan.job_name)
        ]
        if len(new) == 1:
            log.info(
                "cluster: no answer from the submission, job %s is in the queue", new[0].job_id
            )
            return _logged(config, plan, Submitted(new[0].job_id, plan.job_name))
    log.warning("cluster: no answer from the submission in %s: it may have run", plan.remote_dir)
    message = _(
        "O cluster não confirmou a submissão ({cause}): o job pode ter sido submetido. Confira a "
        "fila antes de submeter de novo."
    ).format(cause=failure.message.rstrip("."))
    return SubmitUnsure(message, jobs if isinstance(jobs, RemoteFailure) else None)


def submit(
    config: AppConfig, plan: SubmitPlan, password: str | None = None
) -> Submitted | str | SubmitBlocked | SubmitUnsure | RemoteFailure:
    """Check the folder again, then run ``plan.line``: the job (written in the log of submitted
    jobs), the first line of an answer that was not recognized (``qsub`` ended with code 0), why
    nothing was submitted, or ``SubmitUnsure`` when the cluster did not say."""
    checked = folder_check(config, plan.remote_dir, password)
    if isinstance(checked, SubmitBlocked | RemoteFailure):
        return checked
    known = {job.job_id for job in plan.same_name}
    for job in same_name(checked.snapshot, config.cluster.user, plan.job_name):
        if job.job_id not in known:
            message = _(
                "Um job seu chamado {name} apareceu no cluster depois da confirmação (job "
                "{job_id}): nada foi submetido."
            )
            return SubmitBlocked(message.format(name=job.name, job_id=job.job_id))
    result = run_action(config, plan.line, password)
    if isinstance(result, RemoteFailure):
        return result
    submitted = parse_submitted(result.stdout)
    if submitted is not None:  # whatever the code: a connection may drop after qsub answered
        return _logged(config, plan, submitted)
    if result.code != 0:
        command = config.cluster.submit_command
        failure = classify_failure(result, command, SETTING, ("cd", "chmod"))
        if _may_have_run(result, failure):
            return _without_answer(config, plan, checked.snapshot, failure, password)
        return failure
    return next((ln.strip() for ln in result.stdout.splitlines() if ln.strip()), "")
