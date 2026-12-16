"""Spec 142: "Orbitais da PDOS", the third initial projections of the Wannier90 type (the plan, end to end).

The values are those the window passes, as in spec 112's tests: the folder fields hold what their readers
returned, and the rest is the user's example minus what the folders compute (``num_wann`` included).
"""

import dataclasses

import numpy as np
import pytest

from qe_studio.core.calc_create.surface.report import REPORT_KEY
from qe_studio.core.calc_create.types import FieldTable, shown_fields
from qe_studio.core.calc_create.types.wannier90_fields import PDOS, PROJECTIONS, RANDOM, SCDM
from qe_studio.core.calc_create.types.wannier90_orbitals import (
    NO_ORBITALS,
    NO_PDOS,
    SPIN_ORBIT,
)
from qe_studio.core.calc_create.wannier.sources import read_bands_folder, read_pdos_folder
from qe_studio.core.calc_create.writer import create_folder
from qe_studio.core.detection import detect_folder
from qe_studio.core.sniff import FileKind, SniffCache
from test_calc_wannier90 import EXAMPLE, TYPE, ilite, lines, text_of

from calc_helpers import JOBS
from conftest import FIXTURES

TYPED = {key: value for key, value in EXAMPLE.items() if key in ("kmesh", "nbnd")}
TABLE = (("O", "p", "1.95", "144"), ("C", "p", "1.44", "3"), ("Hg", "d", "2.98", "5"))


@pytest.fixture(scope="module")
def bands():
    return read_bands_folder(FIXTURES / "qe71_ilite_bands")


@pytest.fixture(scope="module")
def pdos():
    return read_pdos_folder(FIXTURES / "qe71_ilite_pdos")


def plan(**values):
    return TYPE.plan(ilite(), {**TYPED, **values}, JOBS)


def orbitals(bands, pdos, **values):
    return plan(bands_dir=bands, pdos_dir=pdos, projections=PDOS, **values)


def block(win: str) -> list[str]:
    rows = lines(win)
    start = rows.index("begin projections")
    return rows[start : rows.index("end projections") + 1]


# -- R1: three radio buttons, each with its own fields ----------------------------------------------
def test_each_method_shows_only_its_fields():
    fields = TYPE.fields(ilite(), JOBS)
    field = {f.id: f for f in fields}[PROJECTIONS]
    assert field.radio and field.choices == (RANDOM, SCDM, PDOS) and field.default == RANDOM
    own = {"scdm_mu", "scdm_sigma", "pdos_orbitals"}
    for choice, expected in (
        (RANDOM, set()),
        (SCDM, {"scdm_mu", "scdm_sigma"}),
        (PDOS, {"pdos_orbitals"}),
    ):
        shown = {f.id for f in shown_fields(fields, "padrao", {PROJECTIONS: choice})}
        assert shown & own == expected, choice


def test_random_and_scdm_write_what_they_did_before(bands, pdos):
    """With a PDOS folder, random keeps its three lines and its per-atom ``num_wann``."""
    result = plan(bands_dir=bands, pdos_dir=pdos)
    assert result.ok, result.errors
    assert block(text_of(result, "win")) == ["begin projections", "random", "end projections"]
    assert "pdos_orbitals" not in result.auto
    assert "Orbitais da PDOS" not in text_of(result, REPORT_KEY)


# -- R2, R3: the table, the .win and num_wann ------------------------------------------------------
def test_the_orbitals_of_the_window_fill_the_projections(bands, pdos):
    result = orbitals(bands, pdos)
    assert result.ok, result.errors
    table = result.auto["pdos_orbitals"]
    assert isinstance(table, FieldTable)
    assert table.headers == ("Espécie", "Orbital", "% da janela", "Funções") and table.rows == TABLE
    win = text_of(result, "win")
    assert block(win) == ["begin projections", "random", "O: p", "C: p", "Hg: d", "end projections"]
    assert result.auto["num_wann"] == 152 and "num_wann          = 152" in lines(win)
    assert "auto_projections" not in win and "scdm" not in text_of(result, "pw2wan")
    assert text_of(result, "pw2wan") == text_of(plan(bands_dir=bands, pdos_dir=pdos), "pw2wan")


def test_a_larger_num_wann_leaves_the_rest_random(bands, pdos):
    result = orbitals(bands, pdos, num_wann=160)
    assert result.ok, result.errors
    assert "8 funções ficam aleatórias" in result.advice["num_wann"]
    assert "num_wann          = 160" in lines(text_of(result, "win"))


