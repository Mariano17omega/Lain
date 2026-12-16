"""The "Histórico" page of the left panel (spec 119): the sidebar button, the list, a click that opens
the folder in the current mode, the menu ("Remover", "Atualizar status", "Detalhes…") and "Limpar
histórico". The cluster is the fakes of ``test_job_submit.py``; ``refresh_run`` and the question of
"Limpar" are swapped where ``ui/cluster/run_history.py`` imports them: no network."""

from dataclasses import replace
from pathlib import Path

import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from qe_studio import i18n
from qe_studio.core.remote.failure import RemoteFailure
from qe_studio.core.remote.history.store import (
    ACTIVE,
    CRASH,
    DONE,
    FAILED,
    FROM_OUTPUT,
    RUNNING,
    UNDEFINED,
    HistoryStore,
)
from qe_studio.ui.cluster import run_history
from qe_studio.ui.cluster.run_history import NO_QUEUE, NOTHING_TO_CLEAR
from qe_studio.ui.dialogs.run_details import fields
from qe_studio.ui.widgets.cluster.run_texts import reason_text, status_text
from run_history_helpers import add_run
from test_job_submit import BANDS, cluster, window  # noqa: F401 (fixtures)
from toast_helpers import clear_told, told

from action_helpers import toasts
from remote_helpers import REMOTE, FakeListing, entries, menu_spy, remote_window, turn_on

# Not the account of the window's cluster: the updates of the queue leave these rows alone.
OTHER = "outro@hpc.example"
REMOVE, REFRESH, DETAILS = "Remover do histórico", "Atualizar status", "Detalhes…"


def fill(root: Path) -> HistoryStore:
    """One row of each state, the oldest first: waiting, running, done, failed, undefined."""
    store = HistoryStore.open(root)
    add_run(store, "101", "Relax-a", f"{REMOTE}/01_relax", epoch=1.0, account=OTHER)
    running = add_run(store, "102", "Scf-b", f"{REMOTE}/02_scf", epoch=2.0, account=OTHER)
    store.update(running.id, status=RUNNING, started_at="2026-11-28 09:05:00", cores=32)
    done = add_run(store, "103", "Bands-c", BANDS, epoch=3.0, account=OTHER)
    store.update(done.id, status=DONE, ended_at="2026-11-29 10:00:00", ended_from=FROM_OUTPUT)
    failed = add_run(store, "104", "Pdos-d", f"{REMOTE}/04_pdos", epoch=4.0, account=OTHER)
    store.update(
        failed.id,
        status=FAILED,
        ended_at="2026-11-29 11:00:00",
        ended_from=FROM_OUTPUT,
        reason=CRASH,
        detail="CRASH",
        evaluated_log="Pdos-d.o104",
    )
    gone = add_run(store, "105", "Gone-e", f"{BANDS}/k8/deeper", epoch=5.0, account=OTHER)
    store.update(gone.id, status=UNDEFINED, reason="folder_missing")
    return store


@pytest.fixture
def history(qtbot, window):  # noqa: F811
    """The window with the rows of ``fill``, its history page in view and read."""
    qtbot.waitUntil(lambda: not window.run_history.busy)  # the answer of the start
    store = fill(window.config.paths.local_root)
    show(qtbot, window)
    return store


def show(qtbot, win) -> None:
    with qtbot.waitSignal(win.run_history.loaded, timeout=5000):
        win.run_history.show_panel()


STATE, NAME, FOLDER, DATE = range(4)  # what each line of a row says


def texts(win, what: int) -> list[str]:
    """One field of each row shown, in the list's order."""
    rows = win.run_history.panel.shown_rows()
    return [
        (status_text(row.run.status), row.run.job_name, row.folder, row.date)[what] for row in rows
    ]


def item_of(win, job_name: str):
    panel = win.run_history.panel
    (run,) = [run for run in panel.shown_runs() if run.job_name == job_name]
    return panel.item_of(run.id)


def click_row(win, job_name: str) -> None:
    listing = win.run_history.panel.list
    rect = listing.visualItemRect(item_of(win, job_name))
    QTest.mouseClick(listing.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())


