"""Spec 142 R2: the projections of the ``.win`` from the orbitals of the PDOS, by species."""

import numpy as np
import pytest

from qe_studio.core.calc_create.wannier.num_wann import count_wannier
from qe_studio.core.calc_create.wannier.orbitals import has_spin_orbit, species_projections
from qe_studio.core.calc_create.wannier.sources import OrbitalSeries, PdosSource, read_pdos_folder

from conftest import FIXTURES

OUTER = (-10.533, 4.467)  # dis_win_min, dis_win_max of the user's ilite.win


@pytest.fixture(scope="module")
def pdos():
    return read_pdos_folder(FIXTURES / "qe71_ilite_pdos")


def series(atom, species, wfc, l, values, energy, j=None):  # noqa: E741
    steps = np.diff(energy) * (values[1:] + values[:-1]) / 2
    return OrbitalSeries(atom, species, wfc, l, j, np.concatenate(([0.0], np.cumsum(steps))))


ENERGY = np.linspace(-5.0, 5.0, 101)
ONES, TINY = np.ones_like(ENERGY), np.full_like(ENERGY, 1e-4)


def source(tmp_path, *found):
    return PdosSource(tmp_path, ENERGY, tuple(found))


def test_the_slab_gives_one_row_per_species_and_orbital(pdos):
    count = count_wannier(pdos, OUTER)
    # The order of the species is atoms_cart's, not the PDOS's.
    labels = ["Al"] * 4 + ["O"] * 48 + ["Hg", "C"]
    found = species_projections(count, labels)
    assert [(row.species, row.l, row.atoms) for row in found.rows] == [
        ("O", "p", 48),
        ("Hg", "d", 1),
        ("C", "p", 1),
    ]
    # Here the count by species is the count by atom.
    assert found.functions == 152 == count.num_wann
    assert found.lines() == ["O: p", "Hg: d", "C: p"] and found.missing == ()
    assert found.divergent() == []
    hg = found.rows[1]
    assert hg.fraction == max(r.fraction for r in count.rows if r.species == "Hg" and r.l == "d")


def test_two_wfc_of_one_l_count_once_and_orbitals_go_s_p_d(tmp_path):
    count = count_wannier(
        source(
            tmp_path,
            series(1, "Hg", 1, "d", ONES, ENERGY),
            series(1, "Hg", 2, "s", ONES, ENERGY),
            series(1, "Hg", 3, "s", 2 * ONES, ENERGY),  # 5s and 6s: one "s"
        ),
        (-5.0, 5.0),
    )
    found = species_projections(count, ["Hg"])
    assert found.lines() == ["Hg: s,d"] and found.functions == 1 + 5
    assert found.rows[0].fraction == pytest.approx(0.5)


def test_a_species_takes_the_orbital_of_any_of_its_atoms(tmp_path):
    """The union of the atoms: the functions are 2l+1 times the atoms of the label in the structure."""
    count = count_wannier(
        source(
            tmp_path,
            series(1, "Si", 1, "p", ONES, ENERGY),
            series(2, "Si", 1, "p", TINY, ENERGY),
            series(3, "Si", 1, "p", TINY, ENERGY),
        ),
        (-5.0, 5.0),
    )
    found = species_projections(count, ["Si", "Si", "Si"])
    assert found.functions == 9 and count.num_wann == 3
    (row,) = found.divergent()
    assert (row.species, row.l, row.with_orbital, row.in_pdos) == ("Si", "p", 1, 3)


def test_a_species_missing_from_the_structure_is_named(tmp_path):
    count = count_wannier(source(tmp_path, series(1, "Bi1", 1, "p", ONES, ENERGY)), (-5.0, 5.0))
    found = species_projections(count, ["Bi"])
    assert found.missing == ("Bi1",) and found.functions == 0


def test_spin_orbit_is_found(tmp_path):
    assert not has_spin_orbit(source(tmp_path, series(1, "Bi", 1, "p", ONES, ENERGY)))
    assert has_spin_orbit(source(tmp_path, series(1, "Bi", 1, "p", ONES, ENERGY, j=1.5)))
