"""Spec 108: an ``ibrav = 0`` pw.x input converted to the ``ibrav`` of its lattice, on its primitive
cell (``core/calc_create/ibrav``). The golden is the ``scf.in`` the user ran in thermo_pw
(``fixtures/qe71_ilite_thermo``): the user's script wrote it from ``scf-base.in``."""

from __future__ import annotations

import contextlib
import math
import re
from types import SimpleNamespace

import numpy as np
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import qe_studio.core.calc_create.ibrav as ibrav_package
from qe_studio.core.calc_create.ibrav import (
    IbravConversion,
    IbravConversionError,
    convert_to_ibrav,
    report_lines,
    symmetry,
    tolerance_scan,
    transform,
)
from qe_studio.core.calc_create.kpath import KMesh
from qe_studio.core.qe.input_edit import InputEditor
from qe_studio.core.qe.lattice import BOHR_ANGSTROM, cell_vectors

from conftest import FIXTURES

ILITE = FIXTURES / "qe71_ilite_thermo"
BASE = (ILITE / "scf-base.in").read_text(encoding="utf-8")
GOLDEN = (ILITE / "scf.in").read_text(encoding="utf-8")
KAOLINITE = FIXTURES / "kao_surface_inputs"
MESH = "K_POINTS automatic\n10 5 5 0 0 0\n"
NO_FIXTURE_CHECK = [HealthCheck.function_scoped_fixture]  # the cache is cleared once per test


@pytest.fixture(autouse=True)
def fresh_cache():
    convert_to_ibrav.cache_clear()
    yield
    convert_to_ibrav.cache_clear()


def ibrav0_input(cell, labels, frac, kpoints="K_POINTS automatic\n4 4 4 0 0 0\n") -> str:
    species = list(dict.fromkeys(labels))
    rows = "".join("  {:.12f} {:.12f} {:.12f}\n".format(*row) for row in np.asarray(cell))
    atoms = "".join(
        "{} {:.12f} {:.12f} {:.12f}\n".format(label, *xyz)
        for label, xyz in zip(labels, np.asarray(frac, float), strict=True)
    )
    return (
        f"&SYSTEM\n  ibrav = 0\n  nat = {len(labels)}\n  ntyp = {len(species)}\n/\n"
        + "ATOMIC_SPECIES\n"
        + "".join(f"{name} 1.0 {name}.UPF\n" for name in species)
        + "CELL_PARAMETERS angstrom\n"
        + rows
        + "ATOMIC_POSITIONS crystal\n"
        + atoms
        + kpoints
    )


def positions(text: str) -> tuple[list[str], np.ndarray]:
    lines = InputEditor.from_text(text).card("ATOMIC_POSITIONS").lines
    return [line.split()[0] for line in lines], np.array(
        [[float(v) for v in line.split()[1:4]] for line in lines]
    )


def block(text: str, name: str) -> list[str]:
    """The lines of a namelist, from ``&NAME`` to its ``/``."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip().upper() == f"&{name}")
    end = next(i for i in range(start, len(lines)) if lines[i].strip() == "/")
    return lines[start : end + 1]


def flagged(flags) -> str:
    editor = InputEditor.from_text(BASE)
    rows = editor.card_rows("ATOMIC_POSITIONS") or []
    editor.replace_card_rows("ATOMIC_POSITIONS", [f"{r}  {flags(i)}" for i, r in enumerate(rows)])
    return editor.text()


def without_card(text: str, name: str) -> str:
    editor = InputEditor.from_text(text)
    editor.remove_card(name)
    return editor.text()


def ilite_frames():
    """The pieces of the ilite's conversion: structure, QE cell, new alat (Å) and rotation."""
    structure = symmetry.read_structure(InputEditor.from_text(BASE))
    found = symmetry.dataset(structure, 1e-3)
    ibrav, celldm = symmetry.bravais(found)
    lattice = symmetry.primitive(structure, 1e-3)[0]
    qe = cell_vectors(ibrav, [celldm[0] / BOHR_ANGSTROM, *celldm[1:]]) * BOHR_ANGSTROM
    matrix = transform.integer_matrix(lattice, qe)
    return structure, found, matrix, lattice, qe, celldm[0]


