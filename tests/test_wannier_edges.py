"""Spec 112 R2: the gap edges near E_F from the bands or the PDOS folder, and which source wins."""

import dataclasses

import pytest

from qe_studio.core.calc_create.types.wannier90_folders import Filled, edges_of, fermi_of
from qe_studio.core.calc_create.wannier.edges import (
    FERMI_IN_BAND,
    NO_GAP_BANDS,
    NO_GAP_PDOS,
    blocks,
    edges_from_bands,
    edges_from_pdos,
)
from qe_studio.core.calc_create.wannier.sources import read_bands_folder, read_pdos_folder
from qe_studio.core.qe.projwfc import EmptyRegion

from calc_helpers import read_scf
from conftest import FIXTURES

ILITE_SCF = FIXTURES / "qe71_ilite_wannier" / "scf.in"


@pytest.fixture(scope="module")
def bands():
    return read_bands_folder(FIXTURES / "qe71_ilite_bands")


@pytest.fixture(scope="module")
def pdos():
    return read_pdos_folder(FIXTURES / "qe71_ilite_pdos")


def rounded(edges) -> tuple[float, float]:
    return round(edges.low, 3), round(edges.high, 3)


def test_the_surface_gives_the_users_edges(bands):
    """E_F = -0.533 eV sits in a flat band (-0.535 to -0.528 eV): the lower edge is its top, the
    upper one the conduction band at 0.966 eV."""
    edges, note = edges_from_bands(bands.ranges, -0.533)
    assert rounded(edges) == (-0.528, 0.966) and note is None
    assert (edges.low_name, edges.high_name) == ("VBM(bands)", "CBM(bands)")


def test_bands_closer_than_the_minimum_gap_are_one_block():
    assert blocks([(-2.0, -0.6), (-0.55, -0.52), (1.0, 2.0)]) == [(-2.0, -0.52), (1.0, 2.0)]
    assert blocks([(-2.0, -0.7), (-0.55, -0.52)]) == [(-2.0, -0.7), (-0.55, -0.52)]


def test_a_flat_band_with_the_fermi_level_inside():
    edges, __ = edges_from_bands([(-3.0, -1.0), (-0.54, -0.52), (1.0, 2.0)], -0.53)
    assert (edges.low, edges.high) == (-0.52, 1.0)


def test_a_fermi_level_in_a_gap_takes_its_edges():
    edges, __ = edges_from_bands([(-2.0, -1.0), (1.0, 2.0)], 0.0)
    assert (edges.low, edges.high) == (-1.0, 1.0)


def test_a_metal_starts_from_the_fermi_level():
    edges, note = edges_from_bands([(-2.0, 3.0)], 0.4)
    assert (edges.low, edges.high, edges.low_name) == (0.4, 0.4, "E_F") and note == NO_GAP_BANDS


def test_the_pdos_alone_gives_the_edges_of_its_empty_region(pdos):
    edges, note = edges_from_pdos(pdos.regions, pdos.fermi)
    region = next(r for r in pdos.regions if r.high > pdos.fermi)
    assert (edges.low, edges.high) == (region.low, region.high) and note is None
    assert (edges.low_name, edges.high_name) == ("VBM(PDOS)", "CBM(PDOS)")
    assert edges.low < 0.0 < edges.high


def test_a_narrow_empty_region_is_not_a_gap():
    narrow = EmptyRegion(-0.5, -0.49, -0.47, -0.46, 0.0)
    wide = EmptyRegion(0.5, 0.51, 1.19, 1.2, 0.0)
    edges, __ = edges_from_pdos([narrow, wide], -0.6)
    assert (edges.low, edges.high) == (0.5, 1.2)
    metal, note = edges_from_pdos([narrow], -0.6)
    assert (metal.low, metal.high) == (-0.6, -0.6) and note == NO_GAP_PDOS


def test_the_bands_folder_wins_then_the_pdos_then_the_scf(bands, pdos):
    scf = read_scf(ILITE_SCF)
    both = Filled(bands, pdos, True)
    fermi_of(scf, both)
    edges_of(scf, both)
    assert both.fermi == scf.scf_fermi and both.edges_source.startswith("pasta de bandas")
    assert rounded(both.edges) == (-0.528, 0.966) and not both.from_scf
    only_pdos = Filled(None, pdos, True)
    fermi_of(scf, only_pdos)
    edges_of(scf, only_pdos)
    assert only_pdos.edges_source.startswith("pasta de PDOS")
    neither = Filled(None, None, False)
    fermi_of(scf, neither)
    edges_of(scf, neither)
    assert neither.from_scf and neither.edges.low == neither.edges.high == scf.scf_fermi


def test_the_scf_output_gives_the_fermi_level_and_a_folder_only_without_it(bands):
    scf = read_scf(ILITE_SCF)
    without = dataclasses.replace(scf, scf_fermi=None, scf_fermi_kind=None)
    found = Filled(bands, None, True)
    assert fermi_of(without, found) == [] and found.fermi == bands.fermi
    assert found.fermi_source.startswith("pasta de bandas")


def test_a_folder_whose_fermi_level_differs_is_said(bands):
    scf = read_scf(ILITE_SCF)
    shifted = dataclasses.replace(bands, fermi=-0.4)
    warnings = fermi_of(scf, Filled(shifted, None, True))
    assert warnings == [
        (
            "bands_dir",
            "O E_F de pasta de bandas (qe71_ilite_bands) difere do SCF base em 0.133 eV: confira "
            "se é a mesma estrutura",
        )
    ]
    assert fermi_of(scf, Filled(bands, None, True)) == []  # -0.533 against -0.5331


# -- review: a metal whose E_F sits inside a wide band ---------------------------------------------
def test_a_fermi_level_in_a_wide_band_starts_from_the_fermi_level():
    """The block (-10, 3) holds E_F = 0 but its top is 3 eV up: mu_min = 1.5 would leave E_F out of
    the range BoltzWann scans."""
    edges, note = edges_from_bands([(-10.0, 3.0), (4.5, 6.0)], 0.0)
    assert (edges.low, edges.high, edges.low_name) == (0.0, 0.0, "E_F")
    assert note == FERMI_IN_BAND
    near, none = edges_from_bands([(-10.0, 1.4), (4.5, 6.0)], 0.0)
    assert (near.low, near.high) == (1.4, 4.5) and none is None


def test_an_empty_region_far_above_the_fermi_level_is_not_its_gap():
    far = EmptyRegion(3.0, 3.01, 4.5, 4.51, 0.0)
    edges, note = edges_from_pdos([far], 0.0)
    assert (edges.low, edges.high) == (0.0, 0.0) and note == FERMI_IN_BAND
    near = EmptyRegion(1.0, 1.01, 2.5, 2.51, 0.0)
    assert edges_from_pdos([near], 0.0)[1] is None