def test_a_smaller_num_wann_blocks(bands, pdos):
    result = orbitals(bands, pdos, num_wann=140)
    assert not result.ok
    assert result.problems["num_wann"] == (
        "num_wann (140) é menor que as 152 funções das projeções da PDOS"
    )
    assert "ficam aleatórias" not in result.advice.get("num_wann", "")


def test_a_species_whose_atoms_differ_is_said(bands, pdos):
    """O p stays above 1 % in every one of the 48 O, so the slab says nothing; one O made silent does."""
    assert "pdos_orbitals" not in orbitals(bands, pdos).advice
    quiet = tuple(
        dataclasses.replace(s, cumulative=np.zeros_like(s.cumulative))
        if (s.species, s.l, s.atom)
        == ("O", "p", min(x.atom for x in pdos.series if x.species == "O"))
        else s
        for s in pdos.series
    )
    result = orbitals(bands, dataclasses.replace(pdos, series=quiet))
    assert result.ok, result.errors
    assert result.advice["pdos_orbitals"].startswith("O p: 47 de 48 átomos da espécie")
    assert result.auto["num_wann"] == 152  # Wannier90 still puts p on the 48 O


# -- R4: the edges ---------------------------------------------------------------------------------
def test_without_the_pdos_folder_it_is_asked_for(bands):
    result = plan(bands_dir=bands, projections=PDOS)
    assert result.problems["pdos_dir"] == NO_PDOS == "Preencha a pasta do cálculo de PDOS"
    assert not result.ok


def spin_orbit(pdos):
    first = pdos.series[0]
    return dataclasses.replace(pdos, series=(dataclasses.replace(first, j=0.5), *pdos.series[1:]))


def test_a_pdos_with_spin_orbit_turns_the_method_off(bands, pdos):
    assert TYPE.field_data(PROJECTIONS, ilite(), {"pdos_dir": pdos}) == {}
    assert TYPE.field_data(PROJECTIONS, ilite(), {"pdos_dir": spin_orbit(pdos)}) == {
        PDOS: SPIN_ORBIT
    }
    assert TYPE.field_data(PROJECTIONS, ilite(), {}) == {}
    result = orbitals(bands, spin_orbit(pdos))
    assert result.problems[PROJECTIONS] == SPIN_ORBIT and not result.ok
    assert plan(bands_dir=bands, pdos_dir=spin_orbit(pdos)).ok  # random still works


def test_a_window_without_orbitals_asks_for_another(bands, pdos):
    silent = tuple(
        dataclasses.replace(s, cumulative=np.zeros_like(s.cumulative)) for s in pdos.series
    )
    result = orbitals(bands, dataclasses.replace(pdos, series=silent))
    assert result.problems[PROJECTIONS] == NO_ORBITALS and not result.ok


def test_a_species_not_in_atoms_cart_is_named(bands, pdos):
    renamed = tuple(
        dataclasses.replace(s, species="Hg1") if s.species == "Hg" else s for s in pdos.series
    )
    result = orbitals(bands, dataclasses.replace(pdos, series=renamed))
    assert result.problems[PROJECTIONS] == (
        "A espécie Hg1 da PDOS não está entre os rótulos de atoms_cart"
    )


# -- R5: geracao.md ----------------------------------------------------------------------------------
def test_geracao_md_has_the_method_and_the_table(bands, pdos):
    report = text_of(orbitals(bands, pdos, num_wann=160), REPORT_KEY)
    assert "- **Projeções iniciais**: Orbitais da PDOS" in report
    assert "- **Funções das projeções da PDOS**: 152" in report
    assert "- **Funções aleatórias**: 8" in report
    assert "soma das projeções" not in report  # typed: the source is "digitado"
    assert "## Projeções da PDOS" in report and "| O | p | 1.95 | 144 |" in report
    assert "O: p\nC: p\nHg: d" in report
    automatic = text_of(orbitals(bands, pdos), REPORT_KEY)
    assert "152 (soma das projeções da pasta de PDOS (qe71_ilite_pdos)" in automatic


def test_the_files_are_known_by_content(tmp_path, bands, pdos):
    created = create_folder(tmp_path, TYPE, "ilite", orbitals(bands, pdos))
    folder = created.folder
    cache = SniffCache()
    assert cache.sniff(folder / "ilite.win").kind is FileKind.W90_WIN
    assert cache.sniff(folder / "ilite.pw2wan.in").kind is FileKind.PW2WAN_IN
    assert [r.kind for r in detect_folder(folder)] == ["wannier90"]
