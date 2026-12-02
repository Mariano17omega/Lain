"""Spec 111 R5: the energy windows of the ``.win`` from the SCF's Fermi level (``wannier/windows.py``)."""

import dataclasses

import pytest

from qe_studio.core.calc_create.scf_info import read_scf
from qe_studio.core.calc_create.types import by_id
from qe_studio.core.calc_create.wannier.windows import (
    ENERGY_KEYS,
    FROZ_MAX,
    FROZ_MIN,
    MU_MAX,
    MU_MIN,
    NO_FERMI,
    T_MAX,
    WIN_MAX,
    WIN_MIN,
    Edges,
    order_problems,
    scf_edges,
    tail,
    tail_problems,
    windows,
)

from calc_helpers import JOBS
from conftest import FIXTURES

EXAMPLE_FERMI = -0.533  # the user's E_F, as their .win rounds it (scf.out: -0.5331 eV)
USER = {  # the six energies of the user's ilite.win
    MU_MIN: -2.033,
    MU_MAX: 1.967,
    FROZ_MIN: -5.544,
    FROZ_MAX: 0.467,
    WIN_MIN: -10.533,
    WIN_MAX: 4.467,
}


def test_the_rules_from_the_fermi_level():
    found = windows(Edges(EXAMPLE_FERMI, EXAMPLE_FERMI))
    assert found.mu_min == USER[MU_MIN]  # E_F - 1.5, as the user's
    assert found.mu_max == 0.467  # E_F + 1.0: no conduction band edge without the bands folder
    assert tail() == pytest.approx(0.77556, abs=1e-5)
    assert (found.froz_min, found.froz_max) == (-2.809, 1.243)
    assert (found.win_min, found.win_max) == (-7.809, 5.243)
    assert found.rules == {
        MU_MIN: "E_F - 1.500 eV",
        MU_MAX: "E_F + 1.000 eV",
        FROZ_MIN: "mu_min - 10 kT(900 K)",
        FROZ_MAX: "mu_max + 10 kT(900 K)",
        WIN_MIN: "froz_min - 5.000 eV",
        WIN_MAX: "froz_max + 4.000 eV",
    }


@pytest.mark.parametrize("fermi", [EXAMPLE_FERMI, -0.5331, 3.14159, -7.0, 0.0])
def test_the_frozen_window_keeps_the_fermi_tails_after_rounding(fermi):
    """The rule of the user's check_janelas.py: μ ± 10 kT at the hottest temperature stays inside the
    frozen window, which is rounded outwards; the outer one holds the frozen one."""
    found = windows(Edges(fermi, fermi + 1.2))
    assert found.froz_min <= found.mu_min - tail(T_MAX) + 1e-12
    assert found.froz_max >= found.mu_max + tail(T_MAX) - 1e-12
    assert found.win_min < found.froz_min and found.froz_max < found.win_max
    values = found.by_key()
    assert all(round(v, 3) == v for v in values.values() if v is not None)  # 3 decimals
    assert order_problems(values) == [] and tail_problems(values) == []


def test_a_typed_value_stays_and_the_next_window_starts_from_it():
    found = windows(Edges(EXAMPLE_FERMI, EXAMPLE_FERMI), typed={MU_MAX: 1.967, WIN_MIN: -10.533})
    assert found.mu_max == 1.967 and MU_MAX not in found.rules
    assert found.froz_max == 2.743  # 1.967 + 0.776, up
    assert found.win_max == 6.743
    assert found.win_min == -10.533 and WIN_MIN not in found.rules


def test_without_edges_only_what_was_typed():
    found = windows(None, typed={MU_MIN: -1.0})
    assert (found.mu_min, found.mu_max, found.froz_min, found.win_min) == (
        -1.0,
        None,
        -1.776,
        -6.776,
    )
    assert found.froz_max is None and found.win_max is None


