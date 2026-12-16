"""Spec 112 R4: ``num_wann`` from the PDOS folder, the user's ``calc_num_wann.py`` on the outer window,
and the checks of ``check_janelas.py`` on the PDOS NSCF's eigenvalues."""

import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from qe_studio.core.calc_create.wannier.num_wann import (
    THRESHOLD,
    bands_top_checks,
    count_wannier,
    window_checks,
)
from qe_studio.core.calc_create.wannier.sources import (
    OrbitalSeries,
    PdosSource,
    read_pdos_folder,
)
from reference_helpers import needs_reference

from conftest import FIXTURES, copy_fixture

PDOS = FIXTURES / "qe71_ilite_pdos"
OUTER = (-10.533, 4.467)  # dis_win_min, dis_win_max of the user's ilite.win
FROZEN = (-5.544, 0.467)
SCRIPT = (
    Path(__file__).parents[1]
    / "Documentation"
    / "Exemplos_Thermo_PW_e_Wannier90"
    / "scripts"
    / "calc_num_wann.py"
)


@pytest.fixture(scope="module")
def pdos():
    return read_pdos_folder(PDOS)


def test_the_outer_window_of_the_example(pdos):
    count = count_wannier(pdos, OUTER)
    counted = [row for row in count.rows if row.counted]
    assert count.num_wann == 152 and len(counted) == 50 and count.notes == ()
    assert sum(row.multiplicity for row in counted) == count.num_wann
    fractions = [row.fraction for row in count.rows]
    assert fractions == sorted(fractions, reverse=True) and sum(fractions) == pytest.approx(1.0)
    top = count.rows[0]
    assert (top.atom, top.species, top.orbital, top.multiplicity) == (81, "Hg", "wfc#4(d)", 5)
    assert all(row.counted == (row.fraction >= THRESHOLD) for row in count.rows)


def test_the_scripts_window_gives_the_number_of_the_users_win(pdos):
    """``E_F ± 5 eV`` is the script's window: 147, the ``num_wann`` of the user's ``ilite.win``."""
    assert count_wannier(pdos, (pdos.fermi - 5.0, pdos.fermi + 5.0)).num_wann == 147


@needs_reference
def test_the_port_counts_as_the_users_script(tmp_path, pdos):
    folder = copy_fixture("qe71_ilite_pdos", tmp_path)
    done = subprocess.run(
        [sys.executable, "-I", str(SCRIPT)],
        cwd=folder,
        capture_output=True,
        text=True,
        timeout=50,
        check=True,
    )
    suggested = re.search(r"Sugestão de num_wann \(threshold [\d.]+\): (\d+)", done.stdout)
    assert suggested is not None, done.stdout[-500:]
    window = (pdos.fermi - 5.0, pdos.fermi + 5.0)
    assert count_wannier(pdos, window).num_wann == int(suggested.group(1))


def series(atom: int, l: str, values: np.ndarray, energy: np.ndarray, j=None) -> OrbitalSeries:  # noqa: E741
    steps = np.diff(energy) * (values[1:] + values[:-1]) / 2
    return OrbitalSeries(atom, "X", 1, l, j, np.concatenate(([0.0], np.cumsum(steps))))


def test_an_orbital_under_one_percent_does_not_count(tmp_path):
    energy = np.linspace(-5.0, 5.0, 101)
    big, small = np.ones_like(energy), np.full_like(energy, 0.005)
    source = PdosSource(
        tmp_path, energy, (series(1, "p", big, energy), series(2, "d", small, energy))
    )
    count = count_wannier(source, (-5.0, 5.0))
    assert count.num_wann == 3 and [row.counted for row in count.rows] == [True, False]


def test_spin_orbit_and_unknown_orbitals_are_left_out_and_said(tmp_path):
    energy = np.linspace(-5.0, 5.0, 101)
    ones = np.ones_like(energy)
    source = PdosSource(
        tmp_path,
        energy,
        (
            series(1, "s", ones, energy),
            series(2, "p", ones, energy, j=1.5),
            series(3, "g", ones, energy),
        ),
    )
    count = count_wannier(source, (-5.0, 5.0))
    assert count.num_wann == 1 and len(count.rows) == 1
    assert count.notes == (
        "Projeções com spin-órbita ou l desconhecido ficam fora do num_wann (2)",
    )


def test_a_window_without_states_says_so(tmp_path):
    energy = np.linspace(-5.0, 5.0, 101)
    source = PdosSource(tmp_path, energy, (series(1, "s", np.zeros_like(energy), energy),))
    count = count_wannier(source, (-5.0, 5.0))
    assert count.num_wann == 0 and "não tem estados" in count.notes[-1]


def test_the_windows_of_the_example_pass_the_checks(pdos):
    values = dict(zip(("dis_win_min", "dis_win_max"), OUTER, strict=True))
    values.update(zip(("dis_froz_min", "dis_froz_max"), FROZEN, strict=True))
    assert window_checks(pdos.eigenvalues, values, 147) == []


def test_the_checks_find_a_frozen_window_with_too_many_bands(pdos):
    values = {
        "dis_win_min": -20.0,
        "dis_win_max": 4.467,
        "dis_froz_min": -20.0,
        "dis_froz_max": 0.467,
    }
    found = dict(window_checks(pdos.eigenvalues, values, 147))
    assert set(found) == {"num_wann"}
    assert found["num_wann"].startswith("No NSCF da PDOS (nbnd = 264), a janela congelada tem ")
    assert found["num_wann"].endswith("bandas num k-point: mais que num_wann = 147")


def test_the_checks_find_a_short_outer_window_and_a_cut_top(pdos):
    narrow = {"dis_win_min": -1.0, "dis_win_max": 1.0, "dis_froz_min": None, "dis_froz_max": None}
    assert (
        "menos que num_wann = 147" in dict(window_checks(pdos.eigenvalues, narrow, 147))["num_wann"]
    )
    high = {"dis_win_min": -10.0, "dis_win_max": 6.0, "dis_froz_min": None, "dis_froz_max": None}
    top = float(pdos.eigenvalues[:, -1].min())
    assert dict(window_checks(pdos.eigenvalues, high, 147))["dis_win_max"] == (
        f"No NSCF da PDOS (nbnd = 264), a banda mais alta desce a {top:.3f} eV, abaixo de "
        "dis_win_max: a janela externa fica cortada"
    )
    assert window_checks(np.empty((0, 0)), high, 147) == []
    assert window_checks(pdos.eigenvalues, high, None) == []


# -- review: the top band of the bands folder against dis_win_max ----------------------------------
def test_the_bands_folder_warns_when_the_top_band_dips_under_the_outer_window():
    ranges = [(-5.0, -1.0), (0.0, 2.0), (4.0, 7.0)]
    found = dict(bands_top_checks(ranges, 3, 5.0))
    assert found["dis_win_max"].startswith("Na pasta de bandas, a banda 3 (a mais alta do NSCF)")
    assert "4.000 eV" in found["dis_win_max"]
    assert (
        bands_top_checks(ranges, 3, 3.9) == []
    )  # the window ends under the lowest point of band 3
    assert bands_top_checks(ranges, 4, 5.0) == []  # the folder has fewer bands than the NSCF
    assert bands_top_checks(ranges, None, 5.0) == bands_top_checks(ranges, 3, None) == []
