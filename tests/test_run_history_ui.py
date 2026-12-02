"""The run history in the window (spec 118 R3, R4.2, R7, R8.5): a submission writes its row, every
answer of the queue updates it, a job that left the queue is evaluated once, and closing stops the
pool. The fakes of ``test_job_submit.py`` (listings, queue, ``qsub``); the evaluation is swapped
where ``core/remote/history/update.py`` imports it: no network."""

from qe_studio.core.remote.failure import RemoteFailure
from qe_studio.core.remote.history import update as update_module
from qe_studio.core.remote.history.evaluate import Evaluation
from qe_studio.core.remote.history.store import HistoryStore
from qe_studio.core.remote.submit import Submitted
from qe_studio.ui.cluster.run_history import RunHistoryController
from test_job_submit import cluster, submit_item, window  # noqa: F401 (fixtures)

from action_helpers import toasts
from jobs_helpers import EMPTY, QSTATUS_ALL, snapshot

RUNNING = QSTATUS_ALL.replace(
    "\nWaiting jobs:",
    "  24123 32 Bands-kao-b               usuario    11/29/2026 09:00:00 physica.q\n\nWaiting jobs:",
)


class FakeEvaluate:
    def __init__(self):
        self.runs: list[str] = []

    def __call__(self, _config, run, _password, _now, latest=False):
        self.runs.append(run.job_id)
        return Evaluation("done", "2026-11-29 10:00:00", "output", None, None, "Bands-kao-b.o24123")


def rows(win):
    return HistoryStore.open(win.config.paths.local_root).all()


def test_a_submission_is_followed_through_the_queue(qtbot, window, monkeypatch, cluster):  # noqa: F811
    evaluate = FakeEvaluate()
    monkeypatch.setattr(update_module, "evaluate", evaluate)
    cluster.queue.result = snapshot(RUNNING)
    with qtbot.waitSignal(window.run_history.changed, timeout=5000):
        assert submit_item(qtbot, window, monkeypatch) == Submitted("24123", "Bands-kao-b")
    (row,) = rows(window)
    assert (row.status, row.cores, row.started_at) == ("running", 32, "2026-11-29 09:00:00")
    assert (row.job_name, row.script, row.submitted_from) == ("Bands-kao-b", "bands.qsub", "lain")

    cluster.queue.result = snapshot(EMPTY)
    with qtbot.waitSignal(window.run_history.changed, timeout=5000):
        window.jobs.refresh()
    assert evaluate.runs == ["24123"]
    (row,) = rows(window)
    assert (row.status, row.ended_at, row.ended_from) == ("done", "2026-11-29 10:00:00", "output")

    queries = len(cluster.queue.calls)
    window.jobs.refresh()
    qtbot.waitUntil(lambda: len(cluster.queue.calls) > queries)
    qtbot.waitUntil(lambda: not window.run_history.busy)
    assert evaluate.runs == ["24123"]  # a finished row is never evaluated again


def test_a_failed_queue_changes_nothing(qtbot, window, monkeypatch, cluster):  # noqa: F811
    calls = []
    monkeypatch.setattr(
        "qe_studio.ui.cluster.run_history.update_history", lambda *args: calls.append(args)
    )
    qtbot.waitUntil(lambda: not window.run_history.busy)  # the answer of the start
    calls.clear()
    window.jobs.fetched.emit(RemoteFailure("sem rede", connection=True))
    assert calls == [] and not window.run_history.busy


def test_a_history_that_cannot_be_opened_warns_once(qtbot, window, monkeypatch, cluster):  # noqa: F811
    root = window.config.paths.local_root
    (root / "Metadados").write_text("not a folder")
    cluster.queue.result = snapshot(RUNNING)
    assert submit_item(qtbot, window, monkeypatch) == Submitted(
        "24123", "Bands-kao-b", history_error=submit_error(root)
    )
    text = "O histórico de execuções não pôde ser gravado"
    assert any(text in message for message, level in toasts(window) if level == "warning")


def submit_error(root):
    try:
        HistoryStore.open(root)
    except Exception as exc:  # the same reason the submission met
        return str(exc)
    raise AssertionError("the history opened")


def test_closing_cancels_the_pool(qtbot, window, monkeypatch, cluster):  # noqa: F811
    cancelled = []
    real = RunHistoryController.cancel

    def cancel(self):
        cancelled.append(self)
        real(self)

    monkeypatch.setattr(RunHistoryController, "cancel", cancel)
    window.close()
    assert cancelled == [window.run_history]
    window.run_history.on_fetched(snapshot(EMPTY))
    assert not window.run_history.busy  # nothing starts once closing
