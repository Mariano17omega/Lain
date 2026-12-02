"""Whether a pull can start, without Qt (spec 15 R5: ``core/sync/request``)."""

import pytest

from qe_studio.core.config import parse_config
from qe_studio.core.sync.request import (
    NOT_CONFIGURED,
    PUSH_SCRATCH,
    PUSH_TRASH,
    SYNC_METADATA,
    SYNC_OFF,
    Direction,
    FilePushRequest,
    SyncRefusal,
    SyncRequest,
    prepare_file_push,
    prepare_push,
    prepare_sync,
    push_availability,
    push_files_availability,
    push_menu_state,
    sync_scope,
)
from qe_studio.core.sync.rsync import Endpoint, remote_dir_for


def config(tmp_path, **cluster):
    return parse_config(
        {
            "paths": {"local_root": str(tmp_path), "remote_root": "/scratch/me/proj"},
            "cluster": {"host": "hpc", "user": "me", **cluster},
        }
    )


def test_not_configured_is_refused_with_a_hint(tmp_path):
    bare = parse_config({"paths": {"local_root": str(tmp_path)}})
    assert prepare_sync(bare, tmp_path) == SyncRefusal("info", NOT_CONFIGURED)


def test_a_folder_outside_the_project_is_refused(tmp_path):
    refusal = prepare_sync(config(tmp_path / "proj"), tmp_path / "elsewhere")
    assert isinstance(refusal, SyncRefusal) and refusal.level == "warning"
    assert "não está dentro da pasta local configurada" in refusal.message


def test_the_remote_folder_mirrors_the_local_one(tmp_path):
    (tmp_path / "03_bands").mkdir()
    request = prepare_sync(config(tmp_path), tmp_path / "03_bands")
    assert request == SyncRequest(
        tmp_path / "03_bands", Endpoint("/scratch/me/proj/03_bands", "hpc", "me"), False
    )
    whole = prepare_sync(config(tmp_path), tmp_path)
    assert isinstance(whole, SyncRequest) and whole.endpoint.path == "/scratch/me/proj"


def test_password_auth_without_a_password_asks_for_one(tmp_path, monkeypatch):
    monkeypatch.delenv("LAIN_TEST_PW", raising=False)
    asking = prepare_sync(config(tmp_path, auth="password", password_env="LAIN_TEST_PW"), tmp_path)
    assert isinstance(asking, SyncRequest) and asking.needs_password
    monkeypatch.setenv("LAIN_TEST_PW", "s3cret")
    known = prepare_sync(config(tmp_path, auth="password", password_env="LAIN_TEST_PW"), tmp_path)
    assert isinstance(known, SyncRequest) and not known.needs_password


@pytest.mark.parametrize("cluster", [True, False])
@pytest.mark.parametrize("where", ["root", "inside", "deep", "missing", "outside"])
@pytest.mark.parametrize("linked", [False, True])
def test_a_resolved_root_changes_nothing_but_the_resolves(tmp_path, cluster, where, linked):
    """``resolved_root=`` (spec 27-8 R3) is the root the call would have resolved itself."""
    real = tmp_path / "real"
    (real / "a" / "b").mkdir(parents=True)
    (tmp_path / "elsewhere").mkdir()
    root = real
    if linked:
        root = tmp_path / "link"
        root.symlink_to(real, target_is_directory=True)
    cfg = config(root) if cluster else parse_config({"paths": {"local_root": str(root)}})
    folder = {
        "root": root,
        "inside": root / "a",
        "deep": root / "a" / "b",
        "missing": root / "nope",
        "outside": tmp_path / "elsewhere",
    }[where]
    resolved = root.resolve()
    for direction in Direction:
        assert sync_scope(cfg, folder, direction=direction) == sync_scope(
            cfg, folder, direction=direction, resolved_root=resolved
        )
    assert prepare_sync(cfg, folder) == prepare_sync(cfg, folder, resolved_root=resolved)
    assert prepare_push(cfg, folder) == prepare_push(cfg, folder, resolved_root=resolved)
    assert push_availability(cfg, folder) == push_availability(cfg, folder, resolved_root=resolved)
    if cluster and where != "outside":
        assert remote_dir_for(folder, cfg) == remote_dir_for(folder, cfg, resolved_root=resolved)


def test_the_scope_says_the_cluster_side_of_its_folder(tmp_path):
    (tmp_path / "a").mkdir()
    scope = sync_scope(config(tmp_path), tmp_path / "a")
    assert (scope.relative, scope.remote) == ("a", "me@hpc:/scratch/me/proj/a/")
    assert sync_scope(config(tmp_path), tmp_path / "..").remote == ""  # outside: no cluster side