def menu_on(qtbot, win, monkeypatch, names: list[str], choose: str | None = None):
    """Select the rows of ``names`` and open the menu (``choose`` triggered); its items."""
    panel = win.run_history.panel
    panel.list.clearSelection()
    for name in names:
        item_of(win, name).setSelected(True)
    menus = menu_spy(monkeypatch, choose=choose)
    win.run_history.show_menu(panel.selected_runs(), QPoint())
    return {text: (enabled, tip) for text, enabled, tip in menus[0]}


def message(win) -> str:
    return told(win)


def runs(win):
    return HistoryStore.open(win.config.paths.local_root).all()


def test_without_a_cluster_the_sidebar_has_no_history_button(main_window):
    assert main_window.activity.history is None


def test_the_history_button_shows_and_hides_its_page(qtbot, window):  # noqa: F811
    bar, layout = window.activity, window.panel_layout
    assert bar.history is not None and not bar.history.isHidden()
    assert layout.left_shown("tree") and bar.tree.isChecked() and not bar.history.isChecked()
    bar.history.click()
    assert layout.left_shown("history") and bar.history.isChecked() and not bar.tree.isChecked()
    bar.history.click()  # in view: hidden
    assert window.left.isHidden() and not bar.history.isChecked() and not bar.tree.isChecked()
    bar.history.click()
    bar.tree.click()  # "Árvore" with the history in view: the tree
    assert layout.left_shown("tree") and bar.tree.isChecked() and not bar.history.isChecked()
    bar.history.click()
    window.run_history.panel.back_button.click()  # "Voltar à árvore"
    assert layout.left_shown("tree") and bar.tree.isChecked() and not bar.history.isChecked()
    window.run_history.show_panel()  # the "Cluster" menu's "Histórico de execuções"
    assert layout.left_shown("history") and bar.history.isChecked()


def test_an_empty_history_shows_the_empty_state(qtbot, window):  # noqa: F811
    show(qtbot, window)
    panel = window.run_history.panel
    assert panel.stack.currentWidget() is panel.empty
    assert "Nenhuma simulação submetida pelo Lain ainda." in panel.empty.text.text()
    assert not panel.clear_button.isEnabled()
    assert not (window.config.paths.local_root / "Metadados").exists()  # reading makes nothing


def test_the_list_is_newest_first_with_translated_states(qtbot, window, history):  # noqa: F811
    assert texts(window, 1) == ["Gone-e", "Pdos-d", "Bands-c", "Scf-b", "Relax-a"]
    assert texts(window, 0) == [
        "Indefinido",
        "Falha",
        "Concluída",
        "Executando",
        "Esperando na fila",
    ]
    assert texts(window, 2) == ["03_bands/k8/deeper", "04_pdos", "03_bands", "02_scf", "01_relax"]
    # the latest of end, start and submission, DD/MM HH:MM
    assert texts(window, 3)[1:4] == ["29/11 11:00", "29/11 10:00", "28/11 09:05"]
    item = item_of(window, "Scf-b")
    assert "102" in item.toolTip() and "32" in item.toolTip()
    assert item.toolTip().startswith(f"{REMOTE}/02_scf")
    i18n.install("en")  # the conftest puts Portuguese back
    show(qtbot, window)
    assert texts(window, 0) == ["Undefined", "Failed", "Done", "Running", "Waiting in the queue"]


def test_a_new_reading_keeps_the_selection(qtbot, window, history):  # noqa: F811
    item_of(window, "Bands-c").setSelected(True)
    with qtbot.waitSignal(window.run_history.loaded, timeout=5000):
        window.run_history.changed.emit()
    assert [run.job_name for run in window.run_history.panel.selected_runs()] == ["Bands-c"]


def test_a_click_opens_the_local_folder_or_its_parent(qtbot, window, history):  # noqa: F811
    root = window.config.paths.local_root
    click_row(window, "Bands-c")
    qtbot.waitUntil(lambda: window.current_folder() == root / "03_bands")
    click_row(window, "Gone-e")  # 03_bands/k8/deeper was deleted
    qtbot.waitUntil(lambda: "não existe mais" in message(window))
    assert window.current_folder() == root / "03_bands"
    assert message(window) == "A pasta 03_bands/k8/deeper não existe mais: aberta 03_bands."
    assert window.remote.active is False  # nobody switched mode