# -- R1/R2: the API and the golden ------------------------------------------------------------
def test_the_ilite_becomes_the_input_the_user_ran():
    c = convert_to_ibrav(BASE)
    assert isinstance(c, IbravConversion)
    assert (c.ibrav, c.space_group, c.space_group_number) == (-13, "C2/m", 12)
    expected = {1: 9.8702104707, 2: 1.7249371088, 3: 1.9347745448, 5: -0.1955500516}
    assert c.celldm == pytest.approx([expected.get(i, 0.0) for i in range(1, 7)], abs=1e-9)
    assert (c.nat_before, c.nat_after, c.lattice_points) == (38, 19, 2)
    new, golden = InputEditor.from_text(c.text), InputEditor.from_text(GOLDEN)
    for key in ("ibrav", "nat", "nbnd", *(f"celldm({i})" for i in range(1, 7))):
        assert new.get("system", key) == golden.get("system", key), key
    (labels, frac), (gold_labels, gold_frac) = positions(c.text), positions(GOLDEN)
    assert labels == gold_labels
    assert np.abs(frac - gold_frac).max() < 1e-9
    assert new.card_rows("K_POINTS") == golden.card_rows("K_POINTS") == ["10 10 5 0 0 0"]
    assert (c.kmesh_before, c.kmesh_after) == (KMesh((10, 5, 5)), KMesh((10, 10, 5)))
    assert new.card("CELL_PARAMETERS") is None
    assert c.max_deviation == pytest.approx(1.52e-5, abs=1e-7)
    assert "nbnd 130 → 65 (÷ 2); confira se há bandas vazias suficientes" in c.notes
    assert "monoclínica base-centrada (eixo único b)" in c.notes[0]


def test_the_rest_of_the_input_stays_as_written():
    text = convert_to_ibrav(BASE).text
    assert block(text, "CONTROL") == block(BASE, "CONTROL")
    assert block(text, "ELECTRONS") == block(BASE, "ELECTRONS")
    species = InputEditor.from_text(text).card_rows("ATOMIC_SPECIES")
    assert species == InputEditor.from_text(BASE).card_rows("ATOMIC_SPECIES")
    cell_lines = re.compile(r"\s*(ibrav|nat|nbnd|celldm)\b")
    old = [line for line in block(BASE, "SYSTEM") if not cell_lines.match(line)]
    assert [line for line in block(text, "SYSTEM") if not cell_lines.match(line)] == old


def test_the_comments_written_hold_only_symbols_and_numbers():
    text = convert_to_ibrav(BASE).text
    assert block(text, "SYSTEM")[1:7] == [
        "  ibrav = -13   ! C2/m (12), symprec 0.001 A",
        "  celldm(1) = 9.8702104707   ! a = 5.2230904479 A",
        "  celldm(2) = 1.7249371088   ! b/a",
        "  celldm(3) = 1.9347745448   ! c/a",
        "  celldm(5) = -0.1955500516   ! cos(ac)",
        "  nat = 19   ! 38/2",
    ]
    assert text.isascii()


def test_report_lines_of_the_ilite():
    assert dict(report_lines(convert_to_ibrav(BASE))) == {
        "Grupo espacial": "C2/m (12), symprec 0.001 Å",
        "Rede (ibrav)": "-13: monoclínica base-centrada (eixo único b)",
        "celldm": "(1) 9.8702104707, (2) 1.7249371088, (3) 1.9347745448, (5) -0.1955500516",
        "Átomos": "38 → 19 (2 pontos de rede)",
        "Volume por átomo": "12.272586 Å³",
        "Desvio máximo": "1.52e-05 Å",
        "K_POINTS": "10 5 5 → 10 10 5 (densidade 470.0 → 470.0 pontos/Å⁻³)",
    }


def test_the_second_call_with_the_same_text_does_not_compute_again(monkeypatch):
    calls = []
    real = ibrav_package.dataset
    monkeypatch.setattr(ibrav_package, "dataset", lambda *args: calls.append(args) or real(*args))
    first = convert_to_ibrav(BASE)
    assert len(calls) == 1
    assert convert_to_ibrav(BASE) is first
    assert len(calls) == 1


# -- R2.7: refusals, and only one kind of exception --------------------------------------------
def test_an_input_already_converted_is_refused():
    with pytest.raises(IbravConversionError, match=r"O input já usa ibrav = -13"):
        convert_to_ibrav(convert_to_ibrav(BASE).text)


