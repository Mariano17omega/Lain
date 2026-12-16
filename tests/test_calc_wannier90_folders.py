"""Spec 112: the folders of the Wannier90 type fill the ``.win`` (the plan, end to end).

The values are those the window passes: the folder fields hold what their readers returned in the
worker (``read_bands_folder``…), and everything else is the user's example (``EXAMPLE`` of spec 111's
tests) minus what the folders now compute.
"""

import dataclasses
from datetime import datetime
from pathlib import Path

import pytest

from qe_studio import i18n
from qe_studio.core.calc_create.fingerprint import fingerprint_text, read_sources, sources
from qe_studio.core.calc_create.surface.report import REPORT_KEY
from qe_studio.core.calc_create.types.wannier90_fields import SCDM
from qe_studio.core.calc_create.wannier.kpath import CELL_DIFFERS
from qe_studio.core.calc_create.wannier.num_wann import count_wannier
from qe_studio.core.calc_create.wannier.sources import (
    read_bands_folder,
    read_pdos_folder,
    read_thermo_folder,
)
from qe_studio.core.calc_create.wannier.windows import ENERGY_KEYS, NO_FERMI
from test_calc_wannier90 import EXAMPLE, ILITE, PATH, TYPE, ilite, text_of
from test_wannier_kpath import win_block

from calc_helpers import JOBS, read_scf
from conftest import FIXTURES

TYPED = {key: value for key, value in EXAMPLE.items() if key in ("kmesh", "nbnd")}


@pytest.fixture(scope="module")
def bands():
    return read_bands_folder(FIXTURES / "qe71_ilite_bands")


@pytest.fixture(scope="module")
def pdos():
    return read_pdos_folder(FIXTURES / "qe71_ilite_pdos")


@pytest.fixture(scope="module")
def thermo():
    return read_thermo_folder(FIXTURES / "qe71_ilite_thermo")


def plan(scf=None, **values):
    return TYPE.plan(scf or ilite(), {**TYPED, **values}, JOBS)


def test_without_folders_the_form_still_asks_for_num_wann_and_the_path():
    result = plan()
    assert {"num_wann", "kpath"} <= set(result.problems) and not result.ok
    assert result.problems["num_wann"] == "Preencha Funções de Wannier (num_wann)"
    assert result.problems["kpath"] == "Defina ao menos 2 pontos do caminho"
    assert REPORT_KEY not in [f.key for f in result.files]


def test_the_bands_folder_gives_the_edges_and_the_path(bands):
    result = plan(bands_dir=bands, num_wann=147)
    assert result.ok, result.errors
    assert result.auto["boltz_mu_min"] == -2.028 and result.auto["boltz_mu_max"] == 1.966
    assert result.auto["kpath"] == dataclasses.replace(result.auto["kpath"], warnings=())
    assert [(p.label, p.frac) for p in result.auto["kpath"].points] == [
        (p.label, p.frac) for p in PATH.points
    ]
    win = text_of(result, "win")
    assert "boltz_mu_min                 = -2.028   ! VBM(bands) - 1.500 eV" in win.splitlines()
    assert "boltz_mu_max                 = 1.966   ! CBM(bands) + 1.000 eV" in win.splitlines()
    rows = win.split("begin kpoint_path")[1].split("end kpoint_path")[0]
    assert [line for line in rows.splitlines() if line.strip()] == win_block("kpoint_path")
    assert "saem do" not in result.advice.get("boltz_mu_max", "")  # the gap is known: no such note


def test_the_pdos_folder_counts_num_wann_in_the_outer_window(bands, pdos):
    result = plan(bands_dir=bands, pdos_dir=pdos)
    assert result.ok, result.errors
    window = (result.auto["dis_win_min"], result.auto["dis_win_max"])
    assert result.auto["num_wann"] == count_wannier(pdos, window).num_wann > 0
    assert f"num_wann          = {result.auto['num_wann']}" in text_of(result, "win").splitlines()


def test_typed_values_win_over_the_folders(bands, pdos):
    result = plan(bands_dir=bands, pdos_dir=pdos, num_wann=147, kpath=PATH, boltz_mu_min=-2.033)
    assert result.ok, result.errors
    assert "num_wann" not in result.auto and "kpath" not in result.auto
    assert "boltz_mu_min" not in result.auto and result.auto["boltz_mu_max"] == 1.966
    report = text_of(result, REPORT_KEY)
    assert "- **num_wann**: 147 (digitado)" in report
    assert "- **kpoint_path**: digitado" in report


