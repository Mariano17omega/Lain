"""The readers of what Wannier90 and BoltzWann wrote (spec 113 R1): no Qt.

The fixture is the user's illite (001) slab with MeHg (Wannier90 3.1.0, QE 7.1), trimmed: the four
transport grids on μ every 0.1 eV and ten temperatures, the DOS one row in four, the bands that cross
E_F ± 3 eV.
"""

from __future__ import annotations

import numpy as np
import pytest

from qe_studio.core.qe.wannier90.bands import read_band_dat, read_eig, read_labelinfo
from qe_studio.core.qe.wannier90.boltzwann import (
    COMPONENTS,
    boltz_kind,
    load_boltz,
    read_boltzdos,
    relaxation_time,
)
from qe_studio.core.qe.wannier90.win import read_win

from conftest import FIXTURES

RUN = FIXTURES / "qe71_ilite_wannier"
TEMPERATURES = [50.0, 100.0, 200.0, 300.0, 400.0, 500.0, 600.0, 700.0, 800.0, 900.0]


@pytest.fixture(scope="module")
def win():
    return read_win((RUN / "ilite.win").read_text(encoding="utf-8"))


def test_the_win_gives_the_keys_the_cell_and_the_atoms_in_angstrom(win):
    assert win.num_wann == 147
    assert win.normal == "z"
    assert win.number("dis_froz_min") == pytest.approx(-5.544)
    assert win.number("missing_key") is None
    cell = win.cell()
    assert cell[2] == pytest.approx([-1.960106735, 0.0, 29.913584681])
    labels, positions = win.atoms()
    assert len(labels) == 81 and positions.shape == (81, 3)
    assert labels.count("Hg") == 1 and labels.count("O") == 48
    assert win.kpoints().shape == (25, 3)
    assert win.warnings == ()


def test_bohr_blocks_and_fractional_atoms_become_angstrom():
    text = """num_wann = 4
begin unit_cell_cart
bohr
  10.0 0.0 0.0
  0.0 10.0 0.0
  0.0 0.0 10.0
end unit_cell_cart
begin atoms_frac
  Si 0.0 0.0 0.0
  Si 0.25 0.25 0.25   ! a comment
end atoms_frac
"""
    win = read_win(text)
    bohr = 0.529177210903
    assert win.cell() == pytest.approx(np.eye(3) * 10 * bohr)
    labels, positions = win.atoms()
    assert labels == ("Si", "Si")
    assert positions[1] == pytest.approx([2.5 * bohr] * 3)
    assert win.normal == "no"


def test_a_unicode_minus_outside_comments_is_a_warning():
    text = "num_wann = 4\ndis_win_min = −5.0\n! − in a comment is fine\nfermi = 1\n"
    win = read_win(text)
    assert len(win.warnings) == 1 and "linhas 2" in win.warnings[0]
    with pytest.raises(ValueError, match="dis_win_min"):
        win.number("dis_win_min")


def test_a_missing_block_is_a_clear_error():
    with pytest.raises(ValueError, match="unit_cell_cart"):
        read_win("num_wann = 4\n").cell()


def test_the_boltzwann_files_are_told_apart_by_their_header():
    kinds = {path.name: boltz_kind(path) for path in sorted(RUN.glob("ilite*.dat"))}
    assert kinds == {
        "ilite_band.dat": None,
        "ilite_band.labelinfo.dat": None,
        "ilite_boltzdos.dat": "boltzdos",
        "ilite_elcond.dat": "elcond",
        "ilite_kappa.dat": "kappa",
        "ilite_seebeck.dat": "seebeck",
        "ilite_sigmas.dat": "sigmas",
    }


def test_the_four_grids_share_mu_and_t_and_have_their_columns():
    grids = {kind: load_boltz(RUN / f"ilite_{kind}.dat", n) for kind, n in COMPONENTS.items()}
    seebeck = grids["seebeck"]
    assert seebeck.data.shape == (41, 10, 9)
    assert seebeck.temperature.tolist() == TEMPERATURES
    assert seebeck.mu[0] == pytest.approx(-2.033) and seebeck.mu[-1] == pytest.approx(1.967)
    for kind in ("elcond", "sigmas", "kappa"):
        assert grids[kind].data.shape == (41, 10, 6)
        assert grids[kind].same_grid(seebeck)
    # The first row of the file is (μ, T) = (−2.033, 50): ElCond_xx = 4895.598488.
    assert grids["elcond"].data[0, 0, 0] == pytest.approx(4895.598488)


def test_a_grid_with_other_columns_or_holes_is_refused(tmp_path):
    with pytest.raises(ValueError, match="esperadas 8 colunas, há 11"):
        load_boltz(RUN / "ilite_seebeck.dat", 6)
    rows = (RUN / "ilite_elcond.dat").read_text(encoding="utf-8").splitlines(keepends=True)
    holed = tmp_path / "holed.dat"
    holed.write_text("".join(rows[:-1]), encoding="utf-8")
    with pytest.raises(ValueError, match="não é regular"):
        load_boltz(holed, 6)


def test_the_dos_volume_matches_the_cell_and_tau_is_read(win):
    dos = read_boltzdos(RUN / "ilite_boltzdos.dat")
    assert dos.smearing == pytest.approx(0.03)
    assert dos.volume == pytest.approx(2815.01)
    assert abs(dos.volume - abs(np.linalg.det(win.cell()))) < 0.05
    assert float(dos.dos.sum()) * dos.step == pytest.approx(2 * 147, rel=1e-2)
    assert relaxation_time((RUN / "ilite.wpout").read_text(encoding="utf-8")) == 1.0
    assert relaxation_time("no BoltzWann here") is None


def test_the_wannier90_bands_labels_and_eig():
    bands = read_band_dat(RUN / "ilite_band.dat")
    assert bands.energies.shape == (59, 373)
    assert bands.x[-1] == pytest.approx(1.3002315)
    labels = read_labelinfo(RUN / "ilite_band.labelinfo.dat")
    assert [label.label for label in labels] == ["G", "Z", "C2", "Y2", "G"]
    assert [label.index for label in labels] == [0, 100, 186, 286, 372]  # 0-based
    assert labels[2].k == (-0.5, 0.5, 0.0)
    assert labels[1].x == pytest.approx(bands.x[100])
    eig = read_eig(RUN / "ilite.eig")
    assert eig.shape == (25, 264)
    assert eig[0, 0] == pytest.approx(-115.411912458174)


def test_a_file_of_another_shape_is_not_an_eig_or_bands(tmp_path):
    other = tmp_path / "other.eig"
    other.write_text("1 2\n3 4\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"\.eig"):
        read_eig(other)
    ragged = tmp_path / "ragged_band.dat"
    ragged.write_text("0 1\n1 2\n\n0 3\n", encoding="utf-8")
    with pytest.raises(ValueError, match="pontos k diferentes"):
        read_band_dat(ragged)
