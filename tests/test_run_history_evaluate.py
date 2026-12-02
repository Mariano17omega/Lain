"""The state of a job that left the queue, read on the cluster (spec 118 R5, R6, R8.4): the real
``rsync`` and ``ssh`` against ``tests/ssh_server.py``."""

import os
import time
from datetime import datetime

from qe_studio.core.config import parse_config
from qe_studio.core.remote.failure import RemoteFailure
from qe_studio.core.remote.history import update as update_module
from qe_studio.core.remote.history.evaluate import Evaluation, evaluate
from qe_studio.core.remote.history.update import HistoryOff, Updated, refresh_run, update_history
from run_history_helpers import add_run, open_store

from jobs_helpers import EMPTY, snapshot

NOW = datetime(2026, 11, 29, 10, 0, 0)
NOTICED = "2026-11-29 10:00:00"
SCRIPT = "#!/bin/bash\n#$ -N teste\n#$ -pe physica 32\n#$ -cwd\n#$ -j y\n"
MACHINES = "ther02 32 physica.q@ther02 UNDEFINED\n"
STAMP = "     This run was terminated on:  19: 8:34  25Nov2026\n"


def setup(ssh_server, tmp_path, files: dict[str, str | bytes] | None = None, epoch=None):
    """(config, run, folder): the job ``teste`` (ID 1) of ``<cluster>/ilita/Bands`` holding ``files``."""
    server, remote = ssh_server
    folder = remote / "ilita" / "Bands"
    folder.mkdir(parents=True)
    for name, content in {"bands.qsub": SCRIPT, **(files or {})}.items():
        path = folder / name
        path.write_bytes(content) if isinstance(content, bytes) else path.write_text(content)
    data = server.config_data()
    data["paths"]["local_root"] = str(tmp_path / "local")
    config = parse_config(data)
    store = open_store(tmp_path / "local")
    when = time.time() if epoch is None else epoch
    run = add_run(store, "1", "teste", str(folder), epoch=when, account=config.cluster.account)
    return config, run, folder


def test_a_failed_step_is_a_failure_with_its_line(ssh_server, tmp_path):
    log = MACHINES + "Job failed: scf.out (status 1)\n"
    config, run, _folder = setup(ssh_server, tmp_path, {"teste.o1": log, "scf.out": STAMP})
    result = evaluate(config, run, None, NOW)
    assert result == Evaluation(
        "failed",
        "2026-11-25 19:08:34",
        "output",
        "job_failed",
        "Job failed: scf.out (status 1)",
        "teste.o1",
    )


def test_a_clean_log_and_a_stamped_output_is_done_with_its_date(ssh_server, tmp_path):
    config, run, _folder = setup(ssh_server, tmp_path, {"teste.o1": MACHINES, "scf.out": STAMP})
    result = evaluate(config, run, None, NOW)
    assert result == Evaluation("done", "2026-11-25 19:08:34", "output", None, None, "teste.o1")


def test_a_log_that_is_not_the_machines_is_a_failure(ssh_server, tmp_path):
    files = {"teste.o1": MACHINES + "MPI_ABORT was invoked\n"}
    config, run, _folder = setup(ssh_server, tmp_path, files)
    result = evaluate(config, run, None, NOW)
    assert isinstance(result, Evaluation) and (result.status, result.reason) == (
        "failed",
        "job_log",
    )


def test_a_crash_of_this_job_is_a_failure_an_old_one_is_not(ssh_server, tmp_path):
    files = {"teste.o1": MACHINES, "CRASH": "error\n"}
    config, run, folder = setup(ssh_server, tmp_path, files)
    result = evaluate(config, run, None, NOW)
    assert isinstance(result, Evaluation) and (result.status, result.reason) == ("failed", "crash")
    old = time.time() - 3600
    os.utime(folder / "CRASH", (old, old))
    result = evaluate(config, run, None, NOW)
    assert isinstance(result, Evaluation) and result.status == "done"
    assert (result.ended_at, result.ended_from) == (NOTICED, "noticed")


def test_no_log_or_no_folder_is_undefined(ssh_server, tmp_path):
    config, run, folder = setup(ssh_server, tmp_path, {"teste.o2": MACHINES})  # another job
    assert evaluate(config, run, None, NOW) == Evaluation(
        "undefined", NOTICED, "noticed", "no_job_log"
    )
    for path in folder.iterdir():
        path.unlink()
    folder.rmdir()
    assert evaluate(config, run, None, NOW) == Evaluation(
        "undefined", NOTICED, "noticed", "folder_missing"
    )


def test_an_output_over_1_mb_gives_no_date(ssh_server, tmp_path):
    big = STAMP.encode() + b"x" * 1_500_000 + STAMP.encode()
    config, run, _folder = setup(ssh_server, tmp_path, {"teste.o1": MACHINES, "scf.out": big})
    result = evaluate(config, run, None, NOW)
    assert result == Evaluation("done", NOTICED, "noticed", None, None, "teste.o1")


def test_a_log_over_1_mb_is_undefined(ssh_server, tmp_path):
    config, run, _folder = setup(ssh_server, tmp_path, {"teste.o1": MACHINES * 40_000})
    result = evaluate(config, run, None, NOW)
    assert result == Evaluation("undefined", NOTICED, "noticed", "job_log_unread", None, "teste.o1")


def test_an_update_writes_the_verdict_and_a_stopped_server_leaves_the_row(ssh_server, tmp_path):
    server, _remote = ssh_server
    config, run, _folder = setup(ssh_server, tmp_path, {"teste.o1": MACHINES, "scf.out": STAMP})
    store = open_store(tmp_path / "local")
    server.close()
    assert update_history(config, snapshot(EMPTY), None, NOW) == Updated(())
    assert store.get(run.id) == run  # untouched: the next answer tries again
    evaluated = evaluate(config, run, None, NOW)
    assert isinstance(evaluated, RemoteFailure) and not evaluated.answered


def test_an_update_writes_the_verdict_of_a_job_that_left(ssh_server, tmp_path):
    config, run, _folder = setup(ssh_server, tmp_path, {"teste.o1": MACHINES, "scf.out": STAMP})
    assert update_history(config, snapshot(EMPTY), None, NOW) == Updated((("1", "done"),))
    row = open_store(tmp_path / "local").get(run.id)
    assert row is not None and (row.status, row.ended_at, row.evaluated_log) == (
        "done",
        "2026-11-25 19:08:34",
        "teste.o1",
    )
    assert update_history(config, snapshot(EMPTY), None, NOW) == Updated(())  # never again


def test_refreshing_a_row_reads_the_latest_run_of_its_job(ssh_server, tmp_path, monkeypatch):
    """Spec 118 R6: a failed row whose folder later ran again by hand (job 5) follows that run; the
    row's job-ID stays."""
    files = {"teste.o1": MACHINES + "Job failed: scf.out (status 1)\n", "teste.o5": MACHINES}
    config, run, _folder = setup(ssh_server, tmp_path, files)
    monkeypatch.setattr(update_module, "fetch_jobs", lambda *_args: snapshot(EMPTY))
    store = open_store(tmp_path / "local")
    store.update(run.id, status="failed")
    row = refresh_run(config, run.id, None, NOW)
    assert row is not None and not isinstance(row, RemoteFailure | HistoryOff)
    assert (row.status, row.evaluated_log, row.job_id) == ("done", "teste.o5", "1")
