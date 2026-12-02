"""Shared pieces of the run history tests (spec 118): a store in a temporary root and its rows."""

from __future__ import annotations

from pathlib import Path

from qe_studio.core.remote.history.store import RUNNING, HistoryStore, Run

from jobs_helpers import USER

ACCOUNT = f"{USER}@hpc.example"


def add_run(
    store: HistoryStore,
    job_id: str = "24000",
    name: str = "Bands-kao-b",
    remote_dir: str = "/home/u/runs/ilita/Bands",
    epoch: float = 1_761_400_000.0,
    account: str = ACCOUNT,
) -> Run:
    """A row as a submission writes it (``waiting``)."""
    run_id = store.add(
        account=account,
        job_id=job_id,
        job_name=name,
        remote_dir=remote_dir,
        script="bands.qsub",
        submitted_at="2026-10-24 08:59:00",
        submitted_epoch=epoch,
    )
    run = store.get(run_id)
    assert run is not None
    return run


def open_store(root: Path) -> HistoryStore:
    root.mkdir(parents=True, exist_ok=True)
    return HistoryStore.open(root)


def a_run(
    job_id: str = "24000",
    name: str = "Bands-kao-b",
    remote_dir: str = "/home/u/runs/ilita/Bands",
    account: str = ACCOUNT,
    status: str = RUNNING,
    run_id: int = 1,
) -> Run:
    """A row as the history holds it, without a database (the queue popup's ``run_of``)."""
    return Run(
        id=run_id,
        account=account,
        job_id=job_id,
        job_name=name,
        cores=16,
        remote_dir=remote_dir,
        script="bands.qsub",
        status=status,
        submitted_at="2026-10-24 08:59:00",
        started_at=None,
        ended_at=None,
        submitted_epoch=1_761_400_000.0,
        submitted_from="lain",
        ended_from=None,
        reason=None,
        detail=None,
        evaluated_log=None,
        updated_at="2026-10-24 09:00:00",
    )
