"""The ways into the run history (spec 118 R3, R4, R6): a submission, an answer of the queue,
"Atualizar status" of one row, and the panel's reading, "Remover" and "Limpar" (spec 119). Each
opens the history of ``paths.local_root``, so a reloaded config follows its new root. Blocking:
workers only.
"""

from __future__ import annotations

import logging
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ... import cancel
from ...config import AppConfig
from ..cluster_jobs import JobsSnapshot, fetch_jobs
from ..failure import RemoteFailure
from .dates import noticed
from .evaluate import evaluate
from .folders import failure_log
from .lifecycle import changes, queue_fields
from .store import HistoryStore, HistoryUnavailable, Run, history_path

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class HistoryOff:
    """The history cannot be used: its folder, its file or its version (English, for the log)."""

    reason: str


@dataclass(frozen=True)
class Updated:
    changed: tuple[tuple[str, str], ...]  # (job-ID, new status) of each row that changed


def _open(config: AppConfig) -> HistoryStore:
    return HistoryStore.open(config.paths.local_root)


def _existing(config: AppConfig) -> HistoryStore | None:
    """The history of the root when there is one: an answer of the queue never makes the folder of
    a user who has submitted nothing from Lain."""
    return _open(config) if history_path(config.paths.local_root).exists() else None


def record_submission(
    config: AppConfig, job_id: str, job_name: str, remote_dir: str, script: str
) -> str:
    """Add the job ``qsub`` just accepted as waiting; "" when it was written, else why not. Every
    submission is a new row: a new attempt never touches the row of a failed one."""
    try:
        _open(config).add(
            account=config.cluster.account,
            job_id=job_id,
            job_name=job_name,
            remote_dir=remote_dir,
            script=script,
            submitted_at=noticed(datetime.now()),
            submitted_epoch=time.time(),
        )
    except (HistoryUnavailable, sqlite3.Error, OSError) as exc:
        log.warning("file: run history off: %s", exc)
        return str(exc)
    log.info("cluster: run history %s job %s -> %s", config.cluster.account, job_id, "waiting")
    return ""


def _write(store: HistoryStore, account: str, run: Run, values: dict[str, object]) -> str:
    store.update(run.id, **values)
    status = str(values.get("status", run.status))
    log.info("cluster: run history %s job %s -> %s", account, run.job_id, status)
    return status


def update_history(
    config: AppConfig, snapshot: JobsSnapshot, password: str | None, now: datetime | None = None
) -> Updated | HistoryOff:
    """Apply one answer of the queue to the active rows of the account; a job that left the queue
    is evaluated in its folder. A row whose folder could not be read stays as it is (the next
    answer tries again); once the cluster cannot be reached, the rest wait too."""
    cluster = config.cluster
    now = now or datetime.now()
    try:
        store = _existing(config)
        if store is None:
            return Updated(())
        found = changes(store.active(cluster.account), snapshot, cluster.user, cluster.account)
        changed: list[tuple[str, str]] = []
        for change in found:
            if not change.left:
                changed.append(
                    (change.run.job_id, _write(store, cluster.account, change.run, change.fields))
                )
                continue
            verdict = evaluate(config, change.run, password, now)
            if isinstance(verdict, RemoteFailure):
                log.warning(
                    "cluster: run history cannot read job %s: %s",
                    change.run.job_id,
                    verdict.message,
                )
                if not verdict.answered:
                    break
                continue
            changed.append(
                (change.run.job_id, _write(store, cluster.account, change.run, verdict.fields()))
            )
    except (HistoryUnavailable, sqlite3.Error, OSError) as exc:
        log.warning("file: run history off: %s", exc)
        return HistoryOff(str(exc))
    if not changed:
        log.debug("cluster: run history %s unchanged", cluster.account)
    return Updated(tuple(changed))


def refresh_run(
    config: AppConfig, run_id: int, password: str | None, now: datetime | None = None
) -> Run | RemoteFailure | HistoryOff | None:
    """Decide the state of one row again, whatever it is (spec 118 R6): its job in the queue →
    waiting or running; out of it → its folder, by the latest log of the job's name whose ID is not
    below the row's. The row as it is now; None when it no longer exists."""
    now = now or datetime.now()
    cluster = config.cluster
    try:
        store = _existing(config)
        run = store.get(run_id) if store is not None else None
        if store is None or run is None:
            return None
        snapshot = fetch_jobs(config, password)
        if isinstance(snapshot, RemoteFailure):
            return snapshot
        values = queue_fields(run, snapshot, cluster.user)
        if values is not None:
            ended = {"ended_at": None, "ended_from": None, "reason": None, "detail": None}
            values |= {name: None for name in ended if getattr(run, name) is not None}
            values.setdefault("status", run.status)
        else:
            verdict = evaluate(config, run, password, now, latest=True)
            if isinstance(verdict, RemoteFailure):
                return verdict
            values = verdict.fields()
        _write(store, run.account, run, values)
        return store.get(run_id)
    except (HistoryUnavailable, sqlite3.Error, OSError) as exc:
        log.warning("file: run history off: %s", exc)
        return HistoryOff(str(exc))


def read_runs(config: AppConfig) -> list[Run] | HistoryOff:
    """Every row of the history of the root, the newest first (the panel, spec 119); none when the
    root has no history yet (its folder is not made)."""
    try:
        store = _existing(config)
        return store.all() if store is not None else []
    except (HistoryUnavailable, sqlite3.Error, OSError) as exc:
        log.warning("file: run history off: %s", exc)
        return HistoryOff(str(exc))


def read_panel(config: AppConfig) -> tuple[list[Run], dict[int, Path]] | HistoryOff:
    """What the panel shows (spec 137): every row, as ``read_runs``, and the local copy of the file
    that judged each failure, by row id, for those that have one."""
    runs = read_runs(config)
    if isinstance(runs, HistoryOff):
        return runs
    logs: dict[int, Path] = {}
    for run in runs:
        cancel.check()
        if (path := failure_log(config, run)) is not None:
            logs[run.id] = path
    return runs, logs


def active_runs(config: AppConfig) -> list[Run] | HistoryOff:
    """The rows of the current account still waiting or running, the newest first: what the queue
    popup keeps in memory to know each job's folder (spec 120 R1); none without a history."""
    try:
        store = _existing(config)
        return store.active(config.cluster.account) if store is not None else []
    except (HistoryUnavailable, sqlite3.Error, OSError) as exc:
        log.warning("file: run history off: %s", exc)
        return HistoryOff(str(exc))


def remove_runs(config: AppConfig, run_ids: list[int]) -> int | HistoryOff:
    """ "Remover do histórico" (spec 119 R3.2): delete these rows, nothing else; how many."""
    try:
        store = _existing(config)
        removed = store.remove(run_ids) if store is not None else 0
    except (HistoryUnavailable, sqlite3.Error, OSError) as exc:
        log.warning("file: run history off: %s", exc)
        return HistoryOff(str(exc))
    log.info("file: run history %d row(s) removed", removed)
    return removed


def clear_finished(config: AppConfig) -> int | HistoryOff:
    """ "Limpar histórico" (spec 119 R4.2): delete the finished rows; how many."""
    try:
        store = _existing(config)
        removed = store.clear_finished() if store is not None else 0
    except (HistoryUnavailable, sqlite3.Error, OSError) as exc:
        log.warning("file: run history off: %s", exc)
        return HistoryOff(str(exc))
    log.info("file: run history cleared, %d finished row(s) removed", removed)
    return removed
