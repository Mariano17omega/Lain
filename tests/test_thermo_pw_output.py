"""The thermo_pw output and the files beside it (spec 110 R1): no Qt.

The fixture is the user's illite bulk run (THERMO_PW 7.1), trimmed. The short outputs written here
follow the ``WRITE`` of the current thermo_pw for what that run does not print.
"""

from __future__ import annotations

import pytest

from qe_studio.core.qe.thermo_pw import (
    J_PER_RY,
    THERMAL_FILE,
    ThermoOutput,
    parse_thermo_output,
    read_debye_thermal,
    read_elastic_file,
)

from conftest import FIXTURES

RUN = FIXTURES / "qe71_ilite_thermo"
OUTPUT = RUN / "scf-thermo.out"
ELASTIC_FILE = RUN / "elastic_constants" / "output_el_cons.dat.g1"


def lines_of(path=OUTPUT) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines(keepends=True)


@pytest.fixture(scope="module")
def result() -> ThermoOutput:
    return parse_thermo_output(lines_of())


def line_of(needle: str, lines: list[str] | None = None) -> int:
    """1-based line of the last line with ``needle``."""
    return max(n for n, line in enumerate(lines or lines_of(), 1) if needle in line)


def test_the_matrices_are_those_of_the_file_thermo_pw_writes(result):
    elastic, compliances = read_elastic_file(ELASTIC_FILE)
    assert result.elastic is not None and result.compliances is not None
    for printed, written in zip(result.elastic, elastic, strict=True):
        assert printed == pytest.approx(written, abs=1e-4)
    for printed, written in zip(result.compliances, compliances, strict=True):
        assert printed == pytest.approx([value * 1000 for value in written], abs=1e-5)
    assert result.elastic[0][0] == 2044.36369 and result.elastic[3][5] == -7.00481
    assert result.compliances[4][4] == 8.17327


def test_the_moduli_with_their_lines(result):
    voigt, reuss, hill = result.voigt, result.reuss, result.hill
    assert voigt is not None and reuss is not None and hill is not None
    assert (voigt.bulk, voigt.young, voigt.shear, voigt.poisson) == (
        806.96348,
        1181.50715,
        470.35391,
        0.25598,
    )
    assert (reuss.bulk, reuss.young, reuss.shear, reuss.poisson) == (
        543.95505,
        651.71036,
        250.59666,
        0.30032,
    )
    assert (hill.bulk, hill.young, hill.shear, hill.poisson) == (
        675.45927,
        916.60875,
        360.47529,
        0.27139,
    )
    assert hill.pugh is None and hill.longitudinal is None  # this version prints neither
    assert result.lines["voigt.bulk"] == line_of("806.96348")
    assert result.lines["reuss.shear"] == line_of("250.59666")
    assert result.lines["hill.poisson"] == line_of("0.27139")


def test_velocities_debye_and_state(result):
    assert result.version == "7.1"
    assert result.atoms_per_cell == 19
    assert result.job_done and result.lines["job_done"] == line_of("JOB DONE")
    assert result.frozen_ions is False and result.pressure_kbar is None
    sound = result.sound
    assert sound is not None and (sound.vp, sound.vb, sound.vg) == (6391.530, 4885.489, 3568.997)
    assert result.unstable == ()
    assert (result.debye_approx, result.debye, result.debye_velocity) == (
        506.888,
        457.482,
        3544.333,
    )
    assert result.lines["sound.vg"] == line_of("Shear         V_G")
    assert result.lines["debye"] == line_of("Debye temperature =")
    assert result.lines["debye_approx"] == line_of("approximate Debye temperature")
    assert result.lines["debye_velocity"] == line_of("Average Debye sound velocity")


def test_the_density_of_the_unstrained_cell(result):
    """Spec 122 R3: "Density of this solid", printed once before the strained cells."""
    assert result.density == 2829.98
    assert result.lines["density"] == line_of("Density of this solid")


def test_each_matrix_row_keeps_its_line(result):
    header = line_of("Elastic constants C_ij (kbar)")
    assert result.lines["elastic"] == header
    assert [result.lines[f"elastic.{i}"] for i in range(1, 7)] == list(
        range(header + 2, header + 8)
    )
    assert result.lines["compliances.1"] == line_of("Elastic compliances") + 2


def test_a_copy_without_the_hill_block(tmp_path):
    lines = lines_of()
    start = line_of("Voigt-Reuss-Hill average of the two", lines) - 1
    del lines[start : start + 6]
    copy = tmp_path / "no_hill.out"
    copy.write_text("".join(lines), encoding="utf-8")
    result = parse_thermo_output(lines_of(copy))
    assert result.hill is None
    assert result.voigt is not None and result.reuss is not None and result.sound is not None


