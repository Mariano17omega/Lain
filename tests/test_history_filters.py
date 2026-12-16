"""The history as the redesign draws it (spec 137 R2, R3): chips by state with their counts, the chosen
one remembered, and a failure's third line with its reason and the "Abrir" link to the local copy of
the file that judged it. The cluster is the fakes of ``test_job_submit.py``: no network."""

from dataclasses import replace

import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtTest import QTest

from qe_studio import i18n
from qe_studio.core.config import parse_config
from qe_studio.core.remote.history.folders import failure_log
from qe_studio.core.remote.history.store import (
    CRASH,
    DONE,
    FAILED,
    FROM_OUTPUT,
    RUNNING,
    HistoryStore,
)
from qe_studio.ui.cluster import run_history
from qe_studio.ui.cluster.run_history import FILTER_KEY
from qe_studio.ui.widgets.cluster.history_rows import row_geometry
from qe_studio.ui.widgets.cluster.run_texts import badge_text
from run_history_helpers import a_run, add_run
from test_job_submit import cluster, window  # noqa: F401 (fixtures)
from test_run_history_panel import OTHER, show

from remote_helpers import REMOTE, FakeListing, menu_spy, remote_window

CRASH_TEXT = "arquivo CRASH"
LOG = "Pdos-f.o106"
OPEN = f"Abrir {LOG}"


def fill(root) -> HistoryStore:
    """1 running, 1 waiting, 3 done and 1 failed by a CRASH, judged by ``LOG``."""
    store = HistoryStore.open(root)
    add_run(store, "101", "Wait-a", f"{REMOTE}/01_relax", epoch=1.0, account=OTHER)
    running = add_run(store, "102", "Run-b", f"{REMOTE}/02_scf", epoch=2.0, account=OTHER)
    store.update(running.id, status=RUNNING, started_at="2026-11-28 09:05:00")
    for number, name in ((103, "Done-c"), (104, "Done-d"), (105, "Done-e")):
        done = add_run(store, str(number), name, f"{REMOTE}/03_bands", epoch=number, account=OTHER)
        store.update(done.id, status=DONE, ended_at="2026-11-29 10:00:00")
    failed = add_run(store, "106", "Pdos-f", f"{REMOTE}/04_pdos", epoch=106.0, account=OTHER)
    store.update(
        failed.id,
        status=FAILED,
        ended_at="2026-11-29 11:00:00",
        ended_from=FROM_OUTPUT,
        reason=CRASH,
        detail="CRASH",
        evaluated_log=LOG,
    )
    return store


def read(qtbot, win, local_copy: bool = True) -> None:
    """``fill`` in the window's root (with the local copy of ``LOG``), its page shown and read."""
    qtbot.waitUntil(lambda: not win.run_history.busy)  # the answer of the start
    root = win.config.paths.local_root
    if local_copy:
        (root / "04_pdos").mkdir(exist_ok=True)
        (root / "04_pdos" / LOG).write_text("job log\n")
    fill(root)
    show(qtbot, win)


@pytest.fixture
def history(qtbot, window):  # noqa: F811
    read(qtbot, window)
    return window.run_history.panel


def failed_row(panel):
    (row,) = [row for row in panel.rows() if row.run.status == FAILED]
    return row


def names(panel) -> list[str]:
    return [run.job_name for run in panel.shown_runs()]


# -- the chips (R2) -------------------------------------------------------------------------------
def test_the_chips_count_each_state(window, history):  # noqa: F811
    filters = history.filters
    shown = {key: chip.text() for key, chip in filters.chips.items() if filters.visible(key)}
    assert shown == {
        "all": "Todos  6",
        "running": "Executando  1",
        "waiting": "Na fila  1",
        "done": "Concluídas  3",
        "failed": "Falhas  1",
    }
    assert filters.chips["undefined"].isHidden()  # "Indefinido" only when some run is
    assert history.current_filter() == "all" and len(names(history)) == 6
    filters.chips["failed"].click()
    assert names(history) == ["Pdos-f"]
    assert window.settings.value(FILTER_KEY) == "failed"
    filters.chips["done"].click()
    assert names(history) == ["Done-e", "Done-d", "Done-c"]


def test_the_chip_is_remembered(qtbot, window, history, window_factory, demo_project, monkeypatch):  # noqa: F811
    history.filters.chips["failed"].click()
    window.close()
    again = remote_window(window_factory, demo_project, monkeypatch, FakeListing())
    show(qtbot, again)
    panel = again.run_history.panel
    assert panel.current_filter() == "failed" and panel.filters.chips["failed"].isChecked()
    assert names(panel) == ["Pdos-f"]


def test_a_chip_with_no_run_shows_why_the_list_is_empty(window, history):  # noqa: F811
    history.set_filter("undefined")  # remembered, but not offered: every run
    assert history.current_filter() == "all" and len(names(history)) == 6
    history.set_runs([row for row in history.rows() if row.run.status != FAILED])
    history.filters.chips["failed"].click()  # "Falhas 0"
    assert names(history) == [] and history.stack.currentWidget() is history.empty
    assert history.empty.text.text() == "Nenhuma execução com este estado."


