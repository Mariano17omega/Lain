"""The queue popup and the run history (spec 120): the name of a job Lain submitted opens its
folder, and a running one has a stop button that starts the usual "Cancelar simulação…". The rows are
written to the window's real history; the fakes of ``test_job_cancel_ui.py`` stand in for the
cluster, and the evaluation of a job that left the queue is swapped: no network."""

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest

from qe_studio.core.remote.failure import RemoteFailure
from qe_studio.core.remote.history import update as update_module
from qe_studio.core.remote.history.store import HistoryStore
from qe_studio.ui.cluster.job_actions import WAIT
from qe_studio.ui.cluster.job_cancel import CANCEL as CANCEL_ITEM
from qe_studio.ui.cluster.job_cancel import NO_DELETE
from qe_studio.ui.widgets.cluster.jobs_popup import CANCEL, RUN_ROLE, STOP_BY_FOLDER, UNKNOWN
from run_history_helpers import add_run
from test_job_cancel_ui import BANDS, FOLDER, cluster, open_popup, window  # noqa: F401 (fixtures)

from action_helpers import toasts
from remote_helpers import REMOTE, FakeListing, menu_spy, remote_window

FOLDER_TIP = "Clique para abrir a pasta: 03_bands"
STOP_TIP = "Parar o job 24000: arquivo de parada do pw.x na pasta 03_bands"


def no_evaluation(monkeypatch):
    """A job that left the queue is never evaluated over ssh here."""
    failure = RemoteFailure("not in these tests", local=True)
    monkeypatch.setattr(update_module, "evaluate", lambda *_args, **_kwargs: failure)


def know(qtbot, win, *jobs: tuple[str, str], remote_dir: str = BANDS):
    """Rows of the history for ``jobs`` (job-ID, name), as submissions write them, then read again
    into the popup's memory."""
    store = HistoryStore.open(win.config.paths.local_root)
    account = win.config.cluster.account
    runs = [add_run(store, job_id, name, remote_dir, account=account) for job_id, name in jobs]
    history = win.run_history
    history._read_active()
    qtbot.waitUntil(lambda: {r.id for r in runs} <= {r.id for r in history._active}, timeout=5000)
    return runs


def rows(popup):
    """(running, waiting): the job rows of each section."""
    tree = popup.tree
    sections = [tree.topLevelItem(i) for i in range(2)]
    return [[s.child(i) for i in range(s.childCount())] for s in sections if s is not None]


def click_row(popup, row, column=1):
    tree = popup.tree
    rect = tree.visualItemRect(row)
    point = QPoint(tree.columnViewportPosition(column) + 4, rect.center().y())
    QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=point)


def opened_folders(monkeypatch, win):
    opened = []
    monkeypatch.setattr(win.run_history.opener, "open", opened.append)
    return opened


def test_a_known_job_name_opens_its_folder(qtbot, window, monkeypatch):  # noqa: F811
    no_evaluation(monkeypatch)
    (run,) = know(qtbot, window, ("24000", "Bands-kao-b"))
    opened = opened_folders(monkeypatch, window)
    popup = open_popup(qtbot, window)
    mine = rows(popup)[0][3]
    assert mine.data(0, RUN_ROLE).id == run.id
    assert mine.toolTip(0).endswith("\n" + FOLDER_TIP)
    popup.tree.itemClicked.emit(mine, CANCEL)  # the button's column: nothing
    assert opened == [] and popup.isVisible()
    click_row(popup, mine)
    assert [found.id for found in opened] == [run.id]
    assert not popup.isVisible()


def test_an_unknown_job_says_its_folder_is_unknown(qtbot, window, monkeypatch):  # noqa: F811
    opened = opened_folders(monkeypatch, window)
    popup = open_popup(qtbot, window)
    running, waiting = rows(popup)
    queued = waiting[2]  # 25000, of the user
    assert queued.toolTip(0).endswith("\n" + UNKNOWN) and queued.data(0, RUN_ROLE) is None
    click_row(popup, queued)
    assert opened == [] and popup.isVisible()
    assert running[3].toolTip(0).endswith(f"\n{UNKNOWN}\n{STOP_BY_FOLDER}")


def test_a_running_job_with_a_known_folder_has_a_stop_button(qtbot, window, monkeypatch):  # noqa: F811
    no_evaluation(monkeypatch)
    know(qtbot, window, ("24000", "Bands-kao-b"))
    asked = []
    monkeypatch.setattr(window.job_cancel, "start_stop", asked.append)
    popup = open_popup(qtbot, window)
    (button,) = popup.stop_buttons
    assert popup.tree.itemWidget(rows(popup)[0][3], CANCEL) is button
    assert button.toolTip() == STOP_TIP and button.isEnabled()
    button.click()
    assert asked == [BANDS]
    assert not popup.isVisible()  # closed before the checks and the dialog


