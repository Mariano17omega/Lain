"""Spec 144 R2, R4: the cell and the positions of a pw.x input in other units, checked."""

import itertools
import re

import numpy as np
import pytest

from convert_helpers import ALAT, BOHR, IBRAV2, ILITE, k_cartesian, source
from qe_studio.core.calc_create.convert import (
    CELL_UNITS,
    NOT_PW,
    POSITION_UNITS,
    ConvertError,
    preview_units,
    read_source,
)
from qe_studio.core.calc_create.convert import check as check_module
from qe_studio.core.calc_create.convert.check import check_units, deviation
from qe_studio.core.qe.input_edit import InputEditor

from conftest import FIXTURES, own_fixtures


def convert(text: str, cell: str, positions: str) -> str:
    preview = preview_units(source(text), cell, positions)
    assert preview.problem == "", preview.problem
    return preview.text


def rows(text: str, card: str) -> list[str]:
    found = InputEditor.from_text(text).card_rows(card)
    assert found is not None
    return found


# -- round trips ------------------------------------------------------------------------------------
def test_a_round_trip_through_every_unit_gives_the_structure_back():
    start = source(ALAT)
    for units in itertools.product(CELL_UNITS, POSITION_UNITS):
        there = convert(ALAT, *units)
        back = source(convert(there, "alat", "alat"))
        assert start.crystal is not None and back.crystal is not None
        assert deviation(start.crystal, back.crystal) < 1e-8, units


def test_every_input_of_the_fixtures_converts_and_passes_the_check():
    seen, converted = set(), 0
    for path in own_fixtures("*.in"):
        read = read_source(path)
        if read.problem == NOT_PW or read.data in seen:
            continue
        seen.add(read.data)
        assert read.problem == "", (path, read.problem)
        for cell in CELL_UNITS if read.ibrav == 0 else ("",):
            preview = preview_units(read, cell, "crystal")
            assert preview.problem == "", (path, cell, preview.problem)
            converted += preview.can_save
    assert converted > 10


# -- alat (R2) --------------------------------------------------------------------------------------
def test_leaving_alat_keeps_the_cartesian_k_points_and_drops_celldm():
    preview = preview_units(source(ALAT), "angstrom", "crystal")
    editor = InputEditor.from_text(preview.text)
    assert editor.keys("system") == ["ibrav", "nat", "ntyp", "ecutwfc"]
    new_alat = 10.0 * np.sqrt(0.5)  # |v1|
    np.testing.assert_allclose(
        k_cartesian(preview.text, new_alat), k_cartesian(ALAT, 10.0), atol=1e-12
    )
    assert rows(preview.text, "K_POINTS")[1].endswith(" 1.0  ! L")
    notes = " ".join(preview.notes)
    assert "celldm(1) removido" in notes and "alat mudou de 10 para 7.071067812 Bohr" in notes
    assert "K_POINTS reescalado" in notes


def test_positions_left_in_alat_follow_the_new_alat():
    preview = preview_units(source(ALAT), "bohr", "alat")
    values = [float(v) for v in rows(preview.text, "ATOMIC_POSITIONS")[1].split()[1:4]]
    np.testing.assert_allclose(values, np.array([0.25, 0.25, -0.25]) / np.sqrt(0.5), atol=1e-11)
    assert "ATOMIC_POSITIONS, K_POINTS" in " ".join(preview.notes)


def test_to_alat_without_a_lattice_parameter_writes_the_length_of_the_first_vector():
    text = convert(ALAT, "bohr", "crystal")
    assert InputEditor.from_text(text).get("system", "celldm(1)") is None
    again = preview_units(source(text), "alat", "crystal")
    assert InputEditor.from_text(again.text).get("system", "celldm(1)") == "7.071067811865"
    assert "celldm(1) = 7.071067811865 escrito" in again.notes[0]


def test_a_in_angstrom_is_the_lattice_parameter_too():
    text = ALAT.replace("celldm(1) = 10.0", f"A = {10.0 * BOHR:.12f}")
    with_a = source(text)
    assert with_a.crystal is not None
    assert with_a.crystal.alat == pytest.approx(10.0 * BOHR, abs=1e-9)
    editor = InputEditor.from_text(convert(text, "bohr", "bohr"))
    assert "a" not in editor.keys("system")


