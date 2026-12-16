"""Whether a simulation folder holds the trace of a failed run (spec 50 R2).

Only the latest run counts: the job stdout logs (``job.o12345``) of the highest job number in the
folder, whatever their names (all the tasks of an array job). Such a log shows an error when it is
not empty, unless it is the output of a finished run (a pw.x run without ``> scf.out`` prints there,
and its row in the grid reads OK, not ERRO) or only lists the job's machines (spec 85). A ``CRASH``
file (pw.x writes it only when it stops on an error) counts too, unless it is older than that log:
an earlier run left it. One ``scandir`` of the folder itself; only a log with content is sniffed,
through the caller's cache. It runs in the detection worker, never while painting.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ...i18n import _
from ..sniff import FileSniff
from .job_log import stdout_job_id

CRASH_NAME = "CRASH"
# A CRASH this much older than the latest log is not that run's; both dates are the cluster's.
SAME_RUN_SECONDS = 300


@dataclass(frozen=True)
class RunError:
    kind: Literal["crash", "job_log"]
    name: str  # the file that caused it

    @property
    def tooltip(self) -> str:
        if self.kind == "crash":
            return _("Erro de simulação: arquivo {name}").format(name=self.name)
        return _("Erro de simulação: {name} não corresponde às máquinas do job").format(
            name=self.name
        )


def run_error(folder: Path, sniff: Callable[[Path], FileSniff] | None = None) -> RunError | None:
    """The error ``folder``'s latest run shows, or None. ``CRASH`` (any size) wins over a job log;
    of the latest job's logs, the first by name that has content and, when ``sniff`` is given, is
    neither the output of a finished run nor only the job's machines. An earlier job's log never
    decides, even when the latest is empty. Subfolders and ``job.e<id>`` do not count."""
    crash: os.DirEntry[str] | None = None
    logs: list[tuple[int, os.DirEntry[str]]] = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name == CRASH_NAME:
                    if _is_regular(entry):
                        crash = entry
                elif (job_id := stdout_job_id(entry.name)) is not None and _is_file(entry):
                    logs.append((job_id, entry))
    except OSError:
        return None
    last_id = max((job_id for job_id, _entry in logs), default=None)
    last = sorted((entry for job_id, entry in logs if job_id == last_id), key=lambda e: e.name)
    if crash is not None and not _left_before(crash, last):
        return RunError("crash", CRASH_NAME)
    for entry in last:
        if not _has_content(entry):
            continue
        info = sniff(Path(entry.path)) if sniff is not None else None
        if info is None or not (_finished(info) or info.clean_job_log):
            return RunError("job_log", entry.name)
    return None


def _left_before(crash: os.DirEntry[str], logs: list[os.DirEntry[str]]) -> bool:
    """Whether ``crash`` is from a run before the one of ``logs``. Without a log, or a date that
    cannot be read, it is not."""
    if not logs:
        return False
    try:
        started = min(entry.stat().st_mtime for entry in logs)
        return crash.stat(follow_symlinks=False).st_mtime < started - SAME_RUN_SECONDS
    except OSError:
        return False


def _finished(sniff: FileSniff) -> bool:
    """A finished run: what ``file_kinds.status_label`` shows as OK or AVISO."""
    return sniff.has_run_state and sniff.job_done is True


def _is_regular(entry: os.DirEntry[str]) -> bool:
    try:
        return entry.is_file(follow_symlinks=False)
    except OSError:
        return False


def _is_file(entry: os.DirEntry[str]) -> bool:
    """A file or a link to one."""
    try:
        return entry.is_file()
    except OSError:
        return False


def _has_content(entry: os.DirEntry[str]) -> bool:
    try:
        return entry.stat().st_size > 0
    except OSError:
        return False