def test_homo_and_lumo_name_the_edges():
    edges = scf_edges(-1.0, 0.5, "homo_lumo")
    assert edges == Edges(-1.0, 0.5, "HOMO", "LUMO")
    found = windows(edges)
    assert (found.mu_min, found.mu_max) == (-2.5, 1.5)
    assert found.rules[MU_MIN] == "HOMO - 1.500 eV" and found.rules[MU_MAX] == "LUMO + 1.000 eV"
    assert scf_edges(-1.0, None, "homo") == Edges(-1.0, -1.0, "HOMO", "HOMO")
    assert scf_edges(-0.5331, None, "fermi") == Edges(-0.5331, -0.5331)
    assert scf_edges(None, None, None) is None


def test_a_broken_order_is_an_error_of_the_field():
    good = windows(Edges(0.0, 0.0)).by_key()
    assert order_problems(good) == []
    assert [key for key, __ in order_problems({**good, WIN_MIN: good[FROZ_MIN]})] == [FROZ_MIN]
    assert [key for key, __ in order_problems({**good, WIN_MAX: good[FROZ_MAX] - 1})] == [FROZ_MAX]
    inverted = {**good, FROZ_MIN: 1.0, FROZ_MAX: 0.5, WIN_MIN: 0.0, WIN_MAX: 2.0}
    assert order_problems(inverted)[0] == (
        FROZ_MAX,
        "dis_froz_max precisa ser maior ou igual a dis_froz_min: o wannier90.x para",
    )
    assert order_problems({**good, MU_MIN: 1.0, MU_MAX: 0.0})[0][0] == MU_MAX


def test_the_users_example_breaks_the_10_kt_rule_at_the_top():
    """Spec 111, decision 2: the user's dis_froz_max (0.467) is below boltz_mu_max (1.967)."""
    assert order_problems(USER) == []
    assert [key for key, __ in tail_problems(USER)] == [MU_MAX]


def ilite():
    return read_scf(FIXTURES / "qe71_ilite_wannier" / "scf.in")


def test_the_scf_output_gives_the_fermi_level():
    scf = ilite()
    assert (scf.scf_fermi, scf.scf_lumo, scf.scf_fermi_kind) == (-0.5331, None, "fermi")
    assert scf.scf_bands == 264


def energy_fields(scf):
    return {f.id: f for f in by_id("wannier90").input_fields(scf) if f.id in ENERGY_KEYS}


def test_with_the_output_the_energies_are_computed_when_empty():
    scf = ilite()
    fields = energy_fields(scf)
    assert all(f.auto and not f.required and f.standard for f in fields.values())
    assert all(f.hint == "vazio = calculado do E_F do SCF" for f in fields.values())
    plan = by_id("wannier90").plan(scf, {"num_wann": 147}, JOBS)
    assert {key: plan.auto[key] for key in ENERGY_KEYS} == {
        MU_MIN: -2.033,
        MU_MAX: 0.467,
        FROZ_MIN: -2.809,
        FROZ_MAX: 1.243,
        WIN_MIN: -7.809,
        WIN_MAX: 5.243,
    }
    assert "saem do E_F" in plan.advice[MU_MAX]  # no conduction band edge is known
    assert NO_FERMI not in plan.notes


def test_without_the_output_nor_a_folder_the_energies_are_asked_for():
    """Spec 112: the fields stay ``auto`` (a bands or PDOS folder may give E_F), and the plan asks for
    what nothing computes."""
    scf = dataclasses.replace(ilite(), scf_fermi=None, scf_fermi_kind=None)
    fields = energy_fields(scf)
    assert all(f.auto and not f.required for f in fields.values())
    assert all(f.hint == "vazio = calculado das pastas de bandas ou PDOS" for f in fields.values())
    plan = by_id("wannier90").plan(scf, {"num_wann": 147}, JOBS)
    assert NO_FERMI in plan.notes
    assert set(ENERGY_KEYS) <= set(plan.problems) and not plan.ok
    typed = by_id("wannier90").plan(scf, {"num_wann": 147, **USER}, JOBS)
    assert not set(ENERGY_KEYS) & set(typed.problems)


def test_a_window_typed_out_of_order_marks_its_field():
    plan = by_id("wannier90").plan(ilite(), {"num_wann": 147, WIN_MIN: -1.0}, JOBS)
    assert plan.problems[FROZ_MIN] == (
        "dis_froz_min precisa ficar dentro da janela externa (acima de dis_win_min)"
    )
    assert not plan.ok
