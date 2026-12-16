"""Spec 144 R1: a converted input left beside its source changes neither the plots nor the Resumo of the
folder, until somebody runs it."""

import os
import shutil
from pathlib import Path

import pytest

from qe_studio.core.calc_create.convert import preview_ibrav, preview_units, read_source, save
from qe_studio.core.detection import detect_folder
from qe_studio.core.qe.pairing import without_unrun_copies
from qe_studio.core.qe.summary import summarize

from conftest import FIXTURES, copy_fixture


def found(folder: Path) -> dict[str, dict[str, list[Path]]]:
    return {result.module.kind: result.files for result in detect_folder(folder)}


def convert(path: Path) -> Path:
    """The input converted, as the newest file of its folder."""
    source = read_source(path)
    unit = "bohr" if source.position_unit != "bohr" else "angstrom"
    written = save(preview_units(source, source.cell_unit, unit))
    os.utime(written, (4e9, 4e9))
    return written


@pytest.mark.parametrize(
    ("fixture", "name", "kind", "role"),
    [
        ("al_bands", "al.band.in", "bands", "bands_in"),
        ("si_relax", "si.rel.in", "relax", "relax_in"),
        ("qe71_ilite_thermo", "scf.in", "thermo_pw", "pw_in"),
    ],
)
def test_a_converted_input_takes_no_role(tmp_path, fixture, name, kind, role):
    folder = copy_fixture(fixture, tmp_path)
    os.utime(folder / name, (3e9, 3e9))  # the folder of thermo_pw holds two inputs
    before = found(folder)
    assert before[kind][role] == [folder / name]
    convert(folder / name)
    convert(folder / name)  # ``-units_2.in`` too
    assert found(folder) == before


def test_the_only_input_of_a_relax_is_still_its_input(tmp_path):
    """With another name than the output's, the input is found because it is the only one."""
    shutil.copy(FIXTURES / "si_relax/si.rel.out", tmp_path / "saida.out")
    shutil.copy(FIXTURES / "si_relax/si.rel.in", tmp_path / "entrada.in")
    before = found(tmp_path)
    assert before["relax"]["relax_in"] == [tmp_path / "entrada.in"]
    convert(tmp_path / "entrada.in")
    assert found(tmp_path) == before


def test_the_converted_input_counts_once_it_is_run(tmp_path):
    folder = copy_fixture("al_bands", tmp_path)
    written = convert(folder / "al.band.in")
    shutil.copy(folder / "al.band.out", written.with_suffix(".out"))
    assert found(folder)["bands"]["bands_in"] == [written]


def test_the_summary_of_an_output_does_not_change(tmp_path):
    for name in ("al.scf.in", "al.scf.out"):
        shutil.copy(FIXTURES / "al_bands" / name, tmp_path / name.removeprefix("al."))
    before = summarize(tmp_path / "scf.out")
    convert(tmp_path / "scf.in")
    assert summarize(tmp_path / "scf.out") == before


def test_which_inputs_are_unrun_copies(tmp_path):
    def kept(*names: str) -> list[str]:
        return [path.name for path in without_unrun_copies(tmp_path / name for name in names)]

    assert kept("scf.in", "scf-units.in", "scf-ibrav_3.in") == ["scf.in"]
    assert kept("scf.in", "scf-units.in", "scf-units-ibrav.in") == ["scf.in"]
    assert kept("scf-units.in", "other.in") == ["scf-units.in", "other.in"]  # its source is gone
    assert kept("scf.in", "scf-units.in", "scf-units.out") == [
        "scf.in",
        "scf-units.in",
        "scf-units.out",
    ]
    assert kept("scf.in", "scf-unitsx.in", "scf_2.in") == ["scf.in", "scf-unitsx.in", "scf_2.in"]


def test_an_ibrav_copy_is_one_too(tmp_path):
    folder = copy_fixture("qe71_ilite_thermo", tmp_path)
    before = found(folder)
    written = save(preview_ibrav(read_source(folder / "scf-base.in")))
    os.utime(written, (4e9, 4e9))
    assert found(folder) == before