def test_an_additional_k_points_card_follows_alat_and_a_crystal_one_does_not():
    extra = "ADDITIONAL_K_POINTS tpiba\n1\n0.1 0.2 0.3 0.0\n"
    text = convert(ALAT + extra, "angstrom", "crystal")
    first = float(rows(text, "ADDITIONAL_K_POINTS")[1].split()[0])
    assert first == pytest.approx(0.1 * np.sqrt(0.5), abs=1e-11)
    crystal = ALAT.replace("K_POINTS tpiba", "K_POINTS crystal")
    assert rows(convert(crystal, "angstrom", "crystal"), "K_POINTS") == rows(crystal, "K_POINTS")


def test_k_point_rows_past_the_count_are_not_read_and_stay():
    """pw.x reads as many points as the count says: what is left below neither moves nor blocks."""
    text = ALAT.replace("K_POINTS tpiba\n2\n", "K_POINTS tpiba\n1\n")
    found = rows(convert(text, "angstrom", "crystal"), "K_POINTS")
    assert float(found[1].split()[0]) == pytest.approx(0.5 * np.sqrt(0.5), abs=1e-11)
    assert found[2] == rows(text, "K_POINTS")[2]


# -- an omitted unit, ibrav != 0 --------------------------------------------------------------------
def test_an_omitted_unit_is_what_pw_assumes_and_comes_out_written():
    text = ALAT.replace("CELL_PARAMETERS alat", "CELL_PARAMETERS").replace(" {alat}", "")
    read = source(text)
    assert (read.cell_unit, read.position_unit) == ("alat", "alat")
    assert ("Unidade da célula", "alat (não escrita: a que o pw.x assume)") in read.facts()
    converted = convert(text, "alat", "bohr")
    assert "CELL_PARAMETERS alat\n" in converted and "ATOMIC_POSITIONS bohr" in converted
    converted = convert(text, "bohr", "alat")
    assert "CELL_PARAMETERS bohr\n" in converted and "ATOMIC_POSITIONS alat" in converted
    no_alat = source(text.replace(", celldm(1) = 10.0", ""))
    assert no_alat.cell_unit == "bohr"  # no lattice parameter: pw.x takes Bohr


def test_with_an_ibrav_only_the_positions_change():
    read = source(IBRAV2)
    assert read.cell_unit == ""
    preview = preview_units(read, "bohr", "angstrom")  # the cell unit is ignored
    changed = [preview.text.splitlines()[i] for i in preview.changed]
    assert changed == [
        "ATOMIC_POSITIONS angstrom",
        "Si  0.000000000000  0.000000000000  0.000000000000",
        "Si  1.349401887803  1.349401887803  1.349401887803",
    ]
    assert preview.notes == ()
    before, after = IBRAV2.splitlines(), preview.text.splitlines()
    assert [line for i, line in enumerate(after) if i not in preview.changed] == [
        line for i, line in enumerate(before) if i not in preview.changed
    ]


# -- the rest of the input --------------------------------------------------------------------------
def test_comments_flags_and_other_cards_stay_as_written():
    text = convert(ALAT, "alat", "bohr")
    assert "  calculation = 'nscf'   ! keep me\n" in text
    assert "ATOMIC_POSITIONS {bohr}  ! two atoms\n" in text
    first, second = rows(text, "ATOMIC_POSITIONS")
    assert first.endswith("  0 0 0  ! fixed") and len(second.split()) == 4
    assert f"{first}\n! a comment between the rows\n\n{second}\nK_POINTS tpiba\n2\n" in text
    assert rows(text, "CELL_PARAMETERS") == rows(ALAT, "CELL_PARAMETERS")


def test_the_line_ends_stay_as_they_were():
    text = convert(ALAT.replace("\n", "\r\n"), "angstrom", "crystal")
    assert text.count("\r\n") == text.count("\n") > 20


def test_numbers_have_at_least_ten_decimals():
    text = convert(ALAT, "angstrom", "bohr")
    for card, skip in (("CELL_PARAMETERS", 0), ("ATOMIC_POSITIONS", 1)):
        for row in rows(text, card):
            for number in row.split()[skip : skip + 3]:
                assert re.fullmatch(r"-?\d+\.\d{10,}", number), row


def test_no_change_of_unit_is_nothing_to_save():
    preview = preview_units(source(ALAT), "alat", "alat")
    assert not preview.can_save and preview.problem == "" and preview.text == ALAT


