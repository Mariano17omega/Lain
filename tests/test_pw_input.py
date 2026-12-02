import numpy as np
import pytest

from qe_studio.core.qe.pw_input import (
    deduce_program,
    format_kpoint_label,
    fortran_float,
    fortran_list,
    parse_input,
    parse_kpoints,
)

from conftest import FIXTURES


def read(rel: str):
    return parse_input((FIXTURES / rel).read_text())


def test_crystal_b_path_with_labels():
    parsed = read("al_bands/al.band.in")
    assert parsed.program == "pw"
    assert parsed.calculation == "bands"
    kp = parsed.kpoints
    assert kp.mode == "crystal_b" and kp.is_path
    assert kp.labels == ("L", "G", "X", "U", "G")
    assert kp.vertex_indices() == [0, 20, 50, 60, 90]
    assert kp.path_length == 91
    np.testing.assert_allclose(kp.points[2], [-0.5, 0.0, -0.5])


def test_explicit_list_has_no_labels():
    kp = read("si_bands/si.band.in").kpoints
    assert kp.mode == "crystal" and not kp.is_path
    assert len(kp.weights) == 200
    assert set(kp.labels) == {""}


@pytest.mark.parametrize(
    ("rel", "program", "calculation"),
    [
        ("al_bands/bands.in", "bands", None),
        ("al_pdos_flat/al.projwfc.in", "projwfc", None),
        ("al_bands/al.scf.in", "pw", "scf"),
        ("qe731_ni_spin_pdos/ni.nscf.in", "pw", "nscf"),
        ("si_relax/si.rel.in", "pw", "relax"),
    ],
)
def test_program_and_calculation(rel, program, calculation):
    parsed = read(rel)
    assert parsed.program == program
    assert parsed.calculation == calculation


def test_default_calculation_is_scf():
    parsed = parse_input("&control\n prefix='x'\n/\n&system\n ibrav=2\n/\n")
    assert parsed.calculation == "scf"


def test_label_comment_styles():
    kp = parse_kpoints(
        [
            "K_POINTS tpiba_b",
            "4",
            "0.0 0.5 0.0 20   ! Y",
            "0.0 0.0 0.0 20 !Gamma",
            "0.5 0.0 0.0 1 # X",
            "-0.5 -0.5 0.5 1",
        ]
    )
    assert kp.mode == "tpiba_b"
    assert kp.labels == ("Y", "Gamma", "X", "")
    assert kp.vertex_indices() == [0, 20, 40, 41]


def test_a_zero_weight_is_a_jump_of_one_point():
    """``generate_k_along_lines``: weight 0 adds the next vertex, and pw.x counts that point."""
    kp = parse_kpoints(["K_POINTS tpiba_b", "3", "0 0 0 20", "0.5 0 0 0", "0 0.5 0 20"])
    assert kp.vertex_indices() == [0, 20, 21] and kp.path_length == 22


def test_a_card_name_glued_to_its_option_is_no_card():
    """pw.x reads the first word whole: ``K_POINTS{CRYSTAL_B}`` matches no card and is ignored."""
    assert parse_kpoints(["K_POINTS{crystal_b}", "1", "0 0 0 1"]) is None


def test_other_modes():
    assert parse_kpoints(["K_POINTS gamma"]).mode == "gamma"
    auto = parse_kpoints(["K_POINTS (automatic)", "4 4 4 1 1 1"])
    assert auto.mode == "automatic"
    np.testing.assert_allclose(auto.points[0], [4, 4, 4])
    assert parse_kpoints(["ATOMIC_SPECIES", "Si 28 Si.UPF"]) is None


@pytest.mark.parametrize(
    ("raw", "formatted"),
    [
        ("G", r"$\Gamma$"),
        ("Gamma", r"$\Gamma$"),
        ("GAMMA", r"$\Gamma$"),
        ("Y2", "Y$_{2}$"),
        ("T_2", "T$_{2}$"),
        ("X", "X"),
        ("", ""),
        (r"$\Sigma$", r"$\Sigma$"),
    ],
)
def test_format_label(raw, formatted):
    assert format_kpoint_label(raw) == formatted


@pytest.mark.parametrize(
    ("names", "program"),
    [
        (["control", "system"], "pw"),
        (["fcp"], "pw"),
        (["rism"], "pw"),
        (["bands"], "bands"),
        (["projwfc"], "projwfc"),
        (["dos"], "dos"),
        (["control", "dos"], "pw"),
        (["inputpp"], "pp"),
        (["inputpp", "plot"], "pp"),
        (["plot"], None),  # also the header of a bands.x filband file
        (["control", "inputpp"], "pw"),
        (["inputph"], None),
        ([], None),
    ],
)
def test_deduce_program(names, program):
    assert deduce_program(names) == program


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("1d-8", 1e-8),
        ("1.0e-8", 1e-8),
        ("1.E-8", 1e-8),
        ("1.189179909610978E+002", 118.9179909610978),
        (" .5 ", 0.5),
        ("+3", 3.0),
        ("1.", 1.0),
        ("1.0e", None),
        ("10..5", None),
        ("1.0d-", None),
        ("nan", None),
        ("inf", None),
        ("1_0", None),
        ("", None),
    ],
)
def test_fortran_float(text, value):
    assert fortran_float(text) == value


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("0.5", [0.5]),
        ("0.5, 0.3", [0.5, 0.3]),
        (" 0.5   0.3 ", [0.5, 0.3]),
        ("1d-1,2.E0", [0.1, 2.0]),
        ("2*0.5, 0.1", [0.5, 0.5, 0.1]),
        ("0.5,,0.3", [0.5, None, 0.3]),
        ("2*, 0.1", [None, None, 0.1]),
        ("x, 0.1", [None, 0.1]),
    ],
)
def test_fortran_list(text, values):
    assert fortran_list(text) == values


def test_fortran_list_bounds_a_repeat():
    assert len(fortran_list("999999999*0.5")) == 1024
    assert fortran_list("9" * 5000 + "*0.5") == [None]  # beyond what int() accepts: unreadable


@pytest.mark.parametrize(
    ("keys", "program"),
    [
        (["prefix", "outdir", "seedname"], "pw2wannier90"),
        (["wan_mode"], "pw2wannier90"),
        (["write_mmn"], "pw2wannier90"),
        (["plot_num", "seedname"], "pw2wannier90"),
        (["prefix", "outdir", "spin_component", "plot_num"], "pp"),
        ([], "pp"),
    ],
)
def test_deduce_program_reads_the_keys_of_inputpp(keys, program):
    """Spec 107 R1: pw2wannier90.x reads the same ``&INPUTPP`` as pp.x."""
    assert deduce_program(["inputpp"], {"inputpp": keys}) == program


def test_deduce_program_of_thermo_pw():
    assert deduce_program(["input_thermo"]) == "thermo"
