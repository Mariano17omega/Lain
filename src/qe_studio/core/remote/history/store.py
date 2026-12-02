"""The table of the run history (spec 118 R2): ``<local_root>/Metadados/historico.sqlite``.

SQLite from the standard library. Every operation opens the database (``timeout=5``: another Lain
may hold it a moment), runs one transaction and closes it; the default journal (``DELETE``), no WAL.
A database whose ``user_version`` is newer than this code knows is never touched: the history is
off (``HistoryUnavailable``). This is the one data file Lain does not write whole with
``atomic_write_text``: SQLite's transactions keep it consistent.

What is stored is tokens and dates, never translated text (spec 118, decision 5).
Blocking: workers only.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass, fields
from datetime import datetime
from pathlib import Path

from ...project.metadata_dir import metadata_of
from .dates import noticed

HISTORY_FILE = "historico.sqlite"
VERSION = 1

# status
WAITING, RUNNING, DONE, FAILED, UNDEFINED = "waiting", "running", "done", "failed", "undefined"
STATUSES = (WAITING, RUNNING, DONE, FAILED, UNDEFINED)
ACTIVE = (WAITING, RUNNING)
FINISHED = (DONE, FAILED, UNDEFINED)
# where a date came from
FROM_LAIN, FROM_QSTATUS, FROM_OUTPUT, FROM_NOTICED = "lain", "qstatus", "output", "noticed"
# why a run failed or is undefined
JOB_FAILED, JOB_LOG, CRASH = "job_failed", "job_log", "crash"
FOLDER_MISSING, NO_JOB_LOG, JOB_LOG_UNREAD = "folder_missing", "no_job_log", "job_log_unread"

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account TEXT NOT NULL,
    job_id TEXT NOT NULL,
    job_name TEXT NOT NULL,
    cores INTEGER,
    remote_dir TEXT NOT NULL,
    script TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ({", ".join(f"'{s}'" for s in STATUSES)})),
    submitted_at TEXT NOT NULL,
    started_at TEXT,
    ended_at TEXT,
    submitted_epoch REAL NOT NULL,
    submitted_from TEXT NOT NULL,
    ended_from TEXT,
    reason TEXT,
    detail TEXT,
    evaluated_log TEXT,
    updated_at TEXT NOT NULL
)
"""


class HistoryUnavailable(Exception):
    """Why the history cannot be used in this session (English: it goes to the log and the toast)."""


@dataclass(frozen=True)
class Run:
    id: int
    account: str
    job_id: str
    job_name: str
    cores: int | None
    remote_dir: str
    script: str
    status: str
    submitted_at: str
    started_at: str | None
    ended_at: str | None
    submitted_epoch: float
    submitted_from: str
    ended_from: str | None
    reason: str | None
    detail: str | None
    evaluated_log: str | None
    updated_at: str


COLUMNS = tuple(field.name for field in fields(Run))
_EDITABLE = frozenset(COLUMNS) - {"id", "updated_at"}


def history_path(local_root: Path) -> Path:
    """Where the history of ``local_root`` lives."""
    return metadata_of(local_root) / HISTORY_FILE


def _now() -> str:
    return noticed(datetime.now())


class HistoryStore:
    """The ``runs`` table of one database file. ``open`` makes the folder and the table."""

    def __init__(self, path: Path):
        self.path = Path(path)

    @classmethod
    def open(cls, local_root: Path) -> HistoryStore:
        """The history of ``local_root``, ready to use; ``HistoryUnavailable`` when its folder cannot
        be made, the file cannot be opened or it was written by a newer Lain."""
        store = cls(history_path(local_root))
        try:
            store.path.parent.mkdir(exist_ok=True)  # never the root itself
            store.ensure()
        except (OSError, sqlite3.Error) as exc:
            raise HistoryUnavailable(f"{store.path}: {exc}") from exc
        return store

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        return connection

    def ensure(self) -> None:
        """Create the table when the file is new; refuse a newer schema."""
        with closing(self._connect()) as db, db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > VERSION:
                raise HistoryUnavailable(
                    f"{self.path}: written by a newer Lain (version {version} > {VERSION})"
                )
            db.execute(_SCHEMA)
            if version < VERSION:
                db.execute(f"PRAGMA user_version = {VERSION}")

    def add(
        self,
        *,
        account: str,
        job_id: str,
        job_name: str,
        remote_dir: str,
        script: str,
        submitted_at: str,
        submitted_epoch: float,
        submitted_from: str = FROM_LAIN,
        status: str = WAITING,
        cores: int | None = None,
    ) -> int:
        """A new row; its id."""
        row = {
            "account": account,
            "job_id": job_id,
            "job_name": job_name,
            "cores": cores,
            "remote_dir": remote_dir,
            "script": script,
            "status": status,
            "submitted_at": submitted_at,
            "submitted_epoch": submitted_epoch,
            "submitted_from": submitted_from,
            "updated_at": _now(),
        }
        names = ", ".join(row)
        marks = ", ".join(f":{name}" for name in row)
        with closing(self._connect()) as db, db:
            cursor = db.execute(f"INSERT INTO runs ({names}) VALUES ({marks})", row)
            assert cursor.lastrowid is not None
            return cursor.lastrowid

    def _select(self, where: str = "", args: Iterable[object] = ()) -> list[Run]:
        query = f"SELECT {', '.join(COLUMNS)} FROM runs {where} ORDER BY id DESC"
        with closing(self._connect()) as db:
            return [Run(**dict(row)) for row in db.execute(query, tuple(args))]

    def get(self, run_id: int) -> Run | None:
        found = self._select("WHERE id = ?", (run_id,))
        return found[0] if found else None

    def all(self) -> list[Run]:
        """Every row, the newest first."""
        return self._select()

    def active(self, account: str) -> list[Run]:
        """The rows of ``account`` still waiting or running, the newest first."""
        return self._select("WHERE account = ? AND status IN (?, ?)", (account, *ACTIVE))

    def update(self, run_id: int, **values: object) -> None:
        """Change some columns of a row (never ``id``); ``updated_at`` follows."""
        unknown = set(values) - _EDITABLE
        if unknown:
            raise ValueError(f"not a column of the history: {sorted(unknown)}")
        if not values:
            return
        row = {**values, "updated_at": _now(), "id": run_id}
        sets = ", ".join(f"{name} = :{name}" for name in row if name != "id")
        with closing(self._connect()) as db, db:
            db.execute(f"UPDATE runs SET {sets} WHERE id = :id", row)

    def remove(self, run_ids: Iterable[int]) -> int:
        """Delete these rows; how many there were."""
        ids = [(run_id,) for run_id in run_ids]
        with closing(self._connect()) as db, db:
            before = db.total_changes
            db.executemany("DELETE FROM runs WHERE id = ?", ids)
            return db.total_changes - before

    def clear_finished(self) -> int:
        """Delete the rows that are done, failed or undefined (spec 119); how many."""
        with closing(self._connect()) as db, db:
            marks = ", ".join("?" for _status in FINISHED)
            return db.execute(f"DELETE FROM runs WHERE status IN ({marks})", FINISHED).rowcount
