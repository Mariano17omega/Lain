"""The sync window of spec 17 (R2.3): one dialog from the listing to the progress, the plan
preview and how a pull ends (toast, or a message box over the window when it needs attention).
Real rsync, local remote folders: ``SyncCoordinator.run`` with a host-less ``Endpoint``."""

import shutil

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QDialog, QMessageBox, QWidget

from qe_studio.core.config import parse_config
from qe_studio.core.files.file_kinds import human_size
from qe_studio.core.sync.controller import SyncStatus
from qe_studio.core.sync.planner import LARGE_FILE_BYTES, Action, Decision, PlanItem, SyncPlan
from qe_studio.core.sync.preview import LARGE_TIP, format_mtime
from qe_studio.core.sync.push import PushController
from qe_studio.core.sync.request import Direction, sync_scope
from qe_studio.core.sync.rsync import Endpoint
from qe_studio.ui.cluster.sync_coordinator import SyncCoordinator
from qe_studio.ui.dialogs.sync_conflict import ConflictNotice
from qe_studio.ui.dialogs.sync_dialog import SyncDialog
from qe_studio.ui.dialogs.sync_pages import PreviewPage
from qe_studio.ui.theme.manager import ThemeManager

from sync_helpers import T0, write

MB = 1024**2
rsync = pytest.mark.skipif(shutil.which("rsync") is None, reason="rsync not installed")


@pytest.fixture
def boxes(monkeypatch):
    """Message boxes shown: (kind, parent, parent still visible)."""
    shown = []
    for kind in ("information", "warning", "critical"):
        monkeypatch.setattr(
            QMessageBox,
            kind,
            staticmethod(lambda p, *a, k=kind, **kw: shown.append((k, p, p.isVisible()))),
        )
    return shown


@pytest.fixture
def rig(qtbot, tmp_path):
    """(coordinator, remote, project): the project is ``tmp_path/proj``, the remote a folder."""
    project, remote = tmp_path / "proj", tmp_path / "cluster"
    project.mkdir()
    remote.mkdir()
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.show()
    config = parse_config({"paths": {"local_root": str(project)}})
    coordinator = SyncCoordinator(config, ThemeManager("dark"), parent, parent)
    return coordinator, remote, project


def start(qtbot, coordinator, folder, remote):
    coordinator.run(folder, Endpoint(str(remote)))
    dialog = coordinator.dialog
    assert dialog is not None
    return dialog


@rsync
def test_one_window_from_listing_to_progress(qtbot, rig, boxes):
    coordinator, remote, project = rig
    write(remote, "a.out", "a")
    write(remote, "sub/b.out", "b")
    notices = []
    coordinator.notice.connect(lambda *args: notices.append(args))
    dialog = start(qtbot, coordinator, project / "run", remote)
    assert dialog.current_page() is dialog.search
    assert dialog.scope_label.text() == "Baixar do cluster: run (e subpastas)"
    qtbot.waitUntil(lambda: dialog.current_page() is dialog.preview, timeout=15_000)
    assert coordinator.dialog is dialog
    assert dialog.parent().findChildren(QDialog) == [dialog]  # nothing opened beside it
    assert dialog.preview.summary.text() == "2 arquivos novos (2 B)"
    assert dialog.preview.large.isHidden()
    with qtbot.waitSignal(coordinator.finished, timeout=30_000) as blocker:
        dialog.download_button.click()
        assert dialog.current_page() is dialog.transfer
    assert blocker.args[0].status is SyncStatus.DONE
    assert boxes == []  # success is not modal
    assert not dialog.isVisible()
    assert [n[:2] for n in notices] == [("2 arquivos baixados.", "success")]
    assert (project / "run" / "sub" / "b.out").read_text() == "b"


@rsync
def test_escape_on_the_preview_cancels(qtbot, rig, boxes):
    coordinator, remote, project = rig
    write(remote, "a.out", "a")
    messages = []
    coordinator.message.connect(lambda text, level, _ms: messages.append((text, level)))
    dialog = start(qtbot, coordinator, project / "run", remote)
    qtbot.waitUntil(lambda: dialog.current_page() is dialog.preview, timeout=15_000)
    with qtbot.waitSignal(coordinator.finished, timeout=10_000) as blocker:
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert blocker.args[0].status is SyncStatus.CANCELLED
    assert not (project / "run").exists() and not dialog.isVisible()
    assert boxes == [] and messages == [("Sincronização cancelada.", "warning")]