def test_geracao_md_comes_only_with_a_folder(bands, pdos, thermo):
    keys = ["script", "scf", "nscf", "pw2wan", "win"]
    assert [f.key for f in plan(**EXAMPLE).files] == keys
    assert [f.key for f in plan(**{**EXAMPLE, "thermo_dir": thermo}).files] == [*keys, REPORT_KEY]
    report = text_of(plan(bands_dir=bands, pdos_dir=pdos), REPORT_KEY)
    assert "- **E_F**: -0.5331 eV (saída do SCF base)" in report
    assert (
        "- **Bordas**: VBM(bands) = -0.5283 eV, CBM(bands) = 0.9657 eV "
        "(pasta de bandas (qe71_ilite_bands))"
    ) in report
    assert "- **boltz_mu_min**: -2.028 eV (VBM(bands) - 1.500 eV)" in report
    assert "contado na pasta de PDOS (qe71_ilite_pdos), janela externa de" in report
    assert "- **kpoint_path**: caminho da pasta de bandas (qe71_ilite_bands)" in report
    assert "## Orbitais na janela externa" in report
    assert "| Átomo | Espécie | Orbital | Fração | Multiplicidade | Contado |" in report
    assert "| 81 | Hg | wfc#4(d) |" in report


def test_the_fermi_level_of_a_folder_serves_without_the_scfs_output(bands):
    scf = dataclasses.replace(ilite(), scf_fermi=None, scf_fermi_kind=None, scf_lumo=None)
    result = plan(scf, bands_dir=bands, num_wann=147)
    assert result.ok, result.errors and NO_FERMI not in result.notes
    assert result.auto["boltz_mu_min"] == -2.028
    report = text_of(result, REPORT_KEY)
    assert "- **E_F**: -0.5330 eV (pasta de bandas (qe71_ilite_bands))" in report
    asked = plan(scf, num_wann=147, kpath=PATH)
    assert set(ENERGY_KEYS) <= set(asked.problems) and NO_FERMI in asked.notes


def test_a_folder_of_another_structure_is_said(bands):
    shifted = dataclasses.replace(bands, fermi=-0.4, cell=bands.cell * 1.01)
    result = plan(bands_dir=shifted, num_wann=147)
    assert "difere do SCF base em 0.133 eV" in result.advice["bands_dir"]
    assert CELL_DIFFERS in result.advice["kpath"]
    assert CELL_DIFFERS in text_of(result, REPORT_KEY)


def test_the_checks_warn_under_num_wann(bands, pdos):
    result = plan(bands_dir=bands, pdos_dir=pdos, num_wann=30)
    assert "a janela congelada tem" in result.advice["num_wann"] and result.ok


def test_the_four_paths_go_to_the_fingerprint_with_their_keys(bands, pdos, thermo, tmp_path):
    bulk = read_scf(FIXTURES / "qe71_ilite_thermo" / "scf-base.in")
    values = {"bands_dir": bands, "pdos_dir": pdos, "thermo_dir": thermo, "bulk_scf": bulk}
    scf = ilite()

    def written() -> str:
        found = sources(TYPE, scf, TYPE.fields(scf, JOBS), values)
        assert [s.key for s in found] == ["", "bands", "pdos", "thermo_pw", "bulk_scf"]
        return fingerprint_text(TYPE, "W", found, FIXTURES, datetime(2026, 11, 28))

    portuguese = written()
    assert "| Pasta do cálculo de bandas (`bands`) | `qe71_ilite_bands` |" in portuguese
    i18n.install("en")
    try:
        english = written()
    finally:
        i18n.install("pt")
    assert english != portuguese and "(`bands`)" in english
    expected = {
        "bands": "qe71_ilite_bands",
        "pdos": "qe71_ilite_pdos",
        "thermo_pw": "qe71_ilite_thermo",
        "bulk_scf": "qe71_ilite_thermo/scf-base.in",
    }
    assert read_sources(portuguese) == read_sources(english) == expected
    assert Path(ILITE).name == "qe71_ilite_wannier"


# -- spec 126: SCDM's μ and σ from the PDOS folder -------------------------------------------------
@pytest.fixture(scope="module")
def al_pdos():
    """The Al fixture's PDOS run, whose NSCF reaches 86 eV: Vitale's rule holds."""
    return read_pdos_folder(FIXTURES / "al_pdos_flat")


