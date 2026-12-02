"""The table of the run history (spec 118 R2, R8.1)."""

import sqlite3
from contextlib import closing

import pytest

from qe_studio.core.remote.history.store import (
    DONE,
    FAILED,
    RUNNING,
    UNDEFINED,
    VERSION,
    HistoryStore,
    HistoryUnavailable,
    history_path,
)
from run_history_helpers import ACCOUNT, add_run, open_store


def test_the_file_lives_in_the_metadata_folder_with_its_version(tmp_path):
    store = open_store(tmp_path)
    assert store.path == tmp_path / "Metadados" / "historico.sqlite" == history_path(tmp_path)
    with closing(sqlite3.connect(store.path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == VERSION == 1
        mode = db.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode == "delete"


def test_a_missing_root_is_never_made(tmp_path):
    with pytest.raises(HistoryUnavailable):
        HistoryStore.open(tmp_path / "nada")
    assert not (tmp_path / "nada").exists()


def test_add_update_and_read(tmp_path):
    store = open_store(tmp_path)
    run = add_run(store)
    assert (run.status, run.cores, run.submitted_from, run.started_at) == (
        "waiting",
        None,
        "lain",
        None,
    )
    store.update(run.id, status=RUNNING, cores=32, started_at="2026-10-24 09:00:00")
    again = store.get(run.id)
    assert again is not None and (again.status, again.cores) == (RUNNING, 32)
    with pytest.raises(ValueError):
        store.update(run.id, id=7)
    with pytest.raises(sqlite3.IntegrityError):
        store.update(run.id, status="Concluída")  # a token, never a translated name


def test_newest_first_and_only_the_active_rows_of_the_account(tmp_path):
    store = open_store(tmp_path)
    first, second = add_run(store, "1"), add_run(store, "2")
    other = add_run(store, "3", account="outro@hpc")
    store.update(first.id, status=DONE)
    assert [run.job_id for run in store.all()] == ["3", "2", "1"]
    assert [run.id for run in store.active(ACCOUNT)] == [second.id]
    assert [run.id for run in store.active("outro@hpc")] == [other.id]


def test_remove_and_clear_finished(tmp_path):
    store = open_store(tmp_path)
    runs = [add_run(store, str(i)) for i in range(5)]
    for run, status in zip(runs, (DONE, FAILED, UNDEFINED, RUNNING), strict=False):
        store.update(run.id, status=status)
    assert store.remove([runs[0].id]) == 1
    assert store.clear_finished() == 2
    assert sorted(run.job_id for run in store.all()) == ["3", "4"]


def test_a_newer_database_is_never_touched(tmp_path):
    store = open_store(tmp_path)
    add_run(store)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("PRAGMA user_version = 2")
    before = store.path.read_bytes()
    with pytest.raises(HistoryUnavailable):
        HistoryStore.open(tmp_path)
    assert store.path.read_bytes() == before


def test_only_tokens_and_dates_are_stored(tmp_path):
    """Nothing persisted depends on the language (spec 118 decision 5)."""
    store = open_store(tmp_path)
    run = add_run(store)
    store.update(run.id, status=FAILED, reason="job_failed", ended_from="output")
    with closing(sqlite3.connect(store.path)) as db:
        values = [v for row in db.execute("SELECT * FROM runs") for v in row if isinstance(v, str)]
    words = ("Concluída", "Falha", "Executando", "Esperando", "Indefinido", "Done", "Running")
    assert not [value for value in values if any(word in value for word in words)]