REFUSED = {
    "space_group": (
        BASE.replace("  ntyp = 4\n", "  ntyp = 4\n  space_group = 12\n"),
        "space_group",
    ),
    "crystal_sg": (
        BASE.replace("ATOMIC_POSITIONS crystal", "ATOMIC_POSITIONS crystal_sg"),
        "crystal_sg",
    ),
    "constraints": (BASE + "CONSTRAINTS\n1\ndistance 1 2 2.0\n", "cartão CONSTRAINTS"),
    "forces": (BASE + "ATOMIC_FORCES\n" + "Al 0 0 0\n" * 38, "cartão ATOMIC_FORCES"),
    "hubbard_v": (BASE + "HUBBARD {ortho-atomic}\nV O-2p Al-3p 1 2 1.0\n", "HUBBARD com termos V"),
    "partial_if_pos": (flagged(lambda i: "0 0 1"), "if_pos parciais"),
    "equivalent_if_pos": (flagged(lambda i: "0 0 0" if i == 0 else "1 1 1"), "if_pos diferentes"),
}


@pytest.mark.parametrize(("text", "reason"), REFUSED.values(), ids=REFUSED.keys())
def test_what_cannot_be_carried_is_refused(text, reason):
    with pytest.raises(IbravConversionError, match=re.escape(reason)):
        convert_to_ibrav(text)


def test_uniform_if_pos_goes_to_every_new_atom():
    rows = InputEditor.from_text(convert_to_ibrav(flagged(lambda i: "0 0 0")).text).card_rows(
        "ATOMIC_POSITIONS"
    )
    assert len(rows) == 19 and all(row.endswith("  0 0 0") for row in rows)


def test_additional_k_points_are_copied_with_a_note():
    extra = "ADDITIONAL_K_POINTS tpiba_b\n2\n0.0 0.0 0.0 10\n0.5 0.0 0.0 1\n"
    c = convert_to_ibrav(BASE + extra)
    assert c.text.endswith(extra)
    assert "ADDITIONAL_K_POINTS copiado sem conversão: revise" in c.notes


def test_a_text_that_fails_the_check_is_not_returned(monkeypatch):
    real = ibrav_package.position_rows

    def moved(labels, frac, flags):
        frac = frac.copy()
        frac[0, 0] += 0.01  # 0.05 Å: far beyond the tolerance
        return real(labels, frac, flags)

    monkeypatch.setattr(ibrav_package, "position_rows", moved)
    with pytest.raises(IbravConversionError, match="A verificação falhou: desvio máximo"):
        convert_to_ibrav(BASE)


BAD = {
    "empty": "",
    "prose": "não é um input",
    "no_cell": without_card(BASE, "CELL_PARAMETERS"),
    "no_species": without_card(BASE, "ATOMIC_SPECIES"),
    "zero_volume": BASE.replace("   0.000000000   9.009502536", "   5.223083622   0.000000000"),
    "unknown_label": BASE.replace("Al            0.0000000000        0.3375", "Xx 0.0 0.3375"),
    "bad_number": BASE.replace("0.3375223214", "0.33x5223214"),
    "bad_mesh": BASE.replace("10 5 5 0 0 0", "10 5"),
    "bad_nbnd": BASE.replace("nbnd = 130", "nbnd = many"),
}


@pytest.mark.parametrize("text", BAD.values(), ids=BAD.keys())
def test_an_invalid_input_raises_only_the_conversion_error(text):
    with pytest.raises(IbravConversionError):
        convert_to_ibrav(text)


LINES = BASE.splitlines()


@settings(max_examples=30, suppress_health_check=NO_FIXTURE_CHECK)
@given(
    st.lists(
        st.tuples(
            st.integers(0, len(LINES) - 1),
            st.sampled_from(["", "x", "/", "&SYSTEM", "K_POINTS gamma", "1 2", "Al 0 0", "nat=3"]),
        ),
        max_size=4,
    )
)
def test_a_damaged_input_raises_only_the_conversion_error(edits):
    lines = list(LINES)
    for index, replacement in edits:
        lines[index] = replacement
    with contextlib.suppress(IbravConversionError):  # any other exception fails the test
        convert_to_ibrav("\n".join(lines))