SCDM_EXAMPLE = {**EXAMPLE, "projections": SCDM}


def test_the_rule_fills_mu_and_sigma_from_the_al_pdos(al_pdos):
    result = plan(**SCDM_EXAMPLE, pdos_dir=al_pdos)
    assert result.ok, result.errors
    assert (result.auto["scdm_mu"], result.auto["scdm_sigma"]) == (-19.713, 12.713)  # −19.71, 12.71
    pw2wan = text_of(result, "pw2wan").splitlines()
    assert "   scdm_mu = -19.713" in pw2wan and "   scdm_sigma = 12.713" in pw2wan
    assert "scdm_mu" not in result.advice
    report = text_of(result, REPORT_KEY)
    assert "- **Projeções iniciais**: SCDM (auto_projections)" in report
    assert "- **scdm_mu**: -19.713 eV (regra de Vitale: μ_fit - 3 σ_fit)" in report
    assert "- **scdm_sigma**: 12.713 eV (regra de Vitale: σ_fit)" in report
    assert (
        "- **Ajuste da projetabilidade**: μ_fit = 18.426 eV, σ_fit = 12.713 eV (62 estados, de "
        "-3.23 a 86.38 eV; média de p_nk 0.00 no último 1 eV)"
    ) in report
    assert "Regra de Vitale" not in report


def test_the_slabs_pdos_does_not_reach_the_low_projectability(pdos):
    result = plan(**SCDM_EXAMPLE, pdos_dir=pdos)
    assert result.problems["scdm_mu"] == "Preencha μ do SCDM (scdm_mu, eV)"
    assert result.problems["scdm_sigma"] == "Preencha σ do SCDM (scdm_sigma, eV)"
    assert "scdm_mu" not in result.auto and not result.ok
    note = result.advice["scdm_mu"]
    assert note == (
        "O NSCF da PDOS não chega aos estados de projetabilidade baixa (média 0.36 no último 1 eV, "
        "até 5.74 eV): a regra de Vitale extrapolaria (μ = -9.04 eV). Digite μ e σ do SCDM, ou "
        "refaça a PDOS com mais bandas"
    )
    assert note in result.notes
    typed = plan(**SCDM_EXAMPLE, pdos_dir=pdos, scdm_mu=-9.0, scdm_sigma=4.183)
    assert typed.ok and "scdm_mu" not in typed.advice
    report = text_of(typed, REPORT_KEY)
    assert "- **scdm_mu**: -9.000 eV (digitado)" in report
    assert "- **scdm_sigma**: 4.183 eV (digitado)" in report
    assert "μ_fit = 3.511 eV, σ_fit = 4.183 eV (3432 estados, de -115.41 a 5.74 eV" in report
    assert "- **Regra de Vitale**: O NSCF da PDOS não chega" in report


def test_a_pdos_folder_without_projectabilities_says_so(pdos):
    bare = dataclasses.replace(pdos, projectability=None)
    note = plan(**SCDM_EXAMPLE, pdos_dir=bare).advice["scdm_mu"]
    assert note.startswith(
        "A saída do projwfc.x da pasta de PDOS não tem as projetabilidades (|psi|^2). Digite"
    )


def test_geracao_md_names_the_random_projections(bands):
    report = text_of(plan(bands_dir=bands, num_wann=147), REPORT_KEY)
    assert "- **Projeções iniciais**: Aleatórias (random)" in report and "scdm" not in report
    scdm = text_of(plan(**SCDM_EXAMPLE, bands_dir=bands, scdm_mu=-9.0, scdm_sigma=4.0), REPORT_KEY)
    assert "- **Regra de Vitale**: sem a pasta de PDOS" in scdm


# -- review: what the plan says about the structure, the energies and the SCF --------------------
def test_a_boltz_2d_dir_other_than_the_slabs_is_said():
    slab = ilite()  # vacuum along z
    advice = {d: TYPE.plan(slab, {**EXAMPLE, "boltz_2d_dir": d}, JOBS).advice for d in "xyz"}
    assert "boltz_2d_dir" not in advice["z"]
    assert "vácuo ao longo de z, mas boltz_2d_dir = x" in advice["x"]["boltz_2d_dir"]
    assert "vácuo ao longo de z, mas boltz_2d_dir = y" in advice["y"]["boltz_2d_dir"]
    as_bulk = TYPE.plan(slab, {**EXAMPLE, "boltz_2d_dir": "no"}, JOBS)
    assert "vácuo ao longo de z, mas boltz_2d_dir = no" in as_bulk.advice["boltz_2d_dir"]
    assert as_bulk.ok


