"""What one answer of the queue changes in the run history (spec 118 R4.1). Pure.

For each row of the account still waiting or running: its job (same ID, and a name ``same_job_name``
accepts, since the queue may cut it) among the running jobs → ``running``, with the start and the
cores of the queue; among the waiting ones → still ``waiting``, the first time with the queue's
"submit time" and cores; in neither → it left the queue and its folder decides (``evaluate``), unless it was submitted after the
queue was asked: that answer cannot know it, and the next one decides.
Rows that are done, failed or undefined are never looked at.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from ..cluster_jobs import Job, JobsSnapshot, same_job_name
from .dates import from_qstatus
from .store import ACTIVE, FROM_QSTATUS, RUNNING, WAITING, Run


@dataclass(frozen=True)
class Change:
    run: Run
    fields: dict[str, object] = field(default_factory=dict)  # the columns to write
    left: bool = False  # out of the queue: the folder must be evaluated


def find_job(run: Run, jobs: Iterable[Job]) -> Job | None:
    """The job of ``run`` among ``jobs``: the same ID, a name the queue may have cut."""
    return next(
        (j for j in jobs if j.job_id == run.job_id and same_job_name(j.name, run.job_name)), None
    )


def run_for(job: Job, runs: Iterable[Run]) -> Run | None:
    """The row of ``job`` among ``runs`` (the queue popup, spec 120): ``find_job`` the other way
    round, the newest row first when two match."""
    return next((run for run in runs if find_job(run, (job,)) is not None), None)


def _date(job: Job) -> str | None:
    try:
        return from_qstatus(job.date)
    except ValueError:
        return None


def queue_fields(run: Run, snapshot: JobsSnapshot, user: str) -> dict[str, object] | None:
    """The columns that change for ``run`` while its job is in the queue (maybe none: {}); None
    when the job is not there."""
    job = find_job(run, snapshot.mine(user))
    if job is not None:
        values: dict[str, object] = {"status": RUNNING, "cores": job.slots}
        if (started := _date(job)) is not None:
            values["started_at"] = started
        return _changed(run, values)
    job = find_job(run, snapshot.queued(user))
    if job is None:
        return None
    values = {"status": WAITING, "cores": job.slots}
    if run.submitted_from != FROM_QSTATUS and (submitted := _date(job)) is not None:
        values |= {"submitted_at": submitted, "submitted_from": FROM_QSTATUS}
    return _changed(run, values)


def _changed(run: Run, values: dict[str, object]) -> dict[str, object]:
    return {name: value for name, value in values.items() if getattr(run, name) != value}


def changes(runs: Iterable[Run], snapshot: JobsSnapshot, user: str, account: str) -> list[Change]:
    """What ``snapshot`` changes in the active ``runs`` of ``account``; a row with nothing to change
    is left out."""
    found: list[Change] = []
    for run in runs:
        if run.account != account or run.status not in ACTIVE:
            continue
        values = queue_fields(run, snapshot, user)
        if values is None:
            if snapshot.asked_at is None or run.submitted_epoch < snapshot.asked_at:
                found.append(Change(run, left=True))
        elif values:
            found.append(Change(run, values))
    return found