# -- R2.8: every lattice of the table comes back with its celldm ---------------------------------
# (ibrav, celldm with celldm(1) in Bohr, basis in crystal coordinates of QE's primitive vectors).
# Each celldm is already spglib's standard (reduced) choice, and each basis keeps the full symmetry
# of its lattice, so the conversion must give back the same numbers.
LATTICES = [
    (1, (7.0,), [("Cs", (0, 0, 0)), ("Cl", (0.5, 0.5, 0.5))]),
    (2, (10.2,), [("Zn", (0, 0, 0)), ("S", (0.25, 0.25, 0.25))]),
    (3, (6.0,), [("Fe", (0, 0, 0))]),
    (4, (5.0, 0, 1.63), [("Mg", (1 / 3, 2 / 3, 0.25)), ("Mg", (2 / 3, 1 / 3, 0.75))]),
    (5, (9.0, 0, 0, 0.3), [("As", (0, 0, 0))]),
    (6, (7.0, 0, 1.4), [("X", (0, 0, 0))]),
    (7, (7.0, 0, 1.4), [("X", (0, 0, 0))]),
    (8, (7.0, 1.2, 1.5), [("X", (0, 0, 0))]),
    (9, (7.0, 1.3, 1.5), [("X", (0, 0, 0))]),
    (91, (7.0, 1.3, 1.5), [("X", (0, 0, 0)), ("Y", (0, 0.7, 0.3))]),  # Amm2: Y on the polar c axis
    (10, (7.0, 1.2, 1.5), [("X", (0, 0, 0))]),
    (11, (7.0, 1.2, 1.5), [("X", (0, 0, 0))]),
    (-12, (7.0, 1.2, 1.5, 0, -0.2), [("X", (0, 0, 0))]),
    (-13, (7.0, 1.7, 1.9, 0, -0.2), [("X", (0, 0, 0))]),
    (14, (7.0, 1.1, 1.3, 0.1, 0.2, 0.3), [("X", (0, 0, 0))]),
]
SUPERCELL = np.array([[2, 2, 0], [0, 1, 0], [0, 0, 1]])  # 2×1×1 with a shear: det 2


def rotation_matrix(q) -> np.ndarray:
    w, x, y, z = np.asarray(q, float) / np.linalg.norm(q)
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


def lattice_input(ibrav, celldm, basis, turn=None) -> str:
    """The lattice as an ``ibrav = 0`` input; with ``turn``, its 2×1×1 supercell turned."""
    qe = cell_vectors(ibrav, celldm) * BOHR_ANGSTROM
    labels = [label for label, __ in basis]
    frac = np.array([xyz for __, xyz in basis], float)
    if turn is None:
        return ibrav0_input(qe, labels, frac)
    big = SUPERCELL @ qe
    cartesian = np.vstack([frac @ qe, frac @ qe + qe[0]])  # v1 is not a vector of the supercell
    return ibrav0_input(big @ turn.T, labels * 2, (cartesian @ np.linalg.inv(big)) % 1.0)


def assert_same_lattice(c: IbravConversion, ibrav: int, celldm) -> None:
    assert c.ibrav == ibrav
    wanted = [*celldm, 0, 0, 0, 0, 0][:6]
    for i in symmetry.CELLDM_INDEX[ibrav]:
        assert c.celldm[i - 1] == pytest.approx(wanted[i - 1], abs=1e-6), i
    assert c.max_deviation < 1e-6


@pytest.mark.parametrize("supercell", [False, True], ids=["cell", "turned_supercell"])
@pytest.mark.parametrize(("ibrav", "celldm", "basis"), LATTICES, ids=[str(c[0]) for c in LATTICES])
def test_every_lattice_comes_back_with_its_celldm(ibrav, celldm, basis, supercell):
    turn = rotation_matrix((0.9, 0.2, -0.3, 0.25)) if supercell else None
    c = convert_to_ibrav(lattice_input(ibrav, celldm, basis, turn))
    assert_same_lattice(c, ibrav, celldm)
    n = len(basis)
    expected = (2 * n, n, 2) if supercell else (n, n, 1)
    assert (c.nat_before, c.nat_after, c.lattice_points) == expected