def test_a_bulk_with_no_direction_says_nothing_of_it():
    bulk = read_scf(FIXTURES / "qe71_ilite_thermo" / "scf-base.in")
    result = TYPE.plan(bulk, {"num_wann": 10, "kpath": PATH, "boltz_2d_dir": "no"}, JOBS)
    assert "boltz_2d_dir" not in result.advice


def test_a_hidden_bulk_scf_is_not_in_the_fingerprint():
    """The bulk SCF field shows only with a direction x, y or z: with ``no`` the plan ignores it, and
    so does ``fingerprint.md``."""
    bulk = read_scf(FIXTURES / "qe71_ilite_thermo" / "scf-base.in")
    scf = ilite()
    fields = TYPE.fields(scf, JOBS)
    shown = sources(TYPE, scf, fields, {"bulk_scf": bulk, "boltz_2d_dir": "z"})
    hidden = sources(TYPE, scf, fields, {"bulk_scf": bulk, "boltz_2d_dir": "no"})
    assert [s.key for s in shown] == ["", "bulk_scf"]
    assert [s.key for s in hidden] == [""]


def test_the_energy_comment_stays_on_the_line_of_the_computed_value():
    """Only the ``_min`` ends computed: their rule is on their own lines, none on the typed ``_max``."""
    typed = {key: EXAMPLE[key] for key in ("dis_win_max", "dis_froz_max")}
    win = text_of(plan(**typed), "win").splitlines()
    by_key = {line.split("=")[0].strip(): line for line in win if "=" in line}
    assert "!" not in by_key["dis_win_max"] and "!" not in by_key["dis_froz_max"]
    assert "! froz_min - 5.000 eV" in by_key["dis_win_min"]
    assert "! mu_min - 10 kT(900 K)" in by_key["dis_froz_min"]
    both = text_of(plan(), "win").splitlines()  # every energy computed: the user's layout
    by_key = {line.split("=")[0].strip(): line for line in both if "=" in line}
    assert "! froz_min - 5.000 eV" not in by_key["dis_win_min"]
    assert "!" in by_key["dis_win_max"] and " / " in by_key["dis_win_max"]


def test_the_ask_for_windows_note_needs_a_missing_energy():
    scf = dataclasses.replace(ilite(), scf_fermi=None, scf_fermi_kind=None)
    values = {**TYPED, **{key: EXAMPLE[key] for key in ENERGY_KEYS}, "num_wann": 147, "kpath": PATH}
    assert NO_FERMI not in TYPE.plan(scf, values, JOBS).notes
    assert NO_FERMI in TYPE.plan(scf, {**values, "dis_win_min": None}, JOBS).notes


def test_an_odd_electron_count_with_nspin_one_is_said():
    odd = ilite()  # 439 electrons
    assert any("439 elétrons" in note for note in plan(odd).notes)
    even = dataclasses.replace(odd, scf_electrons=440.0)
    assert not any("elétrons com nspin = 1" in note for note in plan(even).notes)
    unknown = dataclasses.replace(odd, scf_electrons=None)
    assert not any("elétrons com nspin = 1" in note for note in plan(unknown).notes)


def test_scdm_alone_writes_geracao_md(bands):
    typed = {**EXAMPLE, "projections": SCDM, "scdm_mu": -9.0, "scdm_sigma": 4.183}
    result = TYPE.plan(ilite(), typed, JOBS)
    assert REPORT_KEY in [f.key for f in result.files]
    assert "auto_projections" in text_of(result, REPORT_KEY) or "SCDM" in text_of(
        result, REPORT_KEY
    )
    assert REPORT_KEY not in [f.key for f in plan(**EXAMPLE).files]


def test_a_bands_folder_with_a_top_band_under_the_outer_window_is_said(bands):
    """The ilite bands folder has 41 bands, the last one from 4.0015 eV up: with nbnd = 41 an outer
    window up to 4.2 eV is cut by it, one up to 3.9 eV is not."""
    cut = plan(bands_dir=bands, nbnd=41, dis_win_max=4.2)
    assert "a banda 41 (a mais alta do NSCF)" in cut.advice["dis_win_max"]
    assert "dis_win_max" not in plan(bands_dir=bands, nbnd=41, dis_win_max=3.9).advice