# The layout of the current ``elastic_const.f90``: frozen ions, pressure, Pugh and L.
def matrix(header: str, first: float) -> str:
    rows = "".join(
        f"{i:5d}" + "".join(f"{first if i == j == 1 else 0.0:12.5f}" for j in range(1, 7)) + "\n"
        for i in range(1, 7)
    )
    columns = "    i j=        1" + "".join(f"{j:12d}" for j in range(2, 7))
    return f"     {header} \n{columns}\n{rows}"


NEWER = (
    "     Program THERMO_PW v.7.5 starts on  1Jan2026 at  0: 0: 0 \n"
    + matrix("Elastic constants C_ij (kbar)", 1.0)
    + "\n     Frozen ions\n"
    + "     Estimated pressure (kbar)        -12.50000\n"
    + "     Elastic constants defined from stress-strain\n"
    + matrix("Elastic constants C_ij (kbar)", 2.0)
    + "\n     Frozen ions\n"
    + matrix("Elastic compliances  S_ij (1/Mbar)", 3.0)
    + """
     Voigt-Reuss-Hill average of the two approximations:
     Bulk modulus  B =    100.00000 kbar
     Young modulus E =    200.00000 kbar
     Shear modulus G =     80.00000 kbar
     Longitudinal modulus L =    206.66667 kbar
     Poisson Ratio n =      0.25000
     Pugh Ratio r =         0.80000

     Voigt-Reuss-Hill average; sound velocities:

     The system is unstable for compressional deformations
     Bulk          V_B =     4000.000 m/s
     The system is unstable for shear deformations

     The approximate Debye temperature not available
     Average Debye sound velocity not available
"""
)


def test_the_newer_layout():
    result = parse_thermo_output(NEWER.splitlines(keepends=True))
    assert result.version == "7.5" and not result.job_done
    assert result.elastic is not None and result.elastic[0][0] == 2.0  # the last block wins
    assert result.frozen_ions and result.pressure_kbar == -12.5
    assert result.compliances is not None and result.compliances[0][0] == 3.0
    hill = result.hill
    assert hill is not None and (hill.pugh, hill.longitudinal) == (0.8, 206.66667)
    assert result.voigt is None and result.reuss is None
    sound = result.sound
    assert sound is not None and (sound.vp, sound.vb, sound.vg) == (None, 4000.0, None)
    assert result.unstable == (
        "The system is unstable for compressional deformations",
        "The system is unstable for shear deformations",
    )
    assert result.lines["unstable.1"] == line_of("shear deformations", NEWER.splitlines())
    assert result.debye is None and result.debye_approx is None and result.debye_velocity is None


def test_a_later_block_without_pressure_drops_the_earlier_one():
    text = NEWER + "\n" + matrix("Elastic constants C_ij (kbar)", 4.0)
    result = parse_thermo_output(text.splitlines(keepends=True))
    assert result.elastic is not None and result.elastic[0][0] == 4.0
    assert not result.frozen_ions and result.pressure_kbar is None
    assert "pressure" not in result.lines and "frozen_ions" not in result.lines


def test_columns_that_touch_are_still_six():
    text = matrix("Elastic constants C_ij (kbar)", 1.0).replace(
        "     0.00000     0.00000\n", "     0.00000-12345.67890\n", 1
    )
    result = parse_thermo_output(text.splitlines(keepends=True))
    assert result.elastic is not None and result.elastic[0][5] == -12345.6789


def test_a_cut_matrix_is_not_read():
    cut = matrix("Elastic constants C_ij (kbar)", 1.0).splitlines(keepends=True)[:5]
    result = parse_thermo_output(cut)
    assert result.elastic is None and "elastic" not in result.lines


def test_the_thermal_file():
    thermal = read_debye_thermal(RUN / THERMAL_FILE)
    assert thermal.debye_temperature == 457.482
    assert (thermal.zero_point_ry, thermal.zero_point_kj) == (0.06193, 81.30441)
    assert thermal.temperature[:3] == (1.0, 4.0, 7.0) and thermal.temperature[-1] == 799.0
    first = (thermal.energy[0], thermal.free_energy[0], thermal.entropy[0], thermal.cv[0])
    assert first == (
        0.619344277946e-01,
        0.619344276967e-01,
        0.979403669808e-10,
        0.293829358866e-09,
    )
    at_100 = thermal.temperature.index(100.0)
    assert thermal.cv[at_100] * J_PER_RY == pytest.approx(200.160, abs=1e-3)


@pytest.mark.parametrize(
    "text",
    ["", "1 2 3\n", "# no header values\n 1 2 3 4 5\n", "# Zero point energy: x\n a b c d e\n"],
)
def test_another_format_is_a_value_error(tmp_path, text):
    path = tmp_path / "other.g1"
    path.write_text(text)
    with pytest.raises(ValueError, match="other.g1"):
        read_debye_thermal(path)
    with pytest.raises(ValueError, match="other.g1"):
        read_elastic_file(path)
