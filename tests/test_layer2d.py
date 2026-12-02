"""The 2D moduli of a layer and its κ_L of Slack (spec 123 R3, R4). No Qt.

There is no real thermo_pw output of a layer: the physics is checked with given C_ij (the spec's
numbers), and the reading of a structure with the user's illite slab (``qe71_ilite_wannier/scf.in``),
whose a1 leans 0.09° out of the xy plane.
"""

from __future__ import annotations

import numpy as np
import pytest

from qe_studio.core.analysis.bulk import BulkFacts
from qe_studio.core.analysis.layer2d import (
    LayerFacts,
    LayerModuli,
    layer_moduli,
    layer_structure,
    no_vacuum,
    off_axes,
)
from qe_studio.core.analysis.surface import surface_factor
from qe_studio.core.qe.lattice import interplanar

from conftest import FIXTURES

SLAB = FIXTURES / "qe71_ilite_wannier" / "scf.in"
BULK = FIXTURES / "qe71_ilite_thermo" / "scf-base.in"
H = 30.0  # Å


def elastic(pairs: dict[tuple[int, int], float]) -> tuple[tuple[float, ...], ...]:
    """A symmetric 6×6 C_ij (kbar) from its 1-based ``(i, j)`` entries; 1 kbar elsewhere on the
    diagonal."""
    matrix = np.diag(np.ones(6))
    for (i, j), value in pairs.items():
        matrix[i - 1, j - 1] = matrix[j - 1, i - 1] = value
    return tuple(tuple(float(v) for v in row) for row in matrix)


def layer_cell(normal: int) -> tuple[np.ndarray, np.ndarray]:
    """An orthorhombic cell 3 × 4 Å in the plane and ``H`` Å along the Cartesian axis ``normal``,
    two atoms 1 Å apart across the plane: the vacuum along that axis."""
    sides = [3.0, 4.0]
    sides.insert(normal, H)
    frac = np.zeros((2, 3))
    frac[1] = 0.5
    frac[1, normal] = 1.0 / H
    return np.diag(sides), frac


XY = elastic({(1, 1): 2000, (2, 2): 2000, (1, 2): 600, (6, 6): 700, (3, 3): 5})


# -- R3: the moduli ------------------------------------------------------------------------------
def test_the_xy_plane_gives_the_spec_numbers():
    moduli = layer_moduli(XY, *layer_cell(2))
    assert moduli.plane == "xy" and moduli.names == ("C11", "C22", "C12", "C66")
    assert moduli.h == pytest.approx(H) and moduli.area == pytest.approx(12.0)
    assert moduli.c2d == pytest.approx((600, 600, 180, 210))
    assert moduli.k2d == pytest.approx(390)
    assert moduli.y2d == pytest.approx(546)
    assert moduli.g2d == pytest.approx(210)
    assert moduli.nu2d == pytest.approx(0.3)


def test_the_same_numbers_in_yz_with_the_vacuum_along_x():
    yz = elastic({(2, 2): 2000, (3, 3): 2000, (2, 3): 600, (4, 4): 700, (1, 1): 5})
    moduli = layer_moduli(yz, *layer_cell(0))
    assert moduli.plane == "yz" and moduli.names == ("C22", "C33", "C23", "C44")
    assert (moduli.k2d, moduli.y2d, moduli.g2d, moduli.nu2d) == pytest.approx((390, 546, 210, 0.3))


def test_the_same_numbers_in_xz_with_the_vacuum_along_y():
    xz = elastic({(1, 1): 2000, (3, 3): 2000, (1, 3): 600, (5, 5): 700, (2, 2): 5})
    moduli = layer_moduli(xz, *layer_cell(1))
    assert moduli.plane == "xz" and moduli.names == ("C11", "C33", "C13", "C55")
    assert (moduli.k2d, moduli.y2d, moduli.g2d, moduli.nu2d) == pytest.approx((390, 546, 210, 0.3))


def test_the_three_dimensional_moduli_divide_by_t():
    moduli = layer_moduli(XY, *layer_cell(2))
    # 390 N/m over 10 Å = 3.9e11 Pa.
    assert moduli.moduli_3d(10.0) == pytest.approx((390.0, 546.0, 210.0))
    assert moduli.moduli_3d(20.0) == pytest.approx((195.0, 273.0, 105.0))


def test_a_cell_without_vacuum_is_not_a_layer():
    cell, frac = np.diag([3.0, 4.0, 5.0]), np.array([[0, 0, 0], [0.5, 0.5, 0.5]])
    with pytest.raises(ValueError, match="não tem vácuo"):
        layer_moduli(XY, cell, frac)
    assert "escolha o da supercélula da camada" in no_vacuum()