def test_a_click_in_the_cluster_mode_opens_the_remote_folder(
    qtbot,
    window,  # noqa: F811
    history,
    monkeypatch,
):
    turn_on(qtbot, window)
    remote = window.remote
    opened = []
    real = remote.open

    def spy(remote_dir, walk_up=False):
        opened.append((remote_dir, walk_up))
        real(remote_dir, walk_up)

    monkeypatch.setattr(remote, "open", spy)
    with qtbot.waitSignal(remote.listed, check_params_cb=lambda d, _r: d == BANDS):
        click_row(window, "Bands-c")
    assert opened == [(BANDS, True)] and remote.current == BANDS
    opened.clear()
    click_row(window, "Gone-e")  # not on the cluster: up to 03_bands
    qtbot.waitUntil(lambda: "não existe mais" in message(window))
    assert opened[0] == (f"{BANDS}/k8/deeper", True)
    assert remote.current == BANDS and remote.active


def test_a_folder_outside_the_selected_project_is_explained(qtbot, window, history):  # noqa: F811
    root = window.config.paths.local_root
    window.project.switch("01_relax")
    show(qtbot, window)
    click_row(window, "Bands-c")
    expected = (
        "A pasta 03_bands está fora do projeto 01_relax: selecione-o ou “Todos” para abri-la."
    )
    assert message(window) == expected
    qtbot.wait(50)
    assert window.current_folder() == root / "01_relax" and window.project.project == "01_relax"
    window.browse.folders[f"{REMOTE}/01_relax"] = entries()
    turn_on(qtbot, window, f"{REMOTE}/01_relax")
    clear_told(window)
    click_row(window, "Bands-c")
    assert message(window) == expected and window.remote.current == f"{REMOTE}/01_relax"


def test_remove_deletes_only_the_records(qtbot, window, history, monkeypatch, tmp_path):  # noqa: F811
    def files():
        found = sorted(p for p in tmp_path.rglob("*") if "Metadados" not in p.parts)
        return [(p, p.stat().st_size if p.is_file() else None) for p in found]

    before = files()
    with qtbot.waitSignal(window.run_history.loaded, timeout=5000):
        menu_on(qtbot, window, monkeypatch, ["Bands-c", "Pdos-d"], choose=REMOVE)
    assert texts(window, 1) == ["Gone-e", "Scf-b", "Relax-a"]
    assert [run.job_name for run in runs(window)] == ["Gone-e", "Scf-b", "Relax-a"]
    assert message(window) == "2 registros removidos do histórico."
    assert files() == before


def test_refresh_status_calls_refresh_run_for_each_row(qtbot, window, history, monkeypatch):  # noqa: F811
    calls = []

    def fake(config, run_id, password):
        calls.append(run_id)
        store = HistoryStore.open(config.paths.local_root)
        store.update(run_id, status=DONE, ended_at="2026-11-29 12:00:00")
        return store.get(run_id)

    monkeypatch.setattr(run_history, "refresh_run", fake)
    items = menu_on(qtbot, window, monkeypatch, ["Scf-b", "Relax-a"])
    assert items[REFRESH][0] and DETAILS not in items  # "Detalhes…" of one row only
    with qtbot.waitSignals([window.run_history.refreshed] * 2, timeout=5000):
        menu_on(qtbot, window, monkeypatch, ["Scf-b", "Relax-a"], choose=REFRESH)
    qtbot.waitUntil(lambda: not window.run_history.busy)
    ids = {run.job_name: run.id for run in runs(window)}
    assert calls == [ids["Scf-b"], ids["Relax-a"]]
    assert message(window) == "Estado de Relax-a: Concluída."
    qtbot.waitUntil(lambda: texts(window, 0)[3:] == ["Concluída", "Concluída"])


def test_a_failed_refresh_is_a_toast_and_the_row_stays(qtbot, window, history, monkeypatch):  # noqa: F811
    calls = []

    def fake(config, run_id, password):
        calls.append(run_id)
        return RemoteFailure("sem rede", connection=True)

    monkeypatch.setattr(run_history, "refresh_run", fake)
    with qtbot.waitSignal(window.run_history.refreshed, timeout=5000):
        menu_on(qtbot, window, monkeypatch, ["Scf-b", "Relax-a"], choose=REFRESH)
    qtbot.waitUntil(lambda: not window.run_history.busy)
    assert len(calls) == 1  # the cluster was not reached: the other row is not tried
    assert ("sem rede", "warning") in toasts(window)
    assert texts(window, 0)[3:] == ["Executando", "Esperando na fila"]


