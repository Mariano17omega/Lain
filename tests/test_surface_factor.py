"""The bulk's facts and the surface correction by its volume (spec 113 R2.3, R2.4): no Qt."""

from __future__ import annotations

import numpy as np
import pytest

from qe_studio.core.analysis.bulk import BulkFacts
from qe_studio.core.analysis.surface import looks_like_surface, surface_factor
from qe_studio.core.qe.input_edit import InputEditor
from qe_studio.core.qe.lattice import crystal_from_editor
from qe_studio.core.qe.wannier90.win import read_win

from conftest import FIXTURES

SLAB = FIXTURES / "qe71_ilite_wannier" / "ilite.win"
THERMO = FIXTURES / "qe71_ilite_thermo"


@pytest.fixture(scope="module")
def bulk() -> BulkFacts:
    return BulkFacts.from_input((THERMO / "scf-base.in").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def slab():
    return read_win(SLAB.read_text(encoding="utf-8"))


def test_the_bulk_facts_of_both_inputs_of_the_thermo_pw_run(bulk):
    """``scf-base.in`` is the 38-atom C-centred cell, ``scf.in`` its primitive (ibrav −13, 19)."""
    assert (bulk.nat, bulk.n_prim) == (38, 19)
    assert bulk.volume == pytest.approx(466.358, abs=1e-3)
    assert bulk.v_atom == pytest.approx(12.272586, abs=1e-6)
    assert bulk.m_avg == pytest.approx(20.9156, abs=1e-4)
    assert bulk.elements == {"Al", "K", "O", "Si"}
    primitive = BulkFacts.from_input((THERMO / "scf.in").read_text(encoding="utf-8"))
    assert (primitive.nat, primitive.n_prim) == (19, 19)
    assert primitive.v_atom == pytest.approx(bulk.v_atom, rel=1e-9)


def test_the_slab_factor_is_the_scripts_c_perp_over_t(slab, bulk):
    labels, __ = slab.atoms()
    found = surface_factor(slab.cell(), labels, bulk)
    assert round(found.factor, 4) == 3.0181
    assert (found.n_material, found.adsorbate) == (76, 5)  # MeHg: C, 3 H, Hg
    assert found.v_cell == pytest.approx(2815.01, abs=5e-3)
    # The script's correction: the supercell height over the bulk's d(001).
    cell = slab.cell()
    c_perp = found.v_cell / np.linalg.norm(np.cross(cell[0], cell[1]))
    t = bulk.volume / np.linalg.norm(np.cross(bulk.cell[0], bulk.cell[1]))
    assert found.factor == pytest.approx(c_perp / t, rel=1e-8)


def test_a_bulk_without_the_surfaces_species_is_refused(bulk):
    with pytest.raises(ValueError, match="espécies da superfície"):
        surface_factor(np.eye(3) * 10, ["C", "H", "Hg"], bulk)


def test_species_labels_are_compared_by_element(bulk):
    found = surface_factor(np.eye(3) * 10, ["O1", "O2", "Si", "Hg"], bulk)
    assert (found.n_material, found.adsorbate) == (3, 1)


def bulk_win(boltz_2d_dir: str) -> str:
    """A ``.win`` of the bulk's own cell and atoms (no vacuum)."""
    text = (THERMO / "scf-base.in").read_text(encoding="utf-8")
    crystal = crystal_from_editor(InputEditor.from_text(text))
    cell = "\n".join(" ".join(f"{v:.9f}" for v in row) for row in crystal.cell)
    atoms = "\n".join(
        f"{label} {x:.6f} {y:.6f} {z:.6f}"
        for label, (x, y, z) in zip(crystal.labels, crystal.frac @ crystal.cell, strict=True)
    )
    return (
        f"num_wann = 10\nboltz_2d_dir = {boltz_2d_dir}\n"
        f"begin unit_cell_cart\nAng\n{cell}\nend unit_cell_cart\n"
        f"begin atoms_cart\nAng\n{atoms}\nend atoms_cart\n"
    )


def test_the_slab_looks_like_a_surface_and_the_bulk_does_not(slab):
    assert looks_like_surface(slab)
    assert not looks_like_surface(read_win(bulk_win("no")))
    assert looks_like_surface(read_win(bulk_win("x")))  # boltz_2d_dir says so
