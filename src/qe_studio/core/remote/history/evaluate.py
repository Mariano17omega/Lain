"""The state of a job that left the queue (spec 118 R5), decided on the cluster when it is noticed.

The folder is listed and its small files (up to 1 MB, as a cancellation copies them: the job log
``<name>.o<id>``, ``CRASH``, the script, small outputs) are copied into a temporary folder of the
cache, read and removed. A file belongs to this job when its date on the cluster is not older than
the submission minus ``SKEW_SECONDS`` (decision 4: an old ``CRASH`` of the same folder does not decide).

- failed: the log has a ``Job failed: …`` line (the scripts' ``check_step``, spec 103); or it has
  content that is neither the job's machines (spec 85) nor the output of a finished run (the grid's
  rule, spec 50); or there is a ``CRASH`` of this job.
- undefined: the folder is gone, the job left no log (removed while it waited), or the log is over
  1 MB and was not read.
- done otherwise. The end is the latest "This run was terminated on" of the copied files of this
  job; without one, the moment Lain noticed (spec 118: the user's decision).

Blocking (ssh, rsync): workers only.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ... import cancel
from ...config import AppConfig
from ...files.job_log import clean_job_log
from ...files.run_errors import CRASH_NAME
from ..cluster_jobs import job_output, same_job_name
from ..failure import RemoteFailure
from ..inputs import NEVER_INPUTS, copy_small_files, not_run, scratch, unusable
from ..listing import RemoteEntry, list_remote
from .dates import last_terminated, noticed
from .store import (
    CRASH,
    DONE,
    FAILED,
    FOLDER_MISSING,
    FROM_NOTICED,
    FROM_OUTPUT,
    JOB_FAILED,
    JOB_LOG,
    JOB_LOG_UNREAD,
    NO_JOB_LOG,
    UNDEFINED,
    Run,
)

log = logging.getLogger(__name__)

SKEW_SECONDS = 300  # the cluster's clock against the computer's (decision 4)
MAX_BYTES = 1024 * 1024  # rsync's ``--max-size=1M``
FAILED_LINE = "Job failed:"
# What the copy leaves out: as for the inputs of a cancellation, but the script comes (the log's
# machines are checked against its ``-pe``).
HISTORY_SKIP = tuple(pattern for pattern in NEVER_INPUTS if pattern != "*.qsub")


@dataclass(frozen=True)
class Evaluation:
    status: str
    ended_at: str
    ended_from: str
    reason: str | None = None
    detail: str | None = None
    evaluated_log: str | None = None

    def fields(self) -> dict[str, object]:
        """The columns of the history it sets."""
        return {
            "status": self.status,
            "ended_at": self.ended_at,
            "ended_from": self.ended_from,
            "reason": self.reason,
            "detail": self.detail,
            "evaluated_log": self.evaluated_log,
        }


def job_log_of(
    run: Run, entries: Iterable[RemoteEntry], latest: bool = False
) -> RemoteEntry | None:
    """The scheduler output of ``run`` among a folder's files: ``<name>.o<job-ID>`` with its ID.
    ``latest``: the one with the highest ID not below it (a later run by hand decides, R6)."""
    found: list[tuple[int, RemoteEntry]] = []
    for entry in entries:
        cancel.check()
        parsed = job_output(entry.name) if not entry.is_dir else None
        if parsed is None or not same_job_name(parsed[0], run.job_name):
            continue
        name, job_id = parsed
        if job_id == run.job_id or (latest and int(job_id) >= int(run.job_id)):
            found.append((int(job_id), entry))
    if not found:
        return None
    return max(found, key=lambda item: (item[0], item[1].mtime))[1]


def _undefined(reason: str, now: datetime, evaluated_log: str | None = None) -> Evaluation:
    return Evaluation(UNDEFINED, noticed(now), FROM_NOTICED, reason, None, evaluated_log)


def evaluate(
    config: AppConfig,
    run: Run,
    password: str | None,
    now: datetime,
    latest: bool = False,
) -> Evaluation | RemoteFailure:
    """The state of ``run`` read in its folder; why it could not be read (the row stays as it is and
    the next answer of the queue tries again). ``now``: the moment the change was noticed."""
    listing = list_remote(config, run.remote_dir, password)
    if isinstance(listing, RemoteFailure):
        if listing.missing and listing.answered:
            return _undefined(FOLDER_MISSING, now)
        return listing
    files = [entry for entry in listing if not entry.is_dir and not entry.link]
    job_log = job_log_of(run, files, latest)
    if job_log is None:
        return _undefined(NO_JOB_LOG, now)
    if job_log.size > MAX_BYTES:
        return _undefined(JOB_LOG_UNREAD, now, job_log.name)
    since = run.submitted_epoch - SKEW_SECONDS
    mine = {entry.name for entry in files if entry.mtime >= since} | {job_log.name}
    try:
        with scratch() as folder:
            where = Path(folder)
            result = copy_small_files(config, run.remote_dir, where, password, skip=HISTORY_SKIP)
            if isinstance(result, RemoteFailure):
                return result
            copied = where / job_log.name
            arrived = not result.timed_out and copied.is_file()
            failure = unusable(result, arrived)
            if failure is not None:
                return failure
            return _judge(where, job_log.name, mine, now)
    except OSError as exc:
        return not_run(exc)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _judge(folder: Path, log_name: str, mine: set[str], now: datetime) -> Evaluation:
    """The verdict on the copy in ``folder``; ``mine``: the names of this job's files."""
    log_path = folder / log_name
    text = _read(log_path)
    ended = _ended(folder, mine, now)
    failed_line = next(
        (line.strip() for line in text.splitlines() if line.strip().startswith(FAILED_LINE)), None
    )
    if failed_line is not None:
        return Evaluation(FAILED, *ended, JOB_FAILED, failed_line, log_name)
    if text.strip() and "JOB DONE" not in text and not clean_job_log(log_path, text):
        return Evaluation(FAILED, *ended, JOB_LOG, log_name, log_name)
    if CRASH_NAME in mine and (folder / CRASH_NAME).is_file():
        return Evaluation(FAILED, *ended, CRASH, CRASH_NAME, log_name)
    return Evaluation(DONE, *ended, None, None, log_name)


def _ended(folder: Path, mine: set[str], now: datetime) -> tuple[str, str]:
    """(date, source): the latest end stamped in this job's copied files, else ``now``."""
    stamps: list[str] = []
    for name in sorted(mine):
        cancel.check()
        path = folder / name
        if not path.is_file():
            continue  # over 1 MB, or skipped by its name
        if (stamp := last_terminated(_read(path))) is not None:
            stamps.append(stamp)
    if stamps:
        return max(stamps), FROM_OUTPUT
    return noticed(now), FROM_NOTICED
