"""The dataset of the Wannier90 plots (spec 113 R4, R5): the folder's own files and the other folders,
each optional but the ``.win`` and the BoltzWann grids. No Qt.

The tree is the user's: the Wannier90 run of the illite slab with MeHg, its bands and PDOS runs and
the bulk's thermo_pw run (the fixtures of specs 107, 110, 112 and 113), with the ``fingerprint.md``
"Criar cálculo" writes (paths relative to the project's root).
"""

from __future__ import annotations

import pytest

from qe_studio.core.calculations.base import DetectionResult, LoadError
from qe_studio.core.calculations.wannier90.data import load_wannier
from qe_studio.core.detection import detect_folder
from qe_studio.core.sniff import SniffCache

from wannier_helpers import BULK_ROW, FINGERPRINT, wannier_project


@pytest.fixture
def project(tmp_path):
    """``raiz/proj/{7_w90, 5_bands, 3_pdos, thermo}``; the Wannier90 folder without a fingerprint."""
    return wannier_project(tmp_path / "raiz")


def wannier(folder) -> tuple[DetectionResult, SniffCache]:
    sniff = SniffCache()
    (result,) = [r for r in detect_folder(folder, sniff.sniff) if r.kind == "wannier90"]
    return result, sniff


def load(folder):
    result, sniff = wannier(folder)
    return load_wannier(result, sniff.sniff)


def test_with_every_folder_nothing_is_missing(project):
    (project / "7_w90" / "fingerprint.md").write_text(FINGERPRINT + BULK_ROW, encoding="utf-8")
    ds = load(project / "7_w90")
    assert ds.missing == ()
    assert ds.sources.bands == project / "5_bands" and ds.sources.bulk_scf is not None
    assert ds.fermi == pytest.approx(-0.533) and ds.fermi_file is not None
    assert ds.fermi_file.name == "nscf.out"
    assert ds.tau_fs == 1.0 and ds.tau_source == "wpout"
    assert ds.transport.mu.shape == (41,) and ds.num_wann == 147
    assert ds.dft is not None and ds.dft.alat == pytest.approx(10.44617, abs=1e-5)
    assert ds.projwfc is not None and ds.projwfc.degauss == pytest.approx(0.01)
    assert ds.bulk is not None and (ds.bulk.nat, ds.bulk.n_prim) == (38, 19)
    assert ds.is_surface and ds.surface is not None and round(ds.surface.factor, 4) == 3.0181
    assert ds.slack is not None and ds.slack.directional is not None  # both averages (spec 122)
    assert [g for gap in ds.gaps for g in gap] == pytest.approx(
        [-0.567, -0.339, 0.005, 1.499], abs=1e-3
    )
    assert [check.label for check in ds.spurious] == ["G", "Z", "C2", "Y2"]
    assert ds.window("dis_froz_max") == pytest.approx(1.0)
    text = "\n".join(ds.diagnostics)
    assert "Volume da célula: 2815.01 Å³ no .win, 2815.01 Å³ no BoltzWann" in text
    assert "∫DOS do BoltzWann = 293.97 estados/célula (esperado 2·num_wann = 294" in text
    assert "Pontos de alta simetria concordam" in text
    assert "Correção de superfície: ×3.0181 (76 átomos do bulk" in text
    assert (
        "0 valores tomados como zero" in text
        and "σ singular ou S = 0 (gap, desenhados como zero): 0 de 410" in text
    )
    assert "Slack (média direcional): v_a = 3544.3 m/s, θ_D = 457.5 K, θ_a = 171.4 K, " in text
    assert "κ_L(300 K) = 2.643 W/(m·K)" in text and "κ_L(300 K) = 3.723 W/(m·K)" in text
    assert "Densidade do bulk" not in text  # the bulk is the cell thermo_pw ran
    assert "Sem a" not in text  # nothing missing


def test_without_the_bulk_scf_the_thermo_pw_input_is_the_bulk(project):
    (project / "7_w90" / "fingerprint.md").write_text(FINGERPRINT, encoding="utf-8")
    ds = load(project / "7_w90")
    assert ds.missing == ()
    assert ds.bulk is not None and ds.bulk_file is not None and ds.bulk_file.name == "scf.in"
    assert (ds.bulk.nat, ds.bulk.n_prim) == (19, 19)  # the primitive cell thermo_pw ran
    assert ds.surface is not None and round(ds.surface.factor, 4) == 3.0181


def test_without_the_other_folders_the_grids_are_still_there(project):
    ds = load(project / "7_w90")
    assert ds.missing == ("bands", "pdos", "thermo_pw", "bulk")
    assert ds.dft is None and ds.projwfc is None and ds.bulk is None and ds.thermo is None
    assert ds.surface is None and ds.slack is None
    assert ds.transport.seebeck.shape == (41, 10, 2, 2)
    assert ds.is_surface  # the slab is a slab, with or without a bulk to correct it
    text = "\n".join(ds.diagnostics)
    assert "Sem a pasta de bandas: sem a comparação DFT × Wannier90" in text
    assert "Sem a saída do thermo_pw: sem κ_L e sem ZT total" in text
    assert "Superfície sem a estrutura do bulk: sem a correção de superfície" in text
    # The .eig alone still gives the gaps and the check at Γ (on the NSCF mesh).
    assert ds.gaps and [check.label for check in ds.spurious] == ["G"]


def test_a_missing_folder_of_the_fingerprint_is_a_warning(project):
    text = FINGERPRINT.replace("proj/3_pdos", "proj/gone")
    (project / "7_w90" / "fingerprint.md").write_text(text, encoding="utf-8")
    ds = load(project / "7_w90")
    assert ds.missing == ("pdos",)
    assert "A pasta proj/gone do fingerprint.md não existe mais" in ds.diagnostics


def test_the_sources_of_the_result_win_over_the_fingerprint(project):
    (project / "7_w90" / "fingerprint.md").write_text(FINGERPRINT, encoding="utf-8")
    result, sniff = wannier(project / "7_w90")
    result.sources = {"bands": project / "5_bands"}
    ds = load_wannier(result, sniff.sniff)
    assert ds.missing == ("pdos", "thermo_pw", "bulk") and ds.dft is not None


def test_without_a_boltzwann_grid_the_dataset_cannot_load(project):
    (project / "7_w90" / "ilite_kappa.dat").unlink()
    with pytest.raises(LoadError, match="_kappa.dat"):
        load(project / "7_w90")


def test_the_dataset_is_cached_until_a_file_changes(project):
    result, sniff = wannier(project / "7_w90")
    first = load_wannier(result, sniff.sniff)
    assert load_wannier(result, sniff.sniff) is first
    (project / "7_w90" / "ilite.eig").write_text("1 1 0.0\n", encoding="utf-8")  # a companion
    again = load_wannier(result, sniff.sniff)
    assert again is not first and again.eig is not None and again.eig.shape == (1, 1)
