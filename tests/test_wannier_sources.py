"""Spec 112 R1: the folders the Wannier90 type reads, in a worker (bands, PDOS, the bulk's thermo_pw).

The fixtures are the user's own runs of the illite (001) slab with MeHg (``qe71_ilite_bands``,
``qe71_ilite_pdos``) and of the bulk (``qe71_ilite_bulk_bands``, ``qe71_ilite_thermo``).
"""

import shutil

import numpy as np
import pytest

from qe_studio.core.calc_create.folders import FolderInputError
from qe_studio.core.calc_create.wannier.sources import (
    BandsSource,
    PdosSource,
    ThermoSource,
    read_bands_folder,
    read_pdos_folder,
    read_thermo_folder,
)
from qe_studio.core.calculations.bands.params import BandsParams
from qe_studio.core.plotting.plot_file import write_plot_file

from conftest import FIXTURES, copy_fixture

BANDS = FIXTURES / "qe71_ilite_bands"
BULK_BANDS = FIXTURES / "qe71_ilite_bulk_bands"
PDOS = FIXTURES / "qe71_ilite_pdos"
THERMO = FIXTURES / "qe71_ilite_thermo"


def test_the_bands_folder_keeps_the_ranges_the_fermi_level_and_the_path():
    source = read_bands_folder(BANDS)
    assert isinstance(source, BandsSource) and source.path == BANDS
    assert len(source.ranges) == 41  # the fixture keeps bands 200-240
    assert source.fermi == pytest.approx(-0.533)
    # The band E_F sits in, and the conduction band above it (the user's slab).
    ranges = [(round(a, 4), round(b, 4)) for a, b in source.ranges]
    assert (-0.5352, -0.5283) in ranges and (0.9657, 1.7266) in ranges
    assert source.card is not None and source.card.mode == "crystal_b"
    assert source.card.labels == ("Gamma", "Z", "C2", "Y2", "Gamma")
    assert source.hs_x == (0.0, 0.5797, 1.0809, 1.6606, 2.1617)
    assert source.cell is not None and source.cell.shape == (3, 3)
    assert source.alat == pytest.approx(10.4461809, abs=1e-6)
    assert source.labels == ()  # nothing typed for its plot


def test_the_bulk_bands_folder_has_an_explicit_list():
    source = read_bands_folder(BULK_BANDS)
    assert source.card is not None and source.card.mode == "crystal"
    assert len(source.card.points) == 405 and len(source.hs_x) == 11
    assert source.fermi == pytest.approx(5.2618)


def test_the_labels_typed_for_the_folders_plot_are_kept(tmp_path):
    folder = copy_fixture("qe71_ilite_bulk_bands", tmp_path)
    write_plot_file(folder, "bands", BandsParams(labels="Γ, Y, , Z"))
    assert read_bands_folder(folder).labels == ("Γ", "Y", "", "Z")


def test_the_pdos_folder_keeps_every_projection_and_the_nscf_eigenvalues():
    source = read_pdos_folder(PDOS)
    assert isinstance(source, PdosSource) and source.path == PDOS
    assert len(source.series) == 169
    assert {s.l for s in source.series} == {"s", "p", "d"} and all(
        s.j is None for s in source.series
    )
    assert source.fermi == pytest.approx(-0.533)
    assert source.energy[0] == pytest.approx(-11.0) and source.energy[-1] == pytest.approx(4.6)
    assert all(s.cumulative.shape == source.energy.shape for s in source.series)
    assert all(np.all(np.diff(s.cumulative) >= 0) for s in source.series)
    assert source.regions and source.eigenvalues.shape == (13, 264)  # nbnd of the user's NSCF


def test_a_pdos_folder_without_printed_eigenvalues_has_an_empty_matrix(tmp_path):
    folder = copy_fixture("qe71_ilite_pdos", tmp_path)
    nscf = folder / "nscf.out"
    lines = nscf.read_text().splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if "End of band structure calculation" in line)
    stop = next(i for i, line in enumerate(lines) if "the Fermi energy is" in line)
    nscf.write_text("".join(lines[: start + 1] + lines[stop:]))
    source = read_pdos_folder(folder)
    assert source.eigenvalues.size == 0 and len(source.series) == 169


def test_the_pdos_folder_fits_the_projectabilities_of_its_projwfc_output():
    """Spec 126: every state of the 13 k-points, fitted in the worker."""
    fit = read_pdos_folder(PDOS).projectability
    assert fit is not None and fit.count == 3432
    assert (fit.low, fit.high) == (pytest.approx(-115.4119), pytest.approx(5.74063))
    assert fit.mu_fit == pytest.approx(3.511, abs=1e-3)
    assert fit.sigma_fit == pytest.approx(4.183, abs=1e-3)


def test_a_pdos_folder_without_its_projwfc_output_still_serves(tmp_path):
    folder = copy_fixture("qe71_ilite_pdos", tmp_path)
    (folder / "proj.out").unlink()
    source = read_pdos_folder(folder)
    assert source.projectability is None and len(source.series) == 169


def test_the_thermo_folder_keeps_where_its_inputs_are():
    source = read_thermo_folder(THERMO)
    assert isinstance(source, ThermoSource)
    assert source.thermo_in == THERMO / "thermo_control"
    assert source.pw_in is not None and source.pw_in.parent == THERMO


def test_a_thermo_folder_before_its_run_is_read_too(tmp_path):
    folder = copy_fixture("qe71_ilite_thermo", tmp_path)
    (folder / "scf-thermo.out").unlink()
    assert read_thermo_folder(folder).thermo_in == folder / "thermo_control"


@pytest.mark.parametrize(
    ("reader", "folder", "message"),
    [
        (read_bands_folder, PDOS, "qe71_ilite_pdos não é uma pasta de bandas"),
        (read_pdos_folder, BANDS, "qe71_ilite_bands não é uma pasta de PDOS"),
        (read_thermo_folder, BANDS, "qe71_ilite_bands não tem thermo_control"),
    ],
)
def test_the_wrong_folder_for_each_field_says_so(reader, folder, message):
    with pytest.raises(FolderInputError) as caught:
        reader(folder)
    assert str(caught.value) == message


def test_a_thermo_folder_without_the_pw_input_says_so(tmp_path):
    folder = tmp_path / "thermo"
    folder.mkdir()
    for name in ("thermo_control", "scf-thermo.out"):
        shutil.copy(THERMO / name, folder / name)
    with pytest.raises(FolderInputError, match="não tem o input do pw.x"):
        read_thermo_folder(folder)