@rsync
def test_a_failure_is_shown_over_the_sync_window(qtbot, rig, boxes):
    coordinator, remote, project = rig
    dialog = start(qtbot, coordinator, project, remote / "nope")
    with qtbot.waitSignal(coordinator.finished, timeout=30_000) as blocker:
        pass
    assert blocker.args[0].status is SyncStatus.FAILED
    assert [(kind, parent, visible) for kind, parent, visible in boxes] == [
        ("critical", dialog, True)
    ]
    assert not dialog.isVisible()  # closed after the box


def tree_preview(qtbot, plan):
    page = PreviewPage(ThemeManager("dark"))
    qtbot.addWidget(page)
    page.set_plan(plan)
    return page


def notice(qtbot) -> ConflictNotice:
    item = PlanItem("relax.out", Action.UPDATE, 2048, T0, T0 - 60, 1)
    widget = ConflictNotice(ThemeManager("dark"))
    qtbot.addWidget(widget)
    widget.show_item(item)
    widget.show()
    return widget


def test_the_conflict_buttons_take_the_decisions_of_the_old_dialog(qtbot):
    for button, decision in (
        ("keep_button", Decision.SKIP),
        ("overwrite_button", Decision.OVERWRITE),
        ("folder_button", Decision.OVERWRITE_FOLDER),
    ):
        widget = notice(qtbot)
        decided = []
        widget.decided.connect(decided.append)
        getattr(widget, button).click()
        getattr(widget, button).click()  # a double click decides once
        assert decided == [decision] and not widget.pending
    assert [b.text() for b in widget.buttons] == [
        "Manter o local",
        "Sobrescrever este",
        "Sobrescrever todos nesta pasta",
    ]


def test_no_conflict_button_answers_enter(qtbot):
    """Spec 138, assumed decision 1: no default button, none takes Enter on focus."""
    widget = notice(qtbot)
    assert not any(b.isDefault() or b.autoDefault() for b in widget.buttons)
    assert widget.focusPolicy() == Qt.FocusPolicy.StrongFocus


def test_the_conflict_says_both_dates_and_sizes(qtbot):
    widget = notice(qtbot)
    assert "relax.out" in widget.text.text() and "mudou aqui e no cluster." in widget.text.text()
    assert widget.cluster.text() == f"{format_mtime(T0)} · 2.0 KB"
    assert widget.local.text() == f"{format_mtime(T0 - 60)} · {human_size(1)}"


def steps(dialog) -> list[str]:
    return [label.text() for label in dialog.stepper.names]


@rsync
def test_the_steps_and_the_footer_follow_the_pages(qtbot, rig, boxes):
    coordinator, remote, project = rig
    write(remote, "a.out", "a")
    dialog = start(qtbot, coordinator, project / "run", remote)
    assert steps(dialog) == ["Listar", "Prévia", "Transferir"]
    assert dialog.stepper.current == 0 and dialog.note.text() == ""
    qtbot.waitUntil(lambda: dialog.current_page() is dialog.preview, timeout=15_000)
    assert dialog.stepper.current == 1
    assert dialog.note.text() == "Simulação (dry run) concluída: nada foi copiado ainda."
    with qtbot.waitSignal(coordinator.finished, timeout=30_000):
        dialog.download_button.click()
        assert dialog.stepper.current == 2 and dialog.note.text() == "Copiando…"


def test_a_push_ends_with_its_own_step(qtbot, rig):
    coordinator, _remote, project = rig
    scope = sync_scope(coordinator.config, project / "run", direction=Direction.PUSH)
    controller = PushController(coordinator.config)
    dialog = SyncDialog(ThemeManager("dark"), controller, scope)
    qtbot.addWidget(dialog)
    assert steps(dialog) == ["Listar", "Prévia", "Enviar"]
    controller.transfer_started.emit(1)
    assert dialog.stepper.current == 2 and dialog.note.text() == "Enviando…"


def conflicted(qtbot, rig, *names):
    """A pull of ``run`` whose ``names`` are older here than on the cluster, plus a new file, past
    "Baixar": the first conflict is open."""
    coordinator, remote, project = rig
    local = project / "run"
    for name in names:
        write(local, name, "local", T0)
        write(remote, name, "cluster", T0 + 3600)
    write(remote, "new.out", "new")
    dialog = start(qtbot, coordinator, local, remote)
    qtbot.waitUntil(lambda: dialog.current_page() is dialog.preview, timeout=15_000)
    dialog.download_button.click()
    assert dialog.conflict.pending
    return coordinator, dialog, local