@settings(max_examples=15, suppress_health_check=NO_FIXTURE_CHECK)
@given(
    st.lists(st.floats(-1, 1), min_size=4, max_size=4).filter(
        lambda q: sum(v * v for v in q) > 0.01
    ),
    st.sampled_from([lattice for lattice in LATTICES if lattice[0] in (-13, 14)]),
)
def test_any_turn_of_the_cell_comes_back_the_same(quaternion, lattice):
    ibrav, celldm, basis = lattice
    assert_same_lattice(
        convert_to_ibrav(lattice_input(ibrav, celldm, basis, rotation_matrix(quaternion))),
        ibrav,
        celldm,
    )


def test_without_std_rotation_matrix_the_polar_form_gives_the_same_turn():
    structure, found, matrix, lattice, qe, __ = ilite_frames()
    old = SimpleNamespace(
        std_lattice=found.std_lattice, transformation_matrix=found.transformation_matrix
    )
    turn = transform.rotation(found, matrix, lattice, qe, structure.cell)
    assert np.abs(turn - transform.rotation(old, matrix, lattice, qe, structure.cell)).max() < 1e-12
    assert np.abs(turn @ turn.T - np.eye(3)).max() < 1e-12
    assert np.linalg.det(turn) == pytest.approx(1.0)


# -- R3: k-points --------------------------------------------------------------------------------
def density_ratio(c: IbravConversion) -> float:
    """New over old k density: the old cell is ``lattice_points`` times the new one."""
    assert c.kmesh_before is not None and c.kmesh_after is not None
    return c.kmesh_after.count / (c.kmesh_before.count * c.lattice_points)


def test_the_ilite_mesh_keeps_its_density_without_the_rule():
    c = convert_to_ibrav(BASE)
    assert density_ratio(c) == pytest.approx(1.0)
    assert not any(note.startswith("K_POINTS") for note in c.notes)


def test_the_slab_mesh_never_loses_more_than_5_percent():
    c = convert_to_ibrav((KAOLINITE / "scf-kaolinite-slab-001.in").read_text(encoding="utf-8"))
    assert (c.ibrav, c.kmesh_before, c.kmesh_after) == (14, KMesh((6, 4, 1)), KMesh((7, 7, 1)))
    assert density_ratio(c) >= 0.95
    note = next(note for note in c.notes if note.startswith("K_POINTS automatic"))
    assert note.startswith("K_POINTS automatic 6 4 1 → 7 7 1: a proporção daria 6 6 1")
    assert "pontos/Å⁻³" in note and "Å⁻¹" in note


def test_the_bulk_kaolinite_mesh():
    c = convert_to_ibrav((KAOLINITE / "scf-kaolinite.in").read_text(encoding="utf-8"))
    assert (c.ibrav, c.nat_after, c.kmesh_after) == (14, 17, KMesh((7, 7, 4)))
    assert density_ratio(c) >= 1.0


def test_a_shifted_mesh_keeps_its_shift_with_a_note():
    c = convert_to_ibrav(BASE.replace("10 5 5 0 0 0", "10 5 5 1 1 1"))
    assert c.kmesh_after == KMesh((10, 10, 5), (1, 1, 1))
    assert any("deslocada" in note for note in c.notes)


def test_gamma_stays_with_a_note_on_a_smaller_cell():
    c = convert_to_ibrav(BASE.replace(MESH, "K_POINTS gamma\n"))
    assert InputEditor.from_text(c.text).card("K_POINTS").option == "gamma"
    assert c.kmesh_after is None
    assert "K_POINTS gamma numa célula menor equivale a uma malha mais grossa" in c.notes


@pytest.mark.parametrize("card", [MESH, "K_POINTS gamma\n"], ids=["automatic", "gamma"])
def test_a_given_mesh_is_used_as_it_is(card):
    c = convert_to_ibrav(BASE.replace(MESH, card), kmesh=KMesh((4, 4, 2)))
    k = InputEditor.from_text(c.text)
    assert (k.card("K_POINTS").option, k.card_rows("K_POINTS")) == ("automatic", ["4 4 2 0 0 0"])
    assert c.kmesh_after == KMesh((4, 4, 2))


