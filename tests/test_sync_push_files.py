"""The push of some files of a folder (spec 117) over a real ssh connection to the local paramiko
server, never the cluster: only the selected files go up, a file the cluster has that differs goes
to ``<remote_root>/trash/`` first (spec 84's checks), and the transfer never overwrites anything.

The server (``trash_helpers.trash_server``) answers ``qstatus`` from ``queue.txt`` and runs ``mkdir``,
``test`` and ``mv`` inside the served folder; ``rsync`` is the real one, with Lain's options.
"""

import logging
import shutil
from pathlib import Path

import pytest

from qe_studio.core.config import parse_config
from qe_studio.core.sync.preview import describe_plan
from qe_studio.core.sync.push_files import NO_JOBS_COMMAND, FilePushController
from qe_studio.core.sync.report import SyncStatus
from qe_studio.core.sync.request import FilePushRequest, prepare_file_push

from ssh_server import USER
from sync_helpers import T0, run_push, write
from trash_helpers import moves, queue, trash_server

FOLDER = "projeto/scf_Al"


@pytest.fixture
def rig(ssh_keys, tmp_path):
    """``(server, local, remote, queue_file, config)``: the same calculation folder on both sides,
    ``remote`` served by the local SSH server, an empty queue."""
    if shutil.which("rsync") is None or shutil.which("ssh") is None:
        pytest.skip("rsync and ssh are required")
    root, local_root = tmp_path / "cluster", tmp_path / "local"
    local, remote = local_root / FOLDER, root / FOLDER
    local.mkdir(parents=True)
    remote.mkdir(parents=True)
    server, queue_file = trash_server(ssh_keys, tmp_path, root)
    data = server.config_data()
    data["paths"]["local_root"] = str(local_root)
    yield server, local, remote, queue_file, parse_config(data)
    server.close()
    assert not (alive := server.alive_threads()), f"SSH server threads left running: {alive}"


def push(qtbot, config, files: list[Path], **kwargs):
    request = prepare_file_push(config, files)
    assert isinstance(request, FilePushRequest), request
    controller = FilePushController(config, request.names)
    return run_push(qtbot, controller, request.folder, request.endpoint, **kwargs)


def rsyncs(server) -> list[str]:
    """The rsyncs that write on the server (a push's dry run and transfer, not a listing)."""
    return [c for c in server.commands() if "rsync --server" in c and "--sender" not in c]


def trashed(remote: Path) -> list[Path]:
    return sorted((remote.parents[1] / "trash" / FOLDER).glob("*"))


def test_a_new_file_goes_up_alone(qtbot, rig):
    server, local, remote, _queue, config = rig
    write(local, "scf.in", "input")
    write(local, "scf.out", "output")
    write(local, "relax.in", "relax")
    plans = []
    report = push(qtbot, config, [local / "scf.in"], plans=plans)
    assert report.status is SyncStatus.DONE, report.error
    assert [item.path for item in plans[0].new] == ["scf.in"] and plans[0].replaced == []
    assert report.transferred == ["scf.in"] and report.replaced == []
    assert sorted(p.name for p in remote.iterdir()) == ["scf.in"]
    assert moves(server) == []