@rsync
def test_a_conflict_is_decided_inside_the_window(qtbot, rig, boxes):
    coordinator, dialog, local = conflicted(qtbot, rig, "a.out")
    assert dialog.parent().findChildren(QDialog) == [dialog]  # no window of its own
    assert dialog.current_page() is dialog.preview and dialog.conflict.isVisible()
    assert dialog.conflict.item.path == "a.out"
    assert dialog.stepper.current == 1 and not dialog.download_button.isVisible()
    assert dialog.note.text() == "Simulação (dry run) concluída: nada foi copiado ainda."
    assert dialog.focusWidget() is dialog.conflict  # the window is not active offscreen
    QTest.keyClick(dialog, Qt.Key.Key_Return)  # Enter chooses nothing
    assert dialog.conflict.pending and coordinator.running
    with qtbot.waitSignal(coordinator.finished, timeout=30_000) as blocker:
        dialog.conflict.keep_button.click()
    report = blocker.args[0]
    assert report.status is SyncStatus.DONE and report.skipped == ["a.out"]
    assert (local / "a.out").read_text() == "local"
    assert (local / "a.out").stat().st_mtime == T0
    assert (local / "new.out").read_text() == "new"


@rsync
def test_overwrite_this_one_replaces_the_local_file(qtbot, rig, boxes):
    coordinator, dialog, local = conflicted(qtbot, rig, "a.out")
    with qtbot.waitSignal(coordinator.finished, timeout=30_000) as blocker:
        dialog.conflict.overwrite_button.click()
    assert blocker.args[0].status is SyncStatus.DONE
    assert (local / "a.out").read_text() == "cluster"


@rsync
def test_overwrite_all_in_the_folder_asks_no_more_there(qtbot, rig, boxes):
    coordinator, dialog, local = conflicted(qtbot, rig, "sub/x.out", "sub/y.out", "top.out")
    asked = []
    with qtbot.waitSignal(coordinator.finished, timeout=30_000) as blocker:
        while dialog.conflict.pending:
            path = dialog.conflict.item.path
            asked.append(path)
            button = "folder_button" if path.startswith("sub/") else "keep_button"
            getattr(dialog.conflict, button).click()
            # The next conflict comes on the next loop turn, or the run goes on to the copy.
            qtbot.waitUntil(lambda: dialog.conflict.pending or not dialog.conflict.isVisible())
    assert blocker.args[0].status is SyncStatus.DONE
    assert len([path for path in asked if path.startswith("sub/")]) == 1
    assert "top.out" in asked
    assert (local / "sub" / "x.out").read_text() == "cluster"
    assert (local / "sub" / "y.out").read_text() == "cluster"
    assert (local / "top.out").read_text() == "local"


@rsync
@pytest.mark.parametrize("how", ["close", "escape", "cancel"])
def test_leaving_with_a_conflict_open_cancels(qtbot, rig, boxes, how):
    coordinator, dialog, local = conflicted(qtbot, rig, "a.out")
    with qtbot.waitSignal(coordinator.finished, timeout=10_000) as blocker:
        if how == "close":
            dialog.close()
        elif how == "escape":
            QTest.keyClick(dialog, Qt.Key.Key_Escape)
        else:
            dialog.cancel_button.click()
    assert blocker.args[0].status is SyncStatus.CANCELLED
    assert (local / "a.out").read_text() == "local"
    assert not (local / "new.out").exists()
    assert not dialog.isVisible()


def test_large_files_stand_out(qtbot):
    big = 150 * MB
    plan = SyncPlan(
        [
            PlanItem("a/small.out", Action.NEW, 1024, T0),
            PlanItem("a/charge.dat", Action.NEW, big, T0),
            PlanItem("b/x.out", Action.NEW, 10, T0),
            PlanItem("scf.out", Action.UPDATE, 2048, T0, T0 - 60),
        ]
    )
    page = tree_preview(qtbot, plan)
    rows = {row.text(0): row for row in page.file_rows()}
    assert [row.text(0) for row in page.file_rows()] == [
        "charge.dat",
        "small.out",
        "x.out",
        "scf.out",
    ]  # largest first in each group
    large, small = rows["charge.dat"], rows["small.out"]
    assert not large.icon(0).isNull() and LARGE_TIP in large.toolTip(0)
    assert large.font(1).bold() and large.text(1) == "150.0 MB"
    assert small.icon(0).isNull() and LARGE_TIP not in small.toolTip(0)
    assert not small.font(1).bold()
    assert rows["scf.out"].text(3) == "pedirá confirmação"
    assert large.parent().isExpanded() and not rows["x.out"].parent().isExpanded()
    assert page.large.isVisibleTo(page) and page.large.text() == "1 arquivo grande soma 150.0 MB"
    assert page.summary.text().startswith("3 arquivos novos (150.0 MB)")


def test_no_large_line_without_large_files(qtbot):
    plan = SyncPlan([PlanItem("a.out", Action.NEW, LARGE_FILE_BYTES, T0)])
    page = tree_preview(qtbot, plan)
    assert not page.large.isVisibleTo(page) and page.file_rows()[0].icon(0).isNull()