def test_a_header_comment_that_names_another_unit_goes_to_its_own_line():
    """pw.x takes the first unit word it finds in the line, in its own order, comments included."""
    text = ALAT.replace(", celldm(1) = 10.0", "").replace(
        "CELL_PARAMETERS alat", "CELL_PARAMETERS bohr ! 1 bohr = 0.529 A"
    )
    preview = preview_units(source(text), "angstrom", "alat")
    assert "! 1 bohr = 0.529 A\nCELL_PARAMETERS angstrom\n" in preview.text
    assert any("foi para a linha de cima" in note for note in preview.notes)
    # crystal comes before alat in pw.x's order: this comment confuses nothing and stays
    text = ALAT.replace("{alat}  ! two atoms", "alat ! was alat")
    assert "ATOMIC_POSITIONS crystal ! was alat\n" in convert(text, "alat", "crystal")


# -- refusals ---------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("ATOMIC_POSITIONS {alat}", "ATOMIC_POSITIONS crystal_sg", "crystal_sg não é suportado"),
        ("ibrav = 0", "space_group = 227, ibrav = 0", "space_group não é suportado"),
        ("celldm(1) = 10.0", "celldm = 10.0, 1.0", "celldm ilegível"),
        ("celldm(1) = 10.0", "celldm(1) = 10.0, A = 5.0", "celldm e A, B, C no mesmo &SYSTEM"),
        ("  Si   0.25  0.25 -0.25", "  Si   1/4 1/4 -1/4", "linha de ATOMIC_POSITIONS ilegível"),
        ("{alat}  ! two atoms", "alat ! not crystal", "cita a unidade crystal"),
        ("K_POINTS tpiba", "CELL_PARAMETERS alat\n1 0 0\n0 1 0\n0 0 1\nK_POINTS", "mais de uma"),
        ("'nscf'", "'cp'", NOT_PW),
    ],
)
def test_what_would_be_read_differently_from_pw_is_refused(old, new, reason):
    assert old in ALAT
    read = source(ALAT.replace(old, new))
    preview = preview_units(read, "angstrom", "crystal")
    assert reason in read.problem and reason in preview.problem and not preview.can_save


def test_a_file_that_is_not_a_pw_input_is_refused(tmp_path):
    for name in ("al_bands/al.scf.out", "al_bands/bands.dat.gnu"):
        assert read_source(FIXTURES / name).problem == NOT_PW
    big = tmp_path / "big.in"
    big.write_bytes(b"&CONTROL\n/\n" + b"!\n" * 1_200_000)
    assert read_source(big).problem == "big.in passa de 2 MB: grande demais para um input"


# -- the check (R4) ---------------------------------------------------------------------------------
def test_the_check_refuses_a_moved_atom_a_moved_vector_and_moved_k_points():
    good = convert(ALAT, "angstrom", "crystal")
    check_units(ALAT, good)
    atom = rows(good, "ATOMIC_POSITIONS")[1]
    vector = rows(good, "CELL_PARAMETERS")[2]
    point = rows(good, "K_POINTS")[2]

    def moved(row: str, by: float = 1e-5) -> str:
        number = re.findall(r"-?\d+\.\d{12}", row)[0]
        return good.replace(row, row.replace(number, f"{float(number) + by:.12f}", 1))

    for text in (moved(atom), moved(vector)):
        with pytest.raises(ConvertError, match=r"desvio máximo \d\.\d\de-0\d Å"):
            check_units(ALAT, text)
    with pytest.raises(ConvertError, match="os pontos k mudaram"):
        check_units(ALAT, moved(point))
    with pytest.raises(ConvertError, match="if_pos"):
        check_units(ALAT, good.replace("  0 0 0  ! fixed", "  1 0 0  ! fixed"))


def test_ase_reads_the_converted_ilite_too_and_its_word_counts(monkeypatch):
    read = read_source(FIXTURES / ILITE)
    preview = preview_units(read, "bohr", "angstrom")
    assert preview.report == (("Verificação", "Lain e ASE leem a mesma estrutura"),)
    monkeypatch.setattr(check_module, "_ase_deviation", lambda *_args: 0.5)
    refused = preview_units(read, "bohr", "angstrom")
    assert refused.problem == "A verificação falhou: desvio máximo 5.00e-01 Å"
    assert not refused.can_save


def test_where_ase_cannot_read_only_the_app_counts():
    preview = preview_units(source(ALAT), "angstrom", "alat")  # ASE wants celldm(1) for alat
    assert preview.can_save and "o ASE não consegue ler" in preview.report[0][1]
