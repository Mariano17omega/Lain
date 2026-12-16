import os
import shutil
from pathlib import Path

import pytest

from qe_studio.core.calculations import Method
from qe_studio.core.calculations.base import LoadError
from qe_studio.core.calculations.listing import FolderListing
from qe_studio.core.detection import (
    Chosen,
    FigureTarget,
    FolderTarget,
    detect_folder,
    figure_result,
    plot_choice,
    ref_target,
)
from qe_studio.core.plotting.grid import PlotRef
from qe_studio.core.project.folder_memory import FolderMemory
from qe_studio.core.qe.wannier90.sources import Sources
from qe_studio.core.sniff import SniffCache

from conftest import FIXTURES, copy_fixture
from wannier_helpers import wannier_project, write_fingerprint


def detect(folder, **kwargs):
    return detect_folder(Path(folder), sniff=SniffCache().sniff, **kwargs)


def names(result, role):
    return [p.name for p in result.files.get(role, [])]


def test_al_bands_by_content():
    (result,) = detect(FIXTURES / "al_bands")
    assert result.badge == "BANDS" and result.complete
    assert result.method is Method.CONTENT  # tutorial names: al.scf.out, al.band.in
    assert names(result, "scf_out") == ["al.scf.out"]
    assert names(result, "bands_in") == ["al.band.in"]
    assert names(result, "bandsx_out") == ["bands.out"]
    assert names(result, "bands_out") == ["al.band.out"]
    assert names(result, "gnu") == ["bands.dat.gnu"]
    assert not result.warnings


def test_prd_named_bands_folder(tmp_path):
    folder = tmp_path / "03_bands"
    folder.mkdir()
    src = FIXTURES / "al_bands"
    for old, new in [
        ("al.scf.out", "scf.out"),
        ("al.band.in", "bands.in"),
        ("al.band.out", "bands.out"),
        ("bands.out", "bands_pp.out"),
        ("bands.dat.gnu", "bands.dat.gnu"),
    ]:
        shutil.copy(src / old, folder / new)
    (result,) = detect(folder)
    assert result.method is Method.NAME
    assert names(result, "bandsx_out") == ["bands_pp.out"]
    assert names(result, "bands_out") == ["bands.out"]


def test_pdos_prd_layout_by_name(al_pdos_orbitals):
    (result,) = detect(al_pdos_orbitals)
    assert result.badge == "PDOS" and result.complete
    assert result.method is Method.NAME
    assert len(result.files["pdos_atm"]) == 2
    assert all(p.parent.name == "orbitals" for p in result.files["pdos_atm"])
    assert names(result, "pdos_tot") == ["pdos.dat.pdos_tot"]


def test_pdos_flat_layout_by_content():
    (result,) = detect(FIXTURES / "al_pdos_flat")
    assert result.complete and result.method is Method.CONTENT
    assert names(result, "projwfc_out") == ["al.projwfc.out"]


def test_pdos_spin_names():
    (result,) = detect(FIXTURES / "qe731_ni_spin_pdos")
    assert names(result, "nscf_out") == ["ni.nscf.out"]
    assert names(result, "projwfc_out") == ["ni.pdos.out"]


def test_relax():
    (result,) = detect(FIXTURES / "si_relax")
    assert result.badge == "RELAX" and result.complete and result.plottable


def test_scf_from_sibling_folder(tmp_path):
    scf_dir = tmp_path / "02_scf"
    bands_dir = tmp_path / "03_bands"
    scf_dir.mkdir()
    bands_dir.mkdir()
    shutil.copy(FIXTURES / "al_bands/al.scf.out", scf_dir / "scf.out")
    for name in ("al.band.in", "bands.out", "bands.dat.gnu"):
        shutil.copy(FIXTURES / "al_bands" / name, bands_dir / name)
    (result,) = detect(bands_dir)
    assert result.complete
    assert result.file("scf_out") == scf_dir / "scf.out"
    assert result.methods["scf_out"] is Method.INFERRED
    assert result.method is Method.INFERRED
    (scf,) = detect(scf_dir)
    assert scf.badge == "SCF"


