"""The Wannier90 tree of the tests (specs 113, 114): the Wannier90 run of the illite slab with MeHg,
its bands and PDOS runs and the bulk's thermo_pw run (the fixtures of specs 107, 110, 112 and 113),
and the ``fingerprint.md`` "Criar cálculo" writes (paths relative to the project's root).

The slab's ``.win`` has ``boltz_2d_dir = z``: the dialog "Pastas do Wannier90" asks for the 2D layer's
thermo_pw folder (spec 123 R1) unless it was left empty before (``decline_layer``)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from conftest import copy_fixture

if TYPE_CHECKING:
    from qe_studio.core.project.folder_memory import FolderMemory

FINGERPRINT = """# Fingerprint do cálculo

| Campo | Valor |
|---|---|
| Tipo de cálculo | Wannier90 (BoltzWann) (`wannier90`) |
| Pasta do cálculo de bandas (`bands`) | `proj/5_bands` |
| Pasta do cálculo de PDOS (`pdos`) | `proj/3_pdos` |
| Pasta do thermo_pw (bulk) (`thermo_pw`) | `proj/thermo` |
"""
BULK_ROW = "| SCF do bulk (`bulk_scf`) | `proj/thermo/scf-base.in` |\n"
FOLDERS = {
    "qe71_ilite_wannier": "7_w90",
    "qe71_ilite_bands": "5_bands",
    "qe71_ilite_pdos": "3_pdos",
    "qe71_ilite_thermo": "thermo",
}
SLAB_FACTOR = 3.0181  # V_supercell / V_material of the example (spec 113 R2.4)


def wannier_project(root: Path) -> Path:
    """``root/proj/{7_w90, 5_bands, 3_pdos, thermo}``; the Wannier90 folder without a fingerprint."""
    proj = root / "proj"
    proj.mkdir(parents=True)
    for fixture, name in FOLDERS.items():
        copy_fixture(fixture, root).rename(proj / name)
    return proj


def write_fingerprint(folder: Path, text: str = FINGERPRINT) -> None:
    (folder / "fingerprint.md").write_text(text, encoding="utf-8")


def decline_layer(memory: FolderMemory, folder: Path) -> None:
    """The 2D layer's thermo_pw folder left empty in the dialog: not asked for again (spec 123 R1)."""
    memory.set_sources(folder, {}, declined=["thermo_layer"])