@pytest.mark.parametrize("option", ["crystal_b", "tpiba_b", "crystal", "tpiba"])
def test_a_k_list_converted_and_back_gives_the_same_points(option):
    structure, found, matrix, lattice, qe, alat = ilite_frames()
    turn = transform.rotation(found, matrix, lattice, qe, structure.cell)
    k = np.array([[0, 0, 0], [0.5, 0, 0], [0.5, 0.5, 0], [0.1, -0.2, 0.3]])
    new = transform.convert_kpoints(k, option, structure.cell, structure.alat, qe, alat, turn)
    back = transform.convert_kpoints(new, option, qe, alat, structure.cell, structure.alat, turn.T)
    assert np.abs(back - k).max() < 1e-8


def test_a_band_path_keeps_its_labels_weights_and_cartesian_lengths():
    path = "K_POINTS crystal_b\n3\n0.0 0.0 0.0 20 ! G\n0.5 0.0 0.0 20 ! X\n0.5 0.5 0.0 1 ! M\n"
    c = convert_to_ibrav(BASE.replace(MESH, path))
    editor = InputEditor.from_text(c.text)
    rows = editor.card_rows("K_POINTS") or []
    assert rows[0] == "3"
    assert [row.split()[3:] for row in rows[1:]] == [
        ["20", "!", "G"],
        ["20", "!", "X"],
        ["1", "!", "M"],
    ]
    old = np.array([[0, 0, 0], [0.5, 0, 0], [0.5, 0.5, 0]]) @ (
        2 * np.pi * np.linalg.inv(symmetry.read_structure(InputEditor.from_text(BASE)).cell).T
    )
    qe = cell_vectors(c.ibrav, c.celldm) * BOHR_ANGSTROM
    new = np.array([[float(v) for v in row.split()[:3]] for row in rows[1:]])
    new = new @ (2 * np.pi * np.linalg.inv(qe).T)
    assert np.abs(np.linalg.norm(new, axis=1) - np.linalg.norm(old, axis=1)).max() < 1e-8
    assert any(note.startswith("K_POINTS crystal_b: mesmos k cartesianos") for note in c.notes)


# -- R4: tolerance -------------------------------------------------------------------------------
def test_the_tolerance_scan_of_the_ilite():
    groups = tolerance_scan(BASE)
    assert [(g.symprec, g.space_group, g.number, g.ibrav, g.nat) for g in groups] == [
        (1e-5, "P2/m", 10, -12, 38),
        (1e-4, "C2/m", 12, -13, 19),
        (1e-3, "C2/m", 12, -13, 19),
        (1e-2, "C2/m", 12, -13, 19),
        (1e-1, "C2/m", 12, -13, 19),
    ]
    assert convert_to_ibrav(BASE).tolerance_groups == groups


def test_the_tolerance_note_appears_when_a_tenth_of_symprec_finds_another_group():
    # At 1e-3 a tenth (1e-4) finds C2/m too; at 1e-4 a tenth (1e-5) finds P2/m.
    assert not any("tolerância" in note for note in convert_to_ibrav(BASE).notes)
    low = convert_to_ibrav(BASE, symprec=1e-4)
    assert low.ibrav == -13
    assert any(
        note.startswith(
            "A simetria depende da tolerância: P2/m com symprec 1e-05 Å, C2/m com 0.0001 Å"
        )
        for note in low.notes
    )


def test_a_slightly_deformed_cubic_cell_gets_the_tolerance_note():
    a = 4.1
    c = convert_to_ibrav(
        ibrav0_input(np.diag([a, a, a + 5e-4]), ["Cs", "Cl"], [[0] * 3, [0.5] * 3])
    )
    assert (c.ibrav, c.space_group) == (1, "Pm-3m")
    assert c.celldm[0] * BOHR_ANGSTROM == pytest.approx(a, abs=1e-3)
    assert any("P4/mmm com symprec 0.0001 Å, Pm-3m com 0.001 Å" in note for note in c.notes)
    assert math.isclose(c.symprec, 1e-3)


@pytest.mark.parametrize("symprec", [-1.0, 0.0, 0.11, 1.5, 2.0, float("nan"), float("inf")])
def test_a_tolerance_out_of_range_never_reaches_spglib(monkeypatch, symprec):
    """Spec 109: spglib 2.8 kills the process with some of these."""

    def spglib(*_args, **_kwargs):
        raise AssertionError("spglib was called")

    monkeypatch.setattr(symmetry, "_spglib_call", spglib)
    with pytest.raises(IbravConversionError, match="no máximo 0.1 Å"):
        convert_to_ibrav(BASE, symprec)