def test_missing_scf_is_reported(tmp_path):
    folder = tmp_path / "bands"
    folder.mkdir()
    shutil.copy(FIXTURES / "al_bands/bands.dat.gnu", folder)
    (result,) = detect(folder)
    assert not result.complete
    assert result.missing == ["scf_out"]
    assert any("sem rótulos" in w for w in result.warnings)


def test_kpoint_mismatch_warns(tmp_path):
    folder = copy_fixture("al_bands", tmp_path)
    (folder / "al.band.out").unlink()
    text = (folder / "al.band.in").read_text().replace("00.000 0.000 00.000 30  !G", "0 0 0 31 !G")
    (folder / "al.band.in").write_text(text)
    (result,) = detect(folder)
    assert any("91 pontos k" in w and "92" in w for w in result.warnings)


def test_empty_and_calc_folders(tmp_path):
    assert detect(tmp_path) == []
    shutil.copy(FIXTURES / "al_bands/bands.out", tmp_path / "some.log.out")
    (result,) = detect(tmp_path)
    assert result.badge in {"BANDS", "CALC"}
    other = tmp_path / "other"
    other.mkdir()
    shutil.copy(FIXTURES / "al_pdos_flat/al.projwfc.in", other)
    (other / "dos.out").write_text("     Program DOS v.7.1 starts\n   JOB DONE.\n")
    (calc,) = detect(other)
    assert calc.badge == "CALC"


def test_each_file_is_sniffed_once_per_detection(tmp_path):
    """Spec 14 R3: one sniff per file, whichever modules ask, neighbour folders included."""
    (tmp_path / "02_scf").mkdir()
    shutil.copy(FIXTURES / "al_pdos_flat/al.scf.out", tmp_path / "02_scf/scf.out")
    folder = tmp_path / "03_calc"
    folder.mkdir()
    for src in (FIXTURES / "al_bands").iterdir():
        if src.name != "al.scf.out":
            shutil.copy(src, folder / src.name)
    for src in (FIXTURES / "al_pdos_flat").iterdir():
        if src.name != "al.scf.out":
            shutil.copy(src, folder / src.name)
    cache = SniffCache()
    calls: dict[Path, int] = {}

    def counting(path):
        calls[path] = calls.get(path, 0) + 1
        return cache.sniff(path)

    results = detect_folder(folder, sniff=counting)
    assert sorted(r.badge for r in results) == ["BANDS", "PDOS"]
    assert all(r.methods["scf_out"] is Method.INFERRED for r in results)
    assert calls[tmp_path / "02_scf/scf.out"] == 1  # both modules looked for it there
    assert max(calls.values()) == 1
    assert set(calls) >= set(folder.iterdir())


def test_multiple_pdos_sets_warn(al_pdos_orbitals):
    for path in (al_pdos_orbitals / "orbitals").iterdir():
        shutil.copy(path, al_pdos_orbitals / "orbitals" / path.name.replace("pdos.dat", "old"))
    (result,) = detect(al_pdos_orbitals)
    assert len(result.files["pdos_atm"]) == 2
    assert any("conjuntos de PDOS" in w for w in result.warnings)


@pytest.mark.parametrize("name", ["tmp", "x.save", "plots", "tmp_remote", "plots_remote"])
def test_ignored_subfolders_are_not_scanned(tmp_path, name):
    sub = tmp_path / name
    sub.mkdir()
    shutil.copy(FIXTURES / "al_pdos_flat/pdos.dat.pdos_tot", sub)
    assert detect(tmp_path) == []


def pdos_qsub_layout(dest: Path, name: str) -> Path:
    """``al_pdos_flat`` as ``pdos.qsub`` leaves it (``mv *pdos_atm#* orbitals/``): outputs and
    ``pdos_tot`` on top, the files per atom in ``orbitals/``; at ``dest/name``."""
    folder = copy_fixture("al_pdos_flat", dest).rename(dest / name)
    (folder / "orbitals").mkdir()
    for path in folder.glob("*pdos_atm*"):
        path.rename(folder / "orbitals" / path.name)
    return folder