def test_a_running_job_without_a_folder_has_no_button(qtbot, window, monkeypatch):  # noqa: F811
    no_evaluation(monkeypatch)
    know(qtbot, window, ("25000", "Bands-kao-b"))  # only the waiting one is known
    popup = open_popup(qtbot, window)
    running, waiting = rows(popup)
    assert popup.stop_buttons == []
    assert popup.tree.itemWidget(running[3], CANCEL) is None
    assert STOP_BY_FOLDER in running[3].toolTip(0)
    assert waiting[2].toolTip(0).endswith(FOLDER_TIP)  # its name opens its folder


def test_other_users_jobs_never_have_buttons(qtbot, window, monkeypatch):  # noqa: F811
    no_evaluation(monkeypatch)
    know(qtbot, window, ("24000", "Bands-kao-b"), ("25000", "Bands-kao-b"))
    opened = opened_folders(monkeypatch, window)
    popup = open_popup(qtbot, window)
    running, waiting = rows(popup)
    others = running[:3] + waiting[:2]
    assert all(popup.tree.itemWidget(row, CANCEL) is None for row in others)
    assert all(row.data(0, RUN_ROLE) is None for row in others)
    assert running[0].toolTip(0) == "job-ID 23538 · physica.q · 10/15/2026 17:53:02"
    click_row(popup, running[0])
    assert opened == [] and popup.isVisible()


def test_the_waiting_buttons_do_not_change(qtbot, window, monkeypatch, cluster):  # noqa: F811
    no_evaluation(monkeypatch)
    know(qtbot, window, ("24000", "Bands-kao-b"), ("25000", "Bands-kao-b"))
    popup = open_popup(qtbot, window)
    asked = []
    popup.cancel_requested.connect(asked.append)
    first = popup.cancel_buttons[0]
    assert [button.job.job_id for button in popup.cancel_buttons] == ["25000", "25001"]
    assert first.toolTip() == "Cancelar o job 25000 (qdel)" and first.isEnabled()
    assert popup.tree.itemWidget(rows(popup)[1][2], CANCEL) is first
    cluster.asked.answer = False
    with qtbot.waitSignal(window.job_cancel.done, timeout=5000):
        first.click()
    assert asked == [first.job]  # qdel is given the Job, never the run
    assert [shown.line for shown in cluster.asked.shown] == ["qdel 25000"]


def test_without_qdel_the_stop_button_stays_on(
    qtbot,
    window_factory,
    demo_project,
    monkeypatch,
    cluster,  # noqa: F811
):
    no_evaluation(monkeypatch)
    win = remote_window(window_factory, demo_project, monkeypatch, FakeListing(), delete_command="")
    qtbot.waitUntil(lambda: win.jobs.result is not None, timeout=5000)
    know(qtbot, win, ("24000", "Bands-kao-b"))
    popup = open_popup(qtbot, win)
    assert {b.toolTip() for b in popup.cancel_buttons} == {NO_DELETE}
    (button,) = popup.stop_buttons
    assert button.isEnabled() and button.toolTip() == STOP_TIP


def test_a_folder_outside_the_root_disables_the_button(qtbot, window, monkeypatch):  # noqa: F811
    no_evaluation(monkeypatch)
    know(qtbot, window, ("24000", "Bands-kao-b"), remote_dir="/elsewhere/Bands")
    (button,) = open_popup(qtbot, window).stop_buttons
    assert not button.isEnabled()
    assert button.toolTip() == f"A pasta /elsewhere/Bands não está em paths.remote_root ({REMOTE})."


def test_a_click_during_an_action_says_so_and_starts_nothing(qtbot, window, monkeypatch, cluster):  # noqa: F811
    no_evaluation(monkeypatch)
    know(qtbot, window, ("24000", "Bands-kao-b"))
    cluster.asked.answer = False  # the folder's own dialog, at the end
    popup = open_popup(qtbot, window)
    (button,) = popup.stop_buttons
    assert button.isEnabled()  # drawn before the action
    cluster.folders.hold()
    try:
        menu_spy(monkeypatch, choose=CANCEL_ITEM)
        window.remote.show_menu([FOLDER], QPoint())
        qtbot.waitUntil(lambda: cluster.folders.calls != [])
        asked = []
        monkeypatch.setattr(window.job_cancel, "start_stop", asked.append)
        button.click()
        assert (WAIT, "warning") in toasts(window)
        assert asked == [] and not popup.isVisible()
    finally:
        with qtbot.waitSignal(window.job_cancel.done, timeout=5000):
            cluster.folders.release()


def test_an_open_popup_follows_the_history(qtbot, window, monkeypatch):  # noqa: F811
    no_evaluation(monkeypatch)
    popup = open_popup(qtbot, window)
    assert popup.stop_buttons == []
    know(qtbot, window, ("24000", "Bands-kao-b"))  # a submission read after the popup opened
    qtbot.waitUntil(lambda: len(popup.stop_buttons) == 1, timeout=2000)
    assert popup.isVisible()