def test_refresh_needs_the_jobs_command(qtbot, window_factory, demo_project, monkeypatch, cluster):  # noqa: F811
    win = remote_window(window_factory, demo_project, monkeypatch, FakeListing(), jobs_command="")
    fill(win.config.paths.local_root)
    show(qtbot, win)
    items = menu_on(qtbot, win, monkeypatch, ["Bands-c"])
    assert items[REFRESH] == (False, NO_QUEUE)


def test_details_show_every_field(qtbot, window, history, monkeypatch):  # noqa: F811
    items = menu_on(qtbot, window, monkeypatch, ["Pdos-d", "Bands-c"])
    assert DETAILS not in items  # one row only
    menu_on(qtbot, window, monkeypatch, ["Pdos-d"], choose=DETAILS)
    dialog = window.run_history._dialog
    assert dialog is not None and dialog.isVisible()
    lines = dialog.text().splitlines()
    assert lines == [
        "Estado: Falha",
        "Job: Pdos-d",
        "ID do job: 104",
        f"Conta: {OTHER}",
        "Núcleos: não informado",
        f"Pasta no cluster: {REMOTE}/04_pdos",
        "Script: bands.qsub",
        "Envio: 2026-10-24 08:59:00 (pelo Lain)",
        "Início: —",
        "Falha: 2026-11-29 11:00:00 (das saídas)",
        "Motivo: arquivo CRASH",
        "Log avaliado: Pdos-d.o104",
        f"Última atualização: {lines[-1].split(': ', 1)[1]}",
    ]
    dialog.copy()
    assert QApplication.clipboard().text() == dialog.text()
    assert window.run_history.close_dialog() and window.run_history._dialog is None


def test_details_translate_every_reason(window, history):  # noqa: F811
    (gone,) = [run for run in runs(window) if run.job_name == "Gone-e"]
    assert reason_text(gone) == "pasta não encontrada no cluster"
    cases = {
        ("job_failed", "Job failed: scf.out (status 1)"): "Job failed: scf.out (status 1)",
        ("job_log", "Gone-e.o105"): "o log do job não lista só as máquinas",
        ("no_job_log", None): "o job não deixou Gone-e.o105",
        ("job_log_unread", "Gone-e.o105"): "o log do job passa de 1 MB",
    }
    for (reason, detail), text in cases.items():
        assert reason_text(replace(gone, reason=reason, detail=detail)) == text
    i18n.install("en")  # the conftest puts Portuguese back
    assert reason_text(gone) == "folder not found on the cluster"
    assert reason_text(replace(gone, reason="no_job_log")) == "the job left no Gone-e.o105"
    details = dict(fields(replace(gone, status="failed", ended_at="x", ended_from="noticed")))
    assert details["Status"] == "Failed" and details["Failed"] == "x (when Lain noticed)"
    assert details["Submitted"] == "2026-10-24 08:59:00 (by Lain)"


def test_clear_keeps_the_active_runs(qtbot, window, history, monkeypatch):  # noqa: F811
    asked = []

    def ask(_parent, finished, active):
        asked.append((finished, active))
        return True

    monkeypatch.setattr(run_history, "ask_clear_history", ask)
    panel = window.run_history.panel
    assert panel.clear_button.isEnabled()
    with qtbot.waitSignal(window.run_history.loaded, timeout=5000):
        panel.clear_button.click()
    assert asked == [(3, 2)]
    assert {run.status for run in runs(window)} == set(ACTIVE)
    assert texts(window, 1) == ["Scf-b", "Relax-a"]
    assert not panel.clear_button.isEnabled() and panel.clear_button.toolTip() == NOTHING_TO_CLEAR
    asked.clear()
    panel.clear_button.click()  # disabled: nothing asked
    assert asked == []


def test_a_declined_clear_changes_nothing(qtbot, window, history, monkeypatch):  # noqa: F811
    monkeypatch.setattr(run_history, "ask_clear_history", lambda *_args: False)
    window.run_history.ask_clear()
    qtbot.wait(100)
    assert len(runs(window)) == 5