def test_the_chips_and_the_seals_in_english(qtbot, window, history):  # noqa: F811
    i18n.install("en")  # the conftest puts Portuguese back
    show(qtbot, window)
    panel = window.run_history.panel
    shown = [chip.text() for key, chip in panel.filters.chips.items() if panel.filters.visible(key)]
    assert shown == ["All  6", "Running  1", "Queued  1", "Done  3", "Failed  1"]
    assert {badge_text(run.status) for run in panel.runs()} == {
        "Running",
        "Queued",
        "Done",
        "Failed",
    }
    assert failed_row(panel).reason == "CRASH file"
    assert failed_row(panel).link_text == f"Open {LOG}"


def test_clear_counts_every_run_whatever_the_chip(window, history, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(
        run_history, "ask_clear_history", lambda _p, f, a: asked.append((f, a)) or False
    )
    history.filters.chips["running"].click()
    window.run_history.ask_clear()
    assert asked == [(4, 2)]


# -- the rows (R3) --------------------------------------------------------------------------------
def test_a_failure_says_its_reason_in_red(window, history):  # noqa: F811
    row = failed_row(history)
    assert row.failed and row.reason == CRASH_TEXT and row.link_text == OPEN
    assert not any(other.failed for other in history.rows() if other is not row)
    window.show()
    listing = history.list
    item = history.item_of(row.run.id)
    reason = row_geometry(listing.visualItemRect(item), row).reason
    assert reason is not None
    image = listing.viewport().grab().toImage()
    ratio = listing.viewport().devicePixelRatioF()
    error = QColor(window.theme.color("error")).getRgb()[:3]

    def red(x: int, y: int) -> bool:
        color = image.pixelColor(int(x * ratio), int(y * ratio)).getRgb()[:3]
        return all(abs(a - b) < 40 for a, b in zip(color, error, strict=True))

    pixels = [
        (x, y)
        for x in range(reason.left(), reason.right())
        for y in range(reason.top(), reason.bottom())
    ]
    assert any(red(x, y) for x, y in pixels)
    done = history.item_of(next(r.run.id for r in history.rows() if r.run.status == DONE))
    assert listing.visualItemRect(item).height() > listing.visualItemRect(done).height()


def test_the_link_opens_the_file_not_the_folder(window, history, monkeypatch):  # noqa: F811
    controller = window.run_history
    files, folders = [], []
    monkeypatch.setattr(controller, "open_file", files.append)
    monkeypatch.setattr(controller.opener, "open", folders.append)
    row = failed_row(history)
    item = history.item_of(row.run.id)
    rect = history.list.link_rect(item)
    assert rect is not None
    viewport = history.list.viewport()
    QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=rect.center())
    local = window.config.paths.local_root / "04_pdos" / LOG
    assert files == [local] and folders == [] and not item.isSelected()
    corner = history.list.visualItemRect(item).topLeft() + QPoint(4, 4)
    QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=corner)  # the rest of the row
    assert [run.id for run in folders] == [row.run.id]
    menus = menu_spy(monkeypatch, choose=OPEN)  # the link from the keyboard: the menu
    controller.show_menu([row.run], QPoint())
    assert OPEN in [text for text, _enabled, _tip in menus[0]]
    assert files == [local, local]


def test_without_a_local_copy_there_is_no_link(qtbot, window, monkeypatch):  # noqa: F811
    read(qtbot, window, local_copy=False)
    panel = window.run_history.panel
    row = failed_row(panel)
    assert row.reason == CRASH_TEXT and row.log is None and row.link_text == ""
    assert panel.list.link_rect(panel.item_of(row.run.id)) is None
    menus = menu_spy(monkeypatch)
    window.run_history.show_menu([row.run], QPoint())
    assert not any(text.startswith("Abrir") for text, _enabled, _tip in menus[0])


def test_failure_log_is_the_local_copy_of_the_judging_file(tmp_path):
    local = tmp_path / "local"
    (local / "04_pdos").mkdir(parents=True)
    (local / "04_pdos" / LOG).write_text("x")
    config = parse_config({"paths": {"local_root": str(local), "remote_root": REMOTE}})
    failed = replace(
        a_run(remote_dir=f"{REMOTE}/04_pdos", status=FAILED), evaluated_log=LOG, reason=CRASH
    )
    assert failure_log(config, failed) == local / "04_pdos" / LOG
    assert failure_log(config, replace(failed, status=DONE)) is None
    assert failure_log(config, replace(failed, evaluated_log="other.o1")) is None
    assert failure_log(config, replace(failed, evaluated_log=None)) is None
    assert failure_log(config, replace(failed, remote_dir="/elsewhere/04_pdos")) is None
    assert failure_log(config, replace(failed, evaluated_log=f"../04_pdos/{LOG}")) is None