def test_a_plane_off_the_cartesian_axes_is_refused():
    cell, frac = layer_cell(2)
    tilt = np.radians(10)
    rotation = np.array(
        [[1, 0, 0], [0, np.cos(tilt), -np.sin(tilt)], [0, np.sin(tilt), np.cos(tilt)]]
    )
    with pytest.raises(ValueError) as error:
        layer_moduli(XY, cell @ rotation.T, frac)
    assert str(error.value) == off_axes()


# -- R4: the κ_L of the layer --------------------------------------------------------------------
def sheet(moduli: LayerModuli) -> LayerFacts:
    """Two Mo atoms on the 3 × 4 Å cell."""
    cell, frac = layer_cell(2)
    structure = BulkFacts(cell, ("Mo", "Mo"), {"Mo": 95.95}, 2, frac)
    return LayerFacts(moduli, structure)


def test_the_velocities_are_those_of_an_isotropic_sheet():
    layer = sheet(layer_moduli(XY, *layer_cell(2)))
    y, nu = layer.moduli.y2d, layer.moduli.nu2d
    assert layer.v_l**2 * layer.rho2d == pytest.approx(600) == y / (1 - nu**2)
    assert layer.v_t**2 * layer.rho2d == pytest.approx(210) == y / (2 * (1 + nu))
    assert layer.rho2d == pytest.approx(2 * 95.95 * 1.66053906660e-27 / 12e-20)


def test_doubling_t_divides_kappa_l_by_two_to_the_two_thirds():
    layer = sheet(layer_moduli(XY, *layer_cell(2)))
    thin, thick = layer.slack(5.0), layer.slack(10.0)
    assert thin.kt / thick.kt == pytest.approx(2 ** (2 / 3))
    assert thin.v_a == thick.v_a  # t does not enter the velocities
    assert thin.gamma == pytest.approx(1.5 * 1.3 / (2 - 0.9))


def test_a_nu2d_outside_the_range_of_slack_raises():
    # K2D = 2500, G2D = 100 N/m: ν2D = 0.92 > 2/3.
    soft = elastic({(1, 1): 10000, (2, 2): 10000, (1, 2): 10000 / 3 * 2, (6, 6): 333.33})
    layer = sheet(layer_moduli(soft, *layer_cell(2)))
    assert layer.moduli.nu2d > 2 / 3
    with pytest.raises(ValueError, match="fora de"):
        layer.slack(5.0)


def test_moduli_without_real_velocities_are_refused():
    negative = elastic({(1, 1): 2000, (2, 2): 2000, (1, 2): 600, (6, 6): -10})
    text = SLAB.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="velocidades reais"):
        LayerFacts.from_input(text, negative)


# -- the structure of a real slab ---------------------------------------------------------------
def test_the_illite_slab_is_a_layer_in_xy():
    layer = LayerFacts.from_input(SLAB.read_text(encoding="utf-8"), XY)
    cell = layer.structure.cell
    assert layer.moduli.plane == "xy"
    assert layer.structure.nat == 81
    area = float(np.linalg.norm(np.cross(cell[0], cell[1])))
    assert layer.moduli.area == pytest.approx(area)
    assert layer.moduli.h == pytest.approx(abs(np.linalg.det(cell)) / area)
    assert layer.moduli.h == pytest.approx(float(interplanar(cell)[2]))


def test_the_automatic_thickness_is_the_surface_corrections():
    layer = LayerFacts.from_input(SLAB.read_text(encoding="utf-8"), XY)
    bulk = BulkFacts.from_input(BULK.read_text(encoding="utf-8"))
    found = surface_factor(layer.structure.cell, layer.structure.labels, bulk)
    assert found.adsorbate > 0  # the MeHg: Hg and C are not of the bulk
    assert layer.auto_thickness(bulk) == pytest.approx(found.v_material / layer.moduli.area)
    assert 0 < layer.auto_thickness(bulk) < layer.moduli.h


def test_the_bulk_input_has_no_vacuum():
    with pytest.raises(ValueError) as error:
        layer_structure(BULK.read_text(encoding="utf-8"))
    assert str(error.value) == no_vacuum()


def test_an_unreadable_layer_names_the_layer():
    with pytest.raises(ValueError, match="Estrutura da camada ilegível"):
        layer_structure("&SYSTEM\n  ibrav = 99\n/\n")