def test_tmp_remote_pdos_does_not_join_the_parent(tmp_path):
    """Spec 66 R2.1: a newer ``pdos_tot`` in the scratch copy used to win over the folder's own,
    silently mixing the cluster's total DOS with the local projections."""
    pdos = pdos_qsub_layout(tmp_path, "PDOS")
    copy = pdos_qsub_layout(pdos, "tmp_remote")
    newer = (pdos / "pdos.dat.pdos_tot").stat().st_mtime + 3600
    os.utime(copy / "pdos.dat.pdos_tot", (newer, newer))
    listing = FolderListing.scan(pdos)
    assert not any("tmp_remote" in listing.relative(path) for path in listing.files)
    (result,) = detect(pdos)
    assert result.kind == "pdos"
    assert result.files["pdos_tot"] == [pdos / "pdos.dat.pdos_tot"]
    assert all(path.parent == pdos / "orbitals" for path in result.files["pdos_atm"])


def test_tmp_remote_copy_is_detected_on_its_own(tmp_path):
    pdos = tmp_path / "PDOS"
    pdos.mkdir()
    copy = pdos_qsub_layout(pdos, "tmp_remote")
    assert detect(pdos) == []  # a mirror that only holds the copy is no PDOS itself
    (result,) = detect(copy)
    assert result.kind == "pdos"
    assert result.files["pdos_tot"] == [copy / "pdos.dat.pdos_tot"]
    assert sorted(names(result, "pdos_atm")) == [
        "pdos.dat.pdos_atm#1(Al)_wfc#1(s)",
        "pdos.dat.pdos_atm#1(Al)_wfc#2(p)",
    ]
    assert all(path.parent == copy / "orbitals" for path in result.files["pdos_atm"])


# -- which pdos_tot goes with the chosen projections ---------------------------------------------
OLD, NEW, NEWEST = 1e9, 2e9, 3e9


def pdos_group(folder: Path, prefix: str = "pdos.dat", total: bool = True, stamp: float = OLD):
    """The PDOS files of ``al_pdos_flat`` in ``folder``, under ``prefix`` and dated ``stamp``."""
    folder.mkdir(parents=True, exist_ok=True)
    for path in (FIXTURES / "al_pdos_flat").glob("pdos.dat.pdos_*"):
        if total or "pdos_tot" not in path.name:
            copy = folder / path.name.replace("pdos.dat", prefix)
            shutil.copy(path, copy)
            os.utime(copy, (stamp, stamp))


def test_the_total_is_the_one_in_the_folder_of_the_chosen_group(tmp_path):
    chosen, other = tmp_path / "orbitals_b", tmp_path / "orbitals_a"
    pdos_group(other)
    pdos_group(chosen, stamp=NEW)
    newest_total = other / "pdos.dat.pdos_tot"  # touched by a sync, say
    os.utime(newest_total, (NEWEST, NEWEST))
    (result,) = detect(tmp_path)
    assert result.files["pdos_atm"][0].parent == chosen
    assert result.files["pdos_tot"] == [chosen / "pdos.dat.pdos_tot"]


def test_the_total_of_another_group_is_not_taken_for_the_chosen_one(tmp_path):
    pdos_group(tmp_path, "b")
    pdos_group(tmp_path, "a", total=False, stamp=NEW)
    (result,) = detect(tmp_path)
    assert result.files["pdos_atm"][0].name.startswith("a.pdos_atm")
    assert "pdos_tot" not in result.files  # the plot then sums the projections


def test_a_renamed_total_of_the_only_group_is_still_used(tmp_path):
    pdos_group(tmp_path, total=False)
    shutil.copy(FIXTURES / "al_pdos_flat/pdos.dat.pdos_tot", tmp_path / "total.pdos_tot")
    (result,) = detect(tmp_path)
    assert names(result, "pdos_tot") == ["total.pdos_tot"]


