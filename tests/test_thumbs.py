"""The thumbnail cache and what the "Gráficos" tab lists (spec 135 R1-R3), without Qt."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from qe_studio.core.appdirs import cache_dir
from qe_studio.core.config import AppConfig
from qe_studio.core.detection import FolderTarget
from qe_studio.core.plotting import thumbs
from qe_studio.core.plotting.gallery import is_part_of, project_folders, scan_folder
from qe_studio.core.plotting.session import load_plot
from qe_studio.core.plotting.thumbs import FigureState, read_thumbnail, trim, write_thumbnail
from qe_studio.core.project.folder_memory import FolderMemory
from qe_studio.core.sniff import SniffCache

from wannier_helpers import wannier_project, write_fingerprint


def listing(folder: Path) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*"))


def draw(folder: Path, kind: str) -> bool:
    """The thumbnail of the plot of ``kind`` in ``folder``, as the app makes it."""
    sniff = SniffCache().sniff
    result, dataset = load_plot(FolderTarget(folder, kind, sniff), sniff)
    params = result.module.default_params(AppConfig(), dataset)
    return write_thumbnail(result.module, dataset, params, folder, kind, result.stamps)


def touch(path: Path) -> None:
    later = path.stat().st_mtime + 10
    os.utime(path, (later, later))


def test_a_thumbnail_goes_to_the_user_cache_and_not_to_the_simulation(demo_project):
    folder = demo_project / "03_bands"
    before = listing(folder)
    assert read_thumbnail(folder, "bands").state is FigureState.NONE
    assert draw(folder, "bands")
    thumb = read_thumbnail(folder, "bands")
    assert thumb.state is FigureState.GENERATED and thumb.png.startswith(b"\x89PNG")
    assert thumbs.png_path(folder, "bands").is_relative_to(cache_dir() / "thumbs")
    assert listing(folder) == before
    # The whole figure within 240×180 pixels.
    width, height = (int.from_bytes(thumb.png[i : i + 4], "big") for i in (16, 20))
    assert width <= 240 and height <= 180 and max(width / 240, height / 180) > 0.95
    assert not draw(folder, "bands"), "the same data and parameters are not drawn again"


def test_a_newer_file_makes_the_figure_stale_until_it_is_read_again(demo_project):
    folder = demo_project / "03_bands"
    draw(folder, "bands")
    touch(folder / "bands.dat.gnu")
    assert read_thumbnail(folder, "bands").state is FigureState.STALE
    assert draw(folder, "bands")
    assert read_thumbnail(folder, "bands").state is FigureState.GENERATED


def test_an_older_file_makes_the_figure_stale_too(demo_project):
    """A pull that keeps the cluster's dates (``rsync -t``) or a restored copy is older, not newer."""
    folder = demo_project / "03_bands"
    draw(folder, "bands")
    path = folder / "bands.dat.gnu"
    then = path.stat().st_mtime - 1000
    os.utime(path, (then, then))
    assert read_thumbnail(folder, "bands").state is FigureState.STALE
    assert draw(folder, "bands")
    assert read_thumbnail(folder, "bands").state is FigureState.GENERATED


def test_trim_removes_the_ones_used_longest_ago(tmp_path):
    folders = [tmp_path / f"run{i}" for i in range(4)]
    for age, folder in enumerate(folders):
        path = thumbs.png_path(folder, "scf")
        path.parent.mkdir(parents=True)
        path.write_bytes(b"x" * 1000)
        path.with_suffix(".json").write_text('{"files": {}}')
        os.utime(path, (1000 + age, 1000 + age))
    assert trim(2100) == 2
    kept = [thumbs.png_path(f, "scf").exists() for f in folders]
    assert kept == [False, False, True, True]
    assert read_thumbnail(folders[0], "scf").state is FigureState.NONE


def test_the_demo_project_has_one_container_per_calculation_folder(demo_project):
    sniff = SniffCache().sniff
    (demo_project / "03_bands" / "plots").mkdir()
    folders = project_folders(demo_project, ["tmp", "*.save"])
    assert demo_project / "03_bands" / "plots" not in folders
    found = {f: data for f in folders if (data := scan_folder(f, sniff, None))}
    orbitals = demo_project / "04_pdos" / "orbitals"
    if orbitals in found:  # its files are the PDOS run's own
        assert is_part_of(found[orbitals], found[orbitals.parent])
        del found[orbitals]
    assert sorted(f.name for f in found) == ["01_relax", "02_scf", "03_bands", "04_pdos"]
    bands = found[demo_project / "03_bands"]
    assert [e.label for e in bands.figures()] == ["Bandas"] and bands.badges[0].text == "BANDS"


@pytest.mark.parametrize("with_thermo", [True, False])
def test_without_thermo_pw_the_lattice_group_cannot_open(demo_project, with_thermo):
    proj = wannier_project(demo_project)
    folder = proj / "7_w90"
    write_fingerprint(folder)
    if not with_thermo:
        lines = (folder / "fingerprint.md").read_text().splitlines()
        kept = [line for line in lines if "thermo" not in line.lower()]
        (folder / "fingerprint.md").write_text("\n".join(kept))
    data = scan_folder(folder, SniffCache().sniff, FolderMemory(demo_project / "memory.json"))
    assert [g.name for g in data.groups] == [
        "Janela",
        "Transporte × μ − E_F",
        "Transporte × T",
        "Rede e ZT total",
    ]
    lattice = data.groups[-1]
    states = {e.thumb.state for e in lattice.figures}
    if with_thermo:
        assert not lattice.reason and states == {FigureState.NONE}
    else:
        assert lattice.reason == "precisa do thermo_pw" and states == {FigureState.UNAVAILABLE}
    assert [e.label for e in lattice.figures] == ["κ_L", "ZT", "ZT × T"]
