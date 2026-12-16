"""Spec 147: the series of a convergence test and the form of its base input, without a script."""

import pytest

from qe_studio.core.calc_create.kpath import KMesh
from qe_studio.core.calc_create.series import (
    EcutSeries,
    number_text,
    parse_meshes,
    sets_cutoff,
    sets_mesh,
    write_cutoff,
    write_mesh,
)
from qe_studio.core.qe.input_edit import InputEditor


def ecuts(*numbers: float) -> list[str]:
    series = EcutSeries(*numbers, 8.0)
    return [series.pair(index)[0] for index in range(series.count)]


def test_the_stop_is_included_when_a_step_lands_on_it():
    assert ecuts(40, 130, 10) == ["40", "50", "60", "70", "80", "90", "100", "110", "120", "130"]
    assert ecuts(40, 125, 10)[-1] == "120"
    assert ecuts(40, 41, 0.1) == ["40", *(f"40.{n}" for n in range(1, 10)), "41"]
    assert ecuts(40, 47.5, 2.5) == ["40", "42.5", "45", "47.5"]
    assert EcutSeries(1, 1e300, 1e-300, 8).count > 1e8  # counted, never listed


def test_the_pairs_and_the_summary():
    assert EcutSeries(40, 130, 10, 8).pair(4) == ("80", "640")
    assert EcutSeries(40, 50, 2.5, 4.5).pair(1) == ("42.5", "191.25")
    assert EcutSeries(40, 130, 10, 8).summary() == "10 cálculos: 40, 50, 60, …, 130 Ry"
    assert EcutSeries(40, 70, 10, 8).summary() == "4 cálculos: 40, 50, 60, 70 Ry"
    assert number_text(320 / 45 * 45) == "320"


def test_meshes_in_the_order_typed():
    meshes, problems = parse_meshes("\n 6  4\t3 \n\n2 1 1 1 0 1\n")
    assert not problems
    assert meshes == [KMesh((6, 4, 3)), KMesh((2, 1, 1), (1, 0, 1))]


@pytest.mark.parametrize(
    "text, problem",
    [
        ("2 2 1\n\n4 4", "Linha 3: use n1 n2 n3 ou n1 n2 n3 s1 s2 s3"),
        ("2 2 1\n4 4 1 0", "Linha 2: use n1 n2 n3"),
        ("2 2 1\n4 4 1.0", "Linha 2: use n1 n2 n3"),
        ("2 2 1\n1_0 4 1", "Linha 2: use n1 n2 n3"),  # int() would take it
        ("2 2 1\n4, 4, 1", "Linha 2: use n1 n2 n3"),
        ("0 2 1\n4 4 1", "Linha 1: n1, n2 e n3 devem ser ao menos 1"),
        ("2 2 1\n4 -4 1", "Linha 2: n1, n2 e n3 devem ser ao menos 1"),
        ("2 2 1\n4 4 1 0 2 0", "Linha 2: os deslocamentos"),
        ("2 2 1\n4 4 1\n2 2 1 0 0 0", "Linha 3: a malha 2 2 1 0 0 0 está repetida"),
        ("2 2 1", "ao menos duas malhas"),
        ("", "ao menos duas malhas"),
    ],
)
def test_a_wrong_line_is_named_by_its_number(text, problem):
    problems = parse_meshes(text)[1]
    assert len(problems) == 1 and problem in problems[0]


@pytest.mark.parametrize(
    "text, found",
    [
        ("&SYSTEM\n  ecutwfc = 40\n/", True),
        ("&SYSTEM nat=2,ECUTWFC=4.0D1 /", True),
        ("&SYSTEM\r\n  ecutwfc = 40\r\n/", True),
        ("&SYSTEM\n  ecutwfc = 40 ! not ecutwfc = 30\n/", True),
        ("&SYSTEM\n  ! ecutwfc = 40\n/", False),
        ("&SYSTEM\n  ecutwfc = 40, ecutwfc = 50\n/", False),
        ("&SYSTEM\n  ecutwfc =\n 40\n/", False),
        ("&SYSTEM\n  ecutwfc = 2*40\n/", False),
        ("&SYSTEM\n  ecutwfc = +40\n/", False),
    ],
)
def test_what_the_script_finds_of_a_cutoff(text, found):
    assert sets_cutoff(text, "ecutwfc") is found


@pytest.mark.parametrize(
    "text, found",
    [
        ("K_POINTS automatic\n4 4 4 0 0 0\n", True),
        ("k_points {Automatic}\n\n! mesh\n 4 4  4 1 1 1 ! dense\r\n", True),
        ("K_POINTS automatic\n4 4 4\n", False),
        ("K_POINTS gamma\n", False),
        ("K_POINTS automatic\n", False),
        ("K_POINTS automatic\n4 4 4 0 0 0\nK_POINTS gamma\n", False),
    ],
)
def test_what_the_script_finds_of_a_mesh(text, found):
    assert sets_mesh(text) is found


@pytest.mark.parametrize(
    "entry",
    ["ecutwfc = 60, ecutwfc = 70,", "ecutwfc = +60", "ecutwfc =\n 60", "", "ecutwfc = 6.0d1 ! Ry"],
)
def test_the_base_always_takes_a_form_the_script_finds(entry):
    editor = InputEditor.from_text(f"&SYSTEM\n  nat = 2\n  {entry}\n  ntyp = 1\n/\n")
    write_cutoff(editor, "ecutwfc", "40")
    assert not editor.issues and sets_cutoff(editor.text(), "ecutwfc")
    assert [editor.get("system", key) for key in ("ecutwfc", "nat", "ntyp")] == ["40", "2", "1"]


@pytest.mark.parametrize(
    "card",
    ["", "K_POINTS gamma\n", "K_POINTS crystal\n1\n0 0 0 1\n", "K_POINTS automatic\n2 2 2\n"],
)
def test_the_base_always_gets_a_mesh(card):
    editor = InputEditor.from_text(f"&SYSTEM\n/\n{card}CELL_PARAMETERS bohr\n1 0 0\n0 1 0\n0 0 1\n")
    write_mesh(editor, KMesh((2, 2, 2)))
    assert sets_mesh(editor.text())
    assert editor.card("K_POINTS").lines == ("2 2 2 0 0 0",)
    assert len(editor.card("CELL_PARAMETERS").lines) == 3