def test_a_changed_file_goes_to_the_trash_and_the_local_one_goes_up(qtbot, rig, caplog):
    server, local, remote, _queue, config = rig
    write(local, "scf.in", "fixed locally, longer", T0 + 60)
    write(local, "new.qsub", "qsub")
    write(remote, "scf.in", "old on the cluster")
    write(remote, "other.out", "keep")
    previews = []
    with caplog.at_level(logging.INFO):
        report = push(
            qtbot,
            config,
            [local / "scf.in", local / "new.qsub"],
            before_confirm=lambda plan: previews.append(describe_plan(plan)),
        )
    assert report.status is SyncStatus.DONE, report.error
    (old,) = trashed(remote)
    assert old.name.startswith("scf_") and old.name.endswith(".in")  # spec 84's ``stamped``
    assert old.read_text() == "old on the cluster"
    assert (remote / "scf.in").read_text() == "fixed locally, longer"
    assert (remote / "new.qsub").read_text() == "qsub"
    assert (remote / "other.out").read_text() == "keep"
    assert sorted(report.transferred) == ["new.qsub", "scf.in"]
    assert report.replaced == [("scf.in", f"trash/{FOLDER}/{old.name}")]
    assert report.message.splitlines()[0] == (
        "2 arquivos enviados; 1 versão anterior na lixeira do cluster."
    )
    (preview,) = previews
    titles = [section.title.split(" (")[0] for section in preview.sections]
    assert titles == ["Serão enviados", "Substituir no cluster"]
    assert preview.sections[1].title.startswith("Substituir no cluster (1 · ")
    assert preview.sections[1].note == (
        f"A versão do cluster vai para {config.paths.remote_root}/trash antes do envio"
    )
    assert len(moves(server)) == 1
    assert "sync: file push of 2 file(s)" in caplog.text and ", 1 replaced" in caplog.text
    # The transfer never overwrites: --ignore-existing, always.
    transfers = [line for line in caplog.messages if "--files-from=-" in line]
    assert transfers and all("--ignore-existing" in line for line in transfers)


def test_declining_the_preview_moves_nothing(qtbot, rig):
    server, local, remote, _queue, config = rig
    write(local, "scf.in", "fixed locally, longer")
    write(remote, "scf.in", "old on the cluster")
    report = push(qtbot, config, [local / "scf.in"], confirm=False)
    assert report.status is SyncStatus.CANCELLED and report.transferred == []
    assert moves(server) == []
    assert [c.split()[2].startswith("-n") for c in rsyncs(server)] == [True]  # the dry run only
    assert (remote / "scf.in").read_text() == "old on the cluster" and trashed(remote) == []


def test_a_running_job_in_the_folder_blocks_everything(qtbot, rig):
    server, local, remote, queue_file, config = rig
    write(local, "scf.in", "fixed locally, longer")
    write(local, "new.in", "new")
    write(remote, "scf.in", "old on the cluster")
    write(remote, "scf.o7", "")
    queue_file.write_text(queue(f"  7 16 scf {USER} 10/30/2026 09:00:00 physica.q\n"))
    report = push(qtbot, config, [local / "scf.in", local / "new.in"])
    assert report.status is SyncStatus.FAILED and report.nothing_sent
    assert report.message == (
        "Nada foi enviado: Há um job seu em execução em projeto/scf_Al (7): cancele-o antes de "
        "apagar."
    )
    assert moves(server) == [] and trashed(remote) == []
    assert (remote / "scf.in").read_text() == "old on the cluster"
    assert not (remote / "new.in").exists()  # not even the new one
    assert report.transferred == []


def test_without_jobs_command_a_replace_is_refused(qtbot, rig):
    server, local, remote, _queue, config = rig
    config.cluster.jobs_command = ""
    write(local, "scf.in", "fixed locally, longer")
    write(local, "new.in", "new")
    write(remote, "scf.in", "old on the cluster")
    plans = []
    report = push(qtbot, config, [local / "scf.in", local / "new.in"], plans=plans)
    assert plans == []  # refused before the preview
    assert report.status is SyncStatus.FAILED and report.nothing_sent
    assert report.message == f"Nada foi enviado: {NO_JOBS_COMMAND}"
    assert moves(server) == [] and not (remote / "new.in").exists()


def test_without_jobs_command_new_files_still_go_up(qtbot, rig):
    server, local, remote, _queue, config = rig
    config.cluster.jobs_command = ""
    write(local, "new.in", "new")
    report = push(qtbot, config, [local / "new.in"])
    assert report.status is SyncStatus.DONE, report.error
    assert (remote / "new.in").read_text() == "new" and moves(server) == []


