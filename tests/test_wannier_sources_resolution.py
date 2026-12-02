"""The other folders of a Wannier90 plot (spec 113 R3, spec 114 R3): the ``fingerprint.md``, what
Lain keeps in ``FolderMemory`` and what "Gerar gráfico" asks for. No Qt."""

from __future__ import annotations

import json

import pytest

from qe_studio.core.calculations.base import LoadError
from qe_studio.core.calculations.wannier90.figure_sources import (
    CHOSEN,
    FINGERPRINT,
    check_source,
    plan_sources,
    resolve_sources,
)
from qe_studio.core.detection import detect_folder
from qe_studio.core.project.folder_memory import FolderMemory
from qe_studio.core.qe.wannier90.sources import Sources, sources_from_fingerprint
from qe_studio.core.sniff import SniffCache

from wannier_helpers import wannier_project, write_fingerprint


def fingerprint(folder, rows: dict[str, str]) -> None:
    """A ``fingerprint.md`` as "Criar cálculo" writes it (spec 112: the key in code after the label)."""
    lines = ["# Fingerprint do cálculo", "", "| Campo | Valor |", "|---|---|"]
    lines += ["| Tipo de cálculo | Wannier90 (BoltzWann) (`wannier90`) |"]
    lines += [f"| Label of {key} (`{key}`) | `{path}` |" for key, path in rows.items()]
    (folder / "fingerprint.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def tree(tmp_path):
    """``raiz/proj/{7_w90, 5_bands, 3_pdos, bulk/thermo, bulk/scf.in}``."""
    root = tmp_path / "raiz"
    folders = {name: root / "proj" / name for name in ("7_w90", "5_bands", "3_pdos")}
    folders["thermo"] = root / "proj" / "bulk" / "thermo"
    for folder in folders.values():
        folder.mkdir(parents=True)
    (root / "proj" / "bulk" / "scf.in").write_text("", encoding="utf-8")
    return root, folders


def test_relative_paths_are_found_walking_up_from_the_folder(tmp_path):
    root, folders = tree(tmp_path)
    fingerprint(
        folders["7_w90"],
        {
            "bands": "proj/5_bands",
            "pdos": "proj/3_pdos",
            "thermo_pw": "proj/bulk/thermo",
            "bulk_scf": "proj/bulk/scf.in",
        },
    )
    found = sources_from_fingerprint(folders["7_w90"])
    assert found.bands == folders["5_bands"]
    assert found.pdos == folders["3_pdos"]
    assert found.thermo_pw == folders["thermo"]
    assert found.bulk_scf == root / "proj" / "bulk" / "scf.in"
    assert found.warnings == ()
    assert set(found.mapping()) == {"bands", "pdos", "thermo_pw", "bulk_scf"}


def test_an_absolute_path_is_kept_and_a_missing_one_is_a_warning(tmp_path):
    __, folders = tree(tmp_path)
    fingerprint(
        folders["7_w90"],
        {
            "bands": str(folders["5_bands"]),
            "pdos": "proj/gone",
            "bulk_scf": "proj/bulk/gone.in",
            "other": "proj/5_bands",  # a key no Wannier90 plot reads
        },
    )
    found = sources_from_fingerprint(folders["7_w90"])
    assert found.bands == folders["5_bands"]
    assert found.pdos is None and found.bulk_scf is None and found.thermo_pw is None
    assert found.warnings == (
        "A pasta proj/gone do fingerprint.md não existe mais",
        "O arquivo proj/bulk/gone.in do fingerprint.md não existe mais",
    )


def test_no_fingerprint_gives_no_sources(tmp_path):
    __, folders = tree(tmp_path)
    assert sources_from_fingerprint(folders["7_w90"]) == Sources()


def test_the_sources_chosen_survive_a_reload_and_a_rename(tmp_path):
    root, folders = tree(tmp_path)
    store = tmp_path / "folders.json"
    memory = FolderMemory(store, root=root)
    chosen = {"bands": folders["5_bands"], "thermo_pw": folders["thermo"]}
    memory.set_sources(folders["7_w90"], chosen)
    stored = json.loads(store.read_text(encoding="utf-8"))["folders"]["proj/7_w90"]["sources"]
    assert stored == {"bands": "../5_bands", "thermo_pw": "../bulk/thermo"}  # relative, as mappings
    assert FolderMemory(store, root=root).sources(folders["7_w90"]) == chosen

    renamed = root / "proj" / "7_wannier"
    folders["7_w90"].rename(renamed)
    memory.rename(folders["7_w90"], renamed)
    moved_bands = root / "proj" / "05_bands"
    folders["5_bands"].rename(moved_bands)
    memory.rename(folders["5_bands"], moved_bands)

    reloaded = FolderMemory(store, root=root)
    assert reloaded.sources(renamed) == {"bands": moved_bands, "thermo_pw": folders["thermo"]}
    assert reloaded.sources(folders["7_w90"]) == {}
    reloaded.set_sources(renamed, {})
    assert FolderMemory(store, root=root).sources(renamed) == {}


# -- spec 114: the user's choice over the fingerprint, the sources left empty, what is asked --------
def test_the_sources_left_empty_are_kept_and_survive_a_rename(tmp_path):
    root, folders = tree(tmp_path)
    store = tmp_path / "folders.json"
    memory = FolderMemory(store, root=root)
    memory.set_sources(folders["7_w90"], {"bands": folders["5_bands"]}, {"thermo_pw", "bands"})
    reloaded = FolderMemory(store, root=root)
    assert reloaded.declined_sources(folders["7_w90"]) == {"thermo_pw"}  # a chosen one is not
    renamed = root / "proj" / "7_wannier"
    folders["7_w90"].rename(renamed)
    reloaded.rename(folders["7_w90"], renamed)
    assert FolderMemory(store, root=root).declined_sources(renamed) == {"thermo_pw"}
    reloaded.set_sources(renamed, {})
    assert FolderMemory(store, root=root).declined_sources(renamed) == frozenset()


def test_a_choice_wins_over_the_fingerprint_and_an_empty_one_hides_it(tmp_path):
    root, folders = tree(tmp_path)
    fingerprint(folders["7_w90"], {"bands": "proj/5_bands", "pdos": "proj/3_pdos"})
    memory = FolderMemory(tmp_path / "folders.json", root=root)
    other = root / "proj" / "6_bands"
    other.mkdir()
    memory.set_sources(folders["7_w90"], {"bands": other}, {"pdos"})
    found = resolve_sources(folders["7_w90"], memory)
    assert found.sources.mapping() == {"bands": other}
    assert found.origins == {"bands": CHOSEN}
    assert found.declined == {"pdos"}
    assert resolve_sources(folders["7_w90"], None).origins == {
        "bands": FINGERPRINT,
        "pdos": FINGERPRINT,
    }


def test_the_plan_asks_for_what_is_unknown_and_not_left_empty(tmp_path):
    proj = wannier_project(tmp_path / "raiz")
    folder = proj / "7_w90"
    result = wannier_result(folder)
    memory = FolderMemory(tmp_path / "folders.json", root=tmp_path / "raiz")
    plan = plan_sources(result, memory)
    assert plan.is_surface and plan.layer_2d  # boltz_2d_dir = z
    assert [row.key for row in plan.rows][-2:] == ["thermo_layer", "bulk_scf"]
    # A slab without thermo_pw; its boltz_2d_dir asks for the layer's thermo_pw (spec 123 R1).
    assert plan.asking == ("bands", "pdos", "thermo_pw", "thermo_layer", "bulk_scf")
    write_fingerprint(folder)
    assert plan_sources(result, memory).asking == ("thermo_layer",)  # thermo_pw gives the bulk
    memory.set_sources(folder, {}, {"thermo_pw", "thermo_layer"})
    assert plan_sources(result, memory).asking == ("bulk_scf",)


def test_the_plan_refuses_a_folder_without_its_grids(tmp_path):
    folder = wannier_project(tmp_path / "raiz") / "7_w90"
    result = wannier_result(folder)
    (folder / "ilite_kappa.dat").unlink()
    with pytest.raises(LoadError, match="_kappa.dat"):
        plan_sources(result, None)


def test_a_chosen_folder_is_checked_by_content(tmp_path):
    proj = wannier_project(tmp_path / "raiz")
    assert check_source("bands", proj / "5_bands") == ""
    assert check_source("pdos", proj / "3_pdos") == ""
    assert check_source("thermo_pw", proj / "thermo") == ""
    assert check_source("bands", proj / "3_pdos") == "3_pdos não é uma pasta de bandas"
    assert check_source("thermo_pw", proj / "5_bands") == "5_bands não tem thermo_control"
    assert check_source("bulk_scf", proj / "5_bands" / "bands.out").endswith(
        "não é uma entrada do pw.x"
    )


def wannier_result(folder):
    (result,) = detect_folder(folder, SniffCache().sniff)
    return result