# -- the keys that name the old axes or origin (``ibrav/frame.py``) -----------------------------------
def slab(heights, control="", system="", tail="", sides=(4.0, 4.0, 20.0), axis=2) -> str:
    """Atoms of one species at ``heights`` along ``axis`` of a right-angled cell, with more keys."""
    frac = np.zeros((len(heights), 3))
    frac[:, axis] = heights
    text = ibrav0_input(np.diag(sides), ["Al"] * len(heights), frac)
    text = text.replace("  ibrav = 0\n", f"  ibrav = 0\n{system}")
    return f"&CONTROL\n{control}/\n{text.replace('ATOMIC_SPECIES', tail + 'ATOMIC_SPECIES', 1)}"


FIELD = {"control": "  tefield = .true.\n  dipfield = .true.\n"}
RAMP = "  edir = 3\n  emaxpos = 0.9\n  eopreg = 0.05\n"
CENTRED, OFF_CENTRE = (0.4, 0.6), (0.2, 0.4)  # the conversion moves only the second one's origin
ON_ITS_SIDE = {"sides": (20.0, 3.0, 4.0), "axis": 0}  # the long axis is a: the conversion turns it


def test_a_dipole_field_stays_when_its_axis_and_origin_do():
    text = convert_to_ibrav(slab(CENTRED, **FIELD, system=RAMP)).text
    assert "emaxpos = 0.9" in text and "edir = 3" in text
    _labels, frac = positions(text)
    assert sorted(frac[:, 2]) == pytest.approx(CENTRED)


@pytest.mark.parametrize(
    "text",
    [
        slab(OFF_CENTRE, **FIELD, system=RAMP),
        slab(CENTRED, **FIELD, system=RAMP.replace("3", "1"), **ON_ITS_SIDE),
        slab(CENTRED, **FIELD, **ON_ITS_SIDE),  # pw.x's default is edir = 1
    ],
    ids=["origin", "axis", "default axis"],
)
def test_a_dipole_field_the_conversion_would_misplace_is_refused(text):
    with pytest.raises(IbravConversionError, match="tefield"):
        convert_to_ibrav(text)


def test_an_unreadable_edir_is_refused():
    with pytest.raises(IbravConversionError, match="edir deve ser"):
        convert_to_ibrav(slab(CENTRED, **FIELD, system="  edir = 4\n"))


def test_a_field_switched_off_does_not_matter():
    off = "  tefield = .false.\n  gate = .false.\n"
    assert convert_to_ibrav(slab(OFF_CENTRE, control=off, system=RAMP)).nat_after == 2


def test_a_gate_and_a_berry_field_are_refused_when_they_would_move():
    gate, berry = "  gate = .true.\n", "  lelfield = .true.\n"
    assert convert_to_ibrav(slab(CENTRED, control=gate)).nat_after == 2
    with pytest.raises(IbravConversionError, match="gate"):
        convert_to_ibrav(slab(OFF_CENTRE, control=gate))
    assert convert_to_ibrav(slab(OFF_CENTRE, control=berry)).nat_after == 2  # the origin is free
    with pytest.raises(IbravConversionError, match="lelfield"):
        convert_to_ibrav(slab(CENTRED, control=berry, **ON_ITS_SIDE))


def test_cell_dofree_and_the_angles_get_a_note_when_the_axes_change():
    def notes(dofree="2Dxy", soc=".true.", **cell):
        return " ".join(
            convert_to_ibrav(
                slab(
                    CENTRED,
                    system=f"  lspinorb = {soc}\n  angle1(1) = 90\n",
                    tail=f"&CELL\n  cell_dofree = '{dofree}'\n/\n",
                    **cell,
                )
            ).notes
        )

    turned = notes(**ON_ITS_SIDE)
    assert "cell_dofree = '2Dxy'" in turned and "angle1/angle2" in turned
    plain = notes(dofree="all", soc=".false.", **ON_ITS_SIDE)
    assert "cell_dofree" not in plain and "angle1" not in plain
    same = notes()
    assert "cell_dofree" not in same and "angle1" not in same
