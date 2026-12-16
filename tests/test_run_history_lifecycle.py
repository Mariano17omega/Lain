"""What an answer of the queue changes in the run history (spec 118 R4.1, R8.3), and the run of a
job of the queue popup (spec 120 R1)."""

from dataclasses import replace

from qe_studio.core.remote.history.lifecycle import changes, run_for
from qe_studio.core.remote.history.store import DONE, RUNNING
from qe_studio.core.remote.history.update import active_runs
from run_history_helpers import ACCOUNT, a_run, add_run, open_store
from test_run_history_folders import config_for

from jobs_helpers import USER, snapshot, with_mine


def test_a_running_job_gets_its_start_and_cores(tmp_path):
    store = open_store(tmp_path)
    run = add_run(store, "24000", "Bands-kao-b")
    (change,) = changes([run], snapshot(with_mine("Bands-kao-b")), USER, ACCOUNT)
    assert not change.left
    assert change.fields == {"status": "running", "cores": 16, "started_at": "2026-10-24 09:00:00"}


def test_a_name_the_queue_cut_is_still_the_job(tmp_path):
    store = open_store(tmp_path)
    run = add_run(store, "24000", "Bands-kao-001-pdos-long")
    (change,) = changes([run], snapshot(with_mine("Bands-kao-001-p")), USER, ACCOUNT)
    assert change.fields["status"] == "running"


def test_a_waiting_job_takes_the_queue_s_submit_time_once(tmp_path):
    store = open_store(tmp_path)
    run = add_run(store, "25000", "Queued-0")
    answer = snapshot(with_mine(waiting=1))
    (change,) = changes([run], answer, USER, ACCOUNT)
    assert change.fields == {
        "cores": 16,
        "submitted_at": "2026-10-24 10:00:00",
        "submitted_from": "qstatus",
    }
    store.update(run.id, **change.fields)
    assert changes(store.all(), answer, USER, ACCOUNT) == []  # nothing new


def test_a_job_out_of_the_queue_left(tmp_path):
    store = open_store(tmp_path)
    run = add_run(store, "24000")
    (change,) = changes([run], snapshot(with_mine("Outro")), USER, ACCOUNT)
    assert change.left and change.fields == {}
    other_id = add_run(store, "24000", "Outro")  # same ID, another name: not this job
    assert changes([other_id], snapshot(with_mine("Bands")), USER, ACCOUNT)[0].left


def test_a_job_submitted_after_the_queue_was_asked_is_left_alone(tmp_path):
    store = open_store(tmp_path)
    run = add_run(store, "24000", epoch=100.0)
    asked_before = replace(snapshot(with_mine("Outro")), asked_at=99.0)
    assert changes([run], asked_before, USER, ACCOUNT) == []
    asked_after = replace(asked_before, asked_at=101.0)
    assert changes([run], asked_after, USER, ACCOUNT)[0].left
    # an answer that does have the job is used, whenever it was asked
    with_job = replace(snapshot(with_mine("Bands-kao-b")), asked_at=99.0)
    (change,) = changes([run], with_job, USER, ACCOUNT)
    assert not change.left and change.fields["status"] == RUNNING


def test_other_accounts_and_finished_rows_are_ignored(tmp_path):
    store = open_store(tmp_path)
    other = add_run(store, "24000", account="outro@hpc")
    done = add_run(store, "24001")
    store.update(done.id, status=DONE)
    finished = store.get(done.id)
    assert changes([other, finished], snapshot(), USER, ACCOUNT) == []


# -- the runs in the queue (spec 120 R1) -----------------------------------------------------------
def test_a_job_of_the_queue_finds_its_run_by_id_and_name():
    listing = snapshot(with_mine("Bands-kao-001-p", "Outro"))
    cut, other = listing.running[-2], listing.running[-1]
    run = a_run("24000", "Bands-kao-001-pdos-long")  # the queue cut its name
    assert run_for(cut, [run]) == run
    assert run_for(other, [run]) is None  # 24001
    assert run_for(cut, [a_run("24000", "Outro")]) is None  # same ID, another name


def test_the_active_runs_are_those_of_the_account_still_in_the_queue(tmp_path):
    config = config_for(tmp_path)
    assert active_runs(config) == []  # no history yet: its folder is not made
    assert not (tmp_path / "Metadados").exists()
    store = open_store(tmp_path)
    waiting = add_run(store, "25000", account=config.cluster.account)
    add_run(store, "24000", account="outro@hpc")
    done = add_run(store, "24001", account=config.cluster.account)
    store.update(done.id, status=DONE)
    assert active_runs(config) == [waiting]