# -- remembered mappings ------------------------------------------------------------------------
AL_SCF, AL_BANDS_IN = FIXTURES / "al_bands/al.scf.out", FIXTURES / "al_bands/al.band.in"


def two_scf_runs(folder: Path) -> tuple[Path, Path]:
    folder.mkdir()
    older, newer = folder / "older.out", folder / "newer.out"
    for path, stamp in ((older, OLD), (newer, NEW)):
        shutil.copy(AL_SCF, path)
        os.utime(path, (stamp, stamp))
    return older, newer


def remembering(tmp_path: Path, folder: Path, kind: str, mapping: dict) -> FolderMemory:
    memory = FolderMemory(tmp_path / "memory.json")
    memory.set_mapping(folder, kind, mapping)
    return memory


def test_a_remembered_scf_output_is_the_one_plotted(tmp_path):
    folder = tmp_path / "run"
    older, newer = two_scf_runs(folder)
    assert detect(folder)[0].files["scf_out"] == [newer]  # without a mapping: the newest
    memory = remembering(tmp_path, folder, "scf", {"scf_out": [older]})
    (result,) = detect(folder, memory=memory)
    assert result.kind == "scf" and result.files["scf_out"] == [older]
    assert result.methods["scf_out"] is Method.MANUAL


def test_a_remembered_scf_output_stands_next_to_an_incomplete_kind(tmp_path):
    folder = tmp_path / "run"
    older, _newer = two_scf_runs(folder)
    shutil.copy(AL_BANDS_IN, folder)  # a bands run with no eigenvalues yet: incomplete
    assert [r.kind for r in detect(folder)] == ["bands"]
    memory = remembering(tmp_path, folder, "scf", {"scf_out": [older]})
    results = detect(folder, memory=memory)
    assert sorted(r.kind for r in results) == ["bands", "scf"]
    choice = plot_choice(results)
    assert isinstance(choice, Chosen) and choice.result.kind == "scf"


def test_a_remembered_scf_output_that_is_gone_adds_no_tag(tmp_path):
    folder = tmp_path / "run"
    older, _newer = two_scf_runs(folder)
    shutil.copy(AL_BANDS_IN, folder)
    memory = remembering(tmp_path, folder, "scf", {"scf_out": [older]})
    older.unlink()
    assert [r.kind for r in detect(folder, memory=memory)] == ["bands"]


def test_a_mapping_that_lost_its_data_does_not_hide_the_scf(tmp_path):
    folder = tmp_path / "run"
    folder.mkdir()
    shutil.copy(AL_SCF, folder / "al.scf.out")
    mapping = {"scf_out": [folder / "al.scf.out"], "gnu": [folder / "bands.dat.gnu"]}  # gone
    (result,) = detect(folder, memory=remembering(tmp_path, folder, "bands", mapping))
    assert result.kind == "scf" and result.complete


def test_a_whole_mapping_of_roles_without_an_anchor_still_holds(tmp_path):
    folder = tmp_path / "run"
    folder.mkdir()
    for name in ("al.scf.out", "bands.dat"):
        shutil.copy(FIXTURES / "al_bands" / name, folder / name)
    mapping = {"scf_out": [folder / "al.scf.out"], "filband": [folder / "bands.dat"]}
    (result,) = detect(folder, memory=remembering(tmp_path, folder, "bands", mapping))
    assert result.kind == "bands" and result.methods["filband"] is Method.MANUAL


# -- thermo_pw and Wannier90 (spec 107) --------------------------------------------------------
def test_a_wannier90_folder_is_only_wannier90(tmp_path):
    folder = copy_fixture("qe71_ilite_wannier", tmp_path)
    shutil.copy(AL_SCF, folder / "scf.out")  # the real folder has one: the fallback SCF goes
    (result,) = detect(folder)
    assert (result.kind, result.badge, result.badge_token) == ("wannier90", "W90", "w90")
    # Plottable through its figures (spec 114), never one of them nor offered for mapping.
    assert result.complete and result.plottable and len(result.module.figures) == 19
    assert not result.module.selectable
    assert names(result, "win") == ["ilite.win"]
    assert names(result, "wout") == ["ilite.wout"]
    assert names(result, "wpout") == ["ilite.wpout"]
    assert sorted(names(result, "boltz")) == [
        "ilite_boltzdos.dat",
        "ilite_elcond.dat",
        "ilite_kappa.dat",
        "ilite_seebeck.dat",
        "ilite_sigmas.dat",
    ]