def test_a_file_recreated_on_the_cluster_after_the_move_is_kept(qtbot, rig):
    server, local, remote, _queue, config = rig
    write(local, "scf.in", "fixed locally, longer")
    write(local, "new.in", "new")
    write(remote, "scf.in", "old on the cluster")
    request = prepare_file_push(config, [local / "scf.in", local / "new.in"])
    assert isinstance(request, FilePushRequest)
    controller = FilePushController(config, request.names)
    # Right after the move, right before rsync starts: someone writes it again on the cluster.
    controller.transfer_started.connect(
        lambda _count: write(remote, "scf.in", "written meanwhile", T0 - 60)
    )
    report = run_push(qtbot, controller, request.folder, request.endpoint)
    assert report.status is SyncStatus.DONE, report.error
    assert (remote / "scf.in").read_text() == "written meanwhile"
    assert trashed(remote)[0].read_text() == "old on the cluster"
    assert report.transferred == ["new.in"] and report.existing == ["scf.in"]
    assert report.not_read == ()


def test_identical_files_are_nothing_to_send(qtbot, rig):
    server, local, remote, _queue, config = rig
    write(local, "scf.in", "same")
    write(remote, "scf.in", "same")
    plans = []
    report = push(qtbot, config, [local / "scf.in"], plans=plans)
    assert plans == [] and report.status is SyncStatus.UP_TO_DATE
    assert report.message.splitlines()[0] == "Nada a enviar."
    assert moves(server) == []


def test_a_folder_name_the_trash_refuses_is_known_before_the_preview(qtbot, ssh_keys, tmp_path):
    """The trash's command takes only plain names (``checked_name``): with a space in the folder, a
    file to replace stops the push before the preview, with nothing moved or sent."""
    if shutil.which("rsync") is None or shutil.which("ssh") is None:
        pytest.skip("rsync and ssh are required")
    root, local_root = tmp_path / "cluster", tmp_path / "local"
    local, remote = local_root / "scf Al", root / "scf Al"
    local.mkdir(parents=True)
    remote.mkdir(parents=True)
    server, _queue = trash_server(ssh_keys, tmp_path, root)
    try:
        data = server.config_data()
        data["paths"]["local_root"] = str(local_root)
        config = parse_config(data)
        write(local, "scf.in", "fixed locally, longer")
        write(remote, "scf.in", "old on the cluster")
        plans = []
        report = push(qtbot, config, [local / "scf.in"], plans=plans)
        assert plans == [] and report.status is SyncStatus.FAILED and report.nothing_sent
        assert report.message.startswith("Nada foi enviado: Nome não suportado")
        assert moves(server) == [] and (remote / "scf.in").read_text() == "old on the cluster"
    finally:
        server.close()


def test_cancel_during_the_move_reports_it_and_sends_nothing(qtbot, rig):
    """The move's answer is awaited, never dropped: the report says where the old version is."""
    server, local, remote, _queue, config = rig
    write(local, "scf.in", "fixed locally, longer")
    write(local, "new.in", "new")
    write(remote, "scf.in", "old on the cluster")
    request = prepare_file_push(config, [local / "scf.in", local / "new.in"])
    assert isinstance(request, FilePushRequest)
    controller = FilePushController(config, request.names)
    controller.stage_changed.connect(
        lambda stage: controller.cancel() if stage.startswith("Movendo") else None
    )
    report = run_push(qtbot, controller, request.folder, request.endpoint)
    assert report.status is SyncStatus.CANCELLED and report.transferred == []
    (old,) = trashed(remote)
    assert report.replaced == [("scf.in", f"trash/{FOLDER}/{old.name}")]
    assert report.message == (
        f"Envio cancelado.\nA versão anterior de scf.in está em trash/{FOLDER}/{old.name}"
    )
    assert not (remote / "new.in").exists() and not (remote / "scf.in").exists()
    assert [c.split()[2].startswith("-n") for c in rsyncs(server)] == [True]
