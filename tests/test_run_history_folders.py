"""The local folder of a row of the run history (spec 119 R2.1) and the date a row shows (R1.3)."""

from pathlib import Path

from qe_studio.core.config import parse_config
from qe_studio.core.remote.history import dates
from qe_studio.core.remote.history.folders import local_target, mirror_of, relative_folder

REMOTE = "/scratch/usuario"


def config_for(root: Path, remote_root: str = REMOTE):
    paths = {"local_root": str(root), "remote_root": remote_root}
    return parse_config({"paths": paths, "cluster": {"host": "hpc.example", "user": "usuario"}})


def test_an_existing_folder_is_its_mirror(tmp_path):
    (tmp_path / "ilita" / "Bands").mkdir(parents=True)
    config = config_for(tmp_path)
    assert mirror_of(config, f"{REMOTE}/ilita/Bands") == tmp_path / "ilita" / "Bands"
    assert local_target(config, f"{REMOTE}/ilita/Bands") == tmp_path / "ilita" / "Bands"


def test_a_deleted_folder_opens_the_nearest_parent(tmp_path):
    (tmp_path / "ilita").mkdir()
    config = config_for(tmp_path)
    assert local_target(config, f"{REMOTE}/ilita/Bands/k8") == tmp_path / "ilita"


def test_a_folder_deleted_up_to_the_root_opens_the_root(tmp_path):
    config = config_for(tmp_path)
    assert local_target(config, f"{REMOTE}/ilita/Bands") == tmp_path
    assert local_target(config, REMOTE) == tmp_path


def test_the_walk_stops_at_the_top_it_is_given(tmp_path):
    (tmp_path / "ilita").mkdir()
    config = config_for(tmp_path)
    top = tmp_path / "ilita" / "Bands"  # the selected project, deleted too
    assert local_target(config, f"{REMOTE}/ilita/Bands/k8", top=top) == top


def test_a_folder_outside_the_remote_root_is_a_reason(tmp_path):
    config = config_for(tmp_path)
    reason = local_target(config, "/home/outro/Bands")
    assert isinstance(reason, str) and "/home/outro/Bands" in reason and REMOTE in reason
    assert mirror_of(config, "/home/outro/Bands") is None
    assert mirror_of(config, "/scratch/usuario2/Bands") is None  # a prefix is not a parent


def test_the_folder_column_is_relative_to_the_remote_root(tmp_path):
    config = config_for(tmp_path)
    assert relative_folder(config, f"{REMOTE}/ilita/Bands") == "ilita/Bands"
    assert relative_folder(config, "/home/outro/Bands") == "/home/outro/Bands"
    home = config_for(tmp_path, "~/runs")  # ``~`` as typed: path arithmetic only
    assert relative_folder(home, "~/runs/ilita") == "ilita"
    assert mirror_of(home, "~/runs/ilita") == tmp_path / "ilita"


def test_a_row_shows_its_latest_date_short():
    submitted, started, ended = "2026-11-28 08:59:00", "2026-11-28 09:05:00", "2026-11-29 10:00:00"
    assert dates.latest(ended, started, submitted) == ended
    assert dates.latest(None, started, submitted) == started
    assert dates.latest(None, None, submitted) == submitted
    assert dates.short(ended) == "29/11 10:00"
    assert dates.short("not a date") == "not a date"
