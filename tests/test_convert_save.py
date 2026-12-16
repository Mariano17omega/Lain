"""Spec 144 R1, R3, R4: the converted file beside its source, and what is never written."""

import dataclasses
import shutil
from pathlib import Path

import pytest

from convert_helpers import ALAT, IBRAV2, ILITE
from qe_studio.core.calc_create.convert import (
    ConvertError,
    preview_ibrav,
    preview_units,
    read_source,
    save,
)
from qe_studio.core.calc_create.ibrav import convert_to_ibrav
from qe_studio.core.qe.input_edit import InputEditor

from conftest import FIXTURES


@pytest.fixture
def scf(tmp_path) -> Path:
    path = tmp_path / "scf.in"
    path.write_text(ALAT, encoding="utf-8")
    return path


@pytest.fixture
def ilite(tmp_path) -> Path:
    return Path(shutil.copy(FIXTURES / ILITE, tmp_path / "scf-base.in"))


def names(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


# -- the name (R1) ----------------------------------------------------------------------------------
def test_converting_twice_makes_a_second_file_and_leaves_the_original(scf):
    before = scf.read_bytes()
    for expected in ("scf-units.in", "scf-units_2.in", "scf-units_3.in"):
        preview = preview_units(read_source(scf), "angstrom", "crystal")
        assert preview.target == expected
        written = save(preview)
        assert written == scf.with_name(expected)
        assert written.read_text(encoding="utf-8") == preview.text
    assert scf.read_bytes() == before
    assert names(scf.parent) == ["scf-units.in", "scf-units_2.in", "scf-units_3.in", "scf.in"]


def test_a_name_taken_after_the_preview_is_not_overwritten(scf):
    preview = preview_units(read_source(scf), "angstrom", "crystal")
    taken = scf.with_name("scf-units.in")
    taken.write_text("mine")
    assert save(preview).name == "scf-units_2.in"
    assert taken.read_text() == "mine"


def test_the_encoding_of_the_source_is_kept(scf):
    scf.write_bytes(ALAT.replace("keep me", "célula").encode("latin-1"))
    written = save(preview_units(read_source(scf), "bohr", "crystal"))
    assert "célula".encode("latin-1") in written.read_bytes()


# -- the check before writing (R4) ------------------------------------------------------------------
def shifted(text: str) -> str:
    """``text`` with its last atom a little off."""
    editor = InputEditor.from_text(text)
    rows = editor.card_rows("ATOMIC_POSITIONS")
    card = editor.card("ATOMIC_POSITIONS")
    assert rows and card is not None
    label, x, *rest = rows[-1].split()
    rows[-1] = " ".join([label, f"{float(x) + 1e-5:.12f}", *rest])
    assert editor.rewrite_card("ATOMIC_POSITIONS", card.option, rows)
    return editor.text()


@pytest.mark.parametrize("convert", [lambda s: preview_units(s, "bohr", "crystal"), preview_ibrav])
def test_a_text_with_a_moved_atom_is_not_written(ilite, convert):
    preview = convert(read_source(ilite))
    assert preview.can_save
    broken = dataclasses.replace(preview, text=shifted(preview.text))
    with pytest.raises(ConvertError, match="A verificação falhou: desvio máximo"):
        save(broken)
    assert names(ilite.parent) == ["scf-base.in"]


def test_a_source_changed_on_the_disk_is_not_converted(scf):
    preview = preview_units(read_source(scf), "bohr", "crystal")
    scf.write_text(ALAT.replace("30.0", "40.0"), encoding="utf-8")
    with pytest.raises(ConvertError, match=r"scf\.in mudou no disco"):
        save(preview)
    assert names(scf.parent) == ["scf.in"]


def test_a_refused_or_empty_preview_is_not_written(scf):
    read = read_source(scf)
    for preview in (preview_units(read, "alat", "alat"), preview_ibrav(read, 0.5)):
        assert not preview.can_save
        with pytest.raises(ConvertError):
            save(preview)
    assert names(scf.parent) == ["scf.in"]


# -- ibrav = 0 (R3) ---------------------------------------------------------------------------------
def test_the_ilite_gives_the_same_input_as_thermo_pw(ilite):
    preview = preview_ibrav(read_source(ilite))
    assert preview.problem == "" and preview.target == "scf-base-ibrav.in"
    written = save(preview)
    text = written.read_text(encoding="utf-8")
    assert text == convert_to_ibrav(ilite.read_text(encoding="utf-8")).text
    editor = InputEditor.from_text(text)
    assert editor.get("system", "ibrav") == "-13" and editor.get("system", "nat") == "19"
    report = dict(preview.report)
    assert report["Átomos"] == "38 → 19 (2 pontos de rede)"
    assert "C2/m" in report["Grupo espacial"] and "Desvio máximo" in report
    assert any("ibrav = 0 convertido" in note for note in preview.notes)


def test_an_input_with_an_ibrav_or_a_bad_tolerance_says_why(tmp_path):
    path = tmp_path / "si.in"
    path.write_text(IBRAV2)
    preview = preview_ibrav(read_source(path))
    assert preview.problem == "O input já usa ibrav = 2" and not preview.can_save
    path.write_text(ALAT)
    for symprec in (0.0, -1.0, 0.2, float("nan")):
        problem = preview_ibrav(read_source(path), symprec).problem
        assert problem == "A tolerância de simetria deve ser maior que 0 e no máximo 0.1 Å"