# -- a push of some files (spec 117 R1) -------------------------------------------------------------
def files_in(folder, *names):
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_text(name)
    return [folder / name for name in names]


def warning(text):
    return SyncRefusal("warning", text)


def test_files_of_one_folder_go_up_with_their_names(tmp_path):
    files = files_in(tmp_path / "ilita" / "scf", "scf.in", "job.qsub")
    request = prepare_file_push(config(tmp_path), files)
    assert request == FilePushRequest(
        tmp_path / "ilita" / "scf",
        Endpoint("/scratch/me/proj/ilita/scf", "hpc", "me"),
        False,
        ("scf.in", "job.qsub"),
    )
    assert push_files_availability(config(tmp_path), files) == ""


def test_a_file_of_the_root_or_of_a_project_may_go_up(tmp_path):
    """Unlike a folder: one file is never "everything"."""
    for folder in (tmp_path, tmp_path / "ilita"):
        files = files_in(folder, "notes.txt")
        assert isinstance(prepare_file_push(config(tmp_path), files), FilePushRequest)


def test_each_refusal_of_a_file_push_says_why(tmp_path):
    cfg = config(tmp_path)
    bare = parse_config({"paths": {"local_root": str(tmp_path)}})
    (scf,) = files_in(tmp_path / "ilita" / "scf", "scf.in")
    (other,) = files_in(tmp_path / "ilita" / "relax", "relax.in")
    assert prepare_file_push(bare, [scf]) == SyncRefusal("info", NOT_CONFIGURED)
    assert push_files_availability(bare, [scf]) == SYNC_OFF
    assert prepare_file_push(cfg, []) == warning("Selecione um arquivo para enviar.")
    assert prepare_file_push(cfg, [scf, scf.parent]) == warning(
        "Selecione só arquivos; uma pasta se envia pelo menu dela."
    )
    assert prepare_file_push(cfg, [scf, other]) == warning(
        "Selecione arquivos de uma pasta só para enviar."
    )
    gone = scf.parent / "gone.in"
    assert prepare_file_push(cfg, [gone]) == warning(f"Arquivo não encontrado: {gone}")
    (trashed,) = files_in(tmp_path / "trash" / "ilita", "scf_2026-10-30_14-02-11.in")
    assert prepare_file_push(cfg, [trashed]) == warning(PUSH_TRASH)
    (scratch,) = files_in(tmp_path / "ilita" / "scf" / "tmp_remote", "scf.out")
    assert prepare_file_push(cfg, [scratch]) == warning(PUSH_SCRATCH)
    (settings,) = files_in(tmp_path / ".lain", "grids.json")
    assert prepare_file_push(cfg, [settings]) == warning(
        "As configurações do projeto (.lain) ficam neste computador e não são enviadas."
    )


def test_the_menu_state_of_a_selection(tmp_path):
    cfg = config(tmp_path)
    scf_in, scf_out = files_in(tmp_path / "ilita" / "scf", "scf.in", "scf.out")
    folder, other = scf_in.parent, tmp_path / "ilita" / "relax"
    other.mkdir()
    assert push_menu_state(cfg, [folder]) == ""  # a folder push (spec 27)
    assert push_menu_state(cfg, [scf_in]) == ""
    assert push_menu_state(cfg, [scf_in, scf_out]) == ""
    assert push_menu_state(cfg, [scf_in, folder]) is None  # a mix: no item
    assert push_menu_state(cfg, [folder, other]) is None  # several folders: no item
    assert push_menu_state(cfg, []) is None


def test_the_metadata_folder_is_never_synced(tmp_path):
    """Spec 118 R1.4: pull, push and a push of files refuse ``<root>/Metadados`` and what is in it;
    a deeper ``Metadados`` is the user's."""
    cfg = config(tmp_path)
    (db,) = files_in(tmp_path / "Metadados", "historico.sqlite")
    (inner,) = files_in(tmp_path / "Metadados" / "sub", "x.in")
    for folder in (db.parent, inner.parent):
        assert prepare_sync(cfg, folder) == warning(SYNC_METADATA)
        assert prepare_push(cfg, folder) == warning(SYNC_METADATA)
    assert prepare_file_push(cfg, [db]) == warning(SYNC_METADATA)
    (own,) = files_in(tmp_path / "ilita" / "Metadados", "scf.in")
    assert isinstance(prepare_sync(cfg, own.parent), SyncRequest)