def test_boltzwann_data_alone_is_wannier90(tmp_path):
    folder = tmp_path / "transport"
    folder.mkdir()
    shutil.copy(FIXTURES / "qe71_ilite_wannier" / "ilite_seebeck.dat", folder)
    assert [r.kind for r in detect(folder)] == ["wannier90"]


def test_a_thermo_pw_folder_is_not_an_incomplete_relax():
    (result,) = detect(FIXTURES / "qe71_ilite_thermo")
    assert (result.kind, result.badge, result.complete) == ("thermo_pw", "TPW", True)
    assert names(result, "thermo_in") == ["thermo_control"]
    assert result.file("pw_in") is not None


def test_a_relax_folder_stays_a_relax():
    assert [r.kind for r in detect(FIXTURES / "si_relax")] == ["relax"]


def test_a_mapped_relax_wins_over_the_thermo_pw_exclusion(tmp_path):
    folder = copy_fixture("qe71_ilite_thermo", tmp_path)
    memory = remembering(tmp_path, folder, "relax", {"relax_in": [folder / "scf.in"]})
    assert [r.kind for r in detect(folder, memory=memory)] == ["relax", "thermo_pw"]
    (folder / "scf.in").unlink()  # a mapping that lost its files decides nothing
    assert [r.kind for r in detect(folder, memory=memory)] == ["thermo_pw"]


# -- the figures of a Wannier90 run (spec 114) --------------------------------------------------
def test_a_figure_result_is_the_wannier90_result_with_its_module(tmp_path):
    folder = copy_fixture("qe71_ilite_wannier", tmp_path)
    results = detect(folder)
    assert isinstance(plot_choice(results), Chosen)
    figure = figure_result(results, "w90_sigma")
    assert figure is not None and figure.kind == "w90_sigma" and figure.badge == "W90"
    assert figure.files == results[0].files and figure.files is not results[0].files
    assert figure.methods == results[0].methods and figure.sources is None
    assert figure_result(results, "bands") is None
    assert figure_result(detect(FIXTURES / "al_bands"), "w90_sigma") is None


def test_a_figure_target_takes_the_sources_given_or_resolves_them(tmp_path):
    proj = wannier_project(tmp_path / "raiz")
    folder = proj / "7_w90"
    write_fingerprint(folder)
    sniff = SniffCache().sniff
    given = FigureTarget(folder, "w90_k", Sources(bands=proj / "5_bands"), sniff).build()
    assert given.kind == "w90_k" and given.sources == {"bands": proj / "5_bands"}
    memory = FolderMemory(tmp_path / "memory.json", root=tmp_path / "raiz")
    memory.set_sources(folder, {"pdos": proj / "5_bands"}, {"thermo_pw"})
    resolved = FigureTarget(folder, "w90_k", None, sniff, memory).build()
    assert resolved.sources == {"bands": proj / "5_bands", "pdos": proj / "5_bands"}
    with pytest.raises(LoadError, match="5_bands"):
        FigureTarget(proj / "5_bands", "w90_k", None, sniff).build()


def test_a_grid_cell_reopens_a_figure_of_a_wannier90_folder(tmp_path):
    proj = wannier_project(tmp_path / "raiz")
    write_fingerprint(proj / "7_w90")
    target = ref_target(PlotRef(proj / "7_w90", "w90_sigma"), SniffCache().sniff)
    assert isinstance(target, FolderTarget)
    result = target.build()
    assert result.kind == "w90_sigma" and result.sources is not None
    assert result.sources["thermo_pw"] == proj / "thermo"
