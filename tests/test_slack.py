"""κ_L of the Slack model (spec 113 R2.2, R5; both averages, spec 122): no Qt."""

from __future__ import annotations

import numpy as np
import pytest

from qe_studio.core.analysis.bulk import BulkFacts
from qe_studio.core.analysis.slack import (
    hill_velocity,
    kappa_l,
    slack_info,
    slack_models,
)
from qe_studio.core.qe.thermo_pw import parse_thermo_output

from conftest import FIXTURES

THERMO = FIXTURES / "qe71_ilite_thermo"
BULK = dict(m_avg_u=20.9156, v_atom_a3=12.2726, n_prim=19)


@pytest.mark.parametrize("nu", [-0.5, 0.0, 0.27139, 0.4, 0.6])
def test_the_prefactor_is_the_research_projects_eq_18(nu):
    __, info = kappa_l(300.0, **BULK, v_l=6391.53, v_s=3569.0, nu=nu)
    gamma = info.gamma
    assert gamma == pytest.approx(1.5 * (1 + nu) / (2 - 3 * nu))
    assert info.a == pytest.approx(2.43e-6 / (1 - 0.514 / gamma + 0.228 / gamma**2), rel=1e-2)


def test_kappa_l_goes_as_one_over_t():
    temperatures = np.array([100.0, 200.0, 300.0, 600.0])
    values, __ = kappa_l(temperatures, **BULK, v_l=6391.53, v_s=3569.0, nu=0.27139)
    assert values * temperatures == pytest.approx(np.full(4, values[0] * 100.0), rel=1e-12)


def test_the_intermediate_values_follow_their_definitions():
    __, info = kappa_l(300.0, **BULK, v_l=6000.0, v_s=3000.0, nu=0.25)
    assert info.v_a == pytest.approx(((1 / 6000.0**3 + 2 / 3000.0**3) / 3) ** (-1 / 3))
    assert info.theta_a == pytest.approx(info.theta_d * 19 ** (-1 / 3))
    assert info.delta == pytest.approx(12.2726 ** (1 / 3))


@pytest.mark.parametrize(
    ("changes", "match"),
    [
        ({"nu": 2 / 3}, "ν"),
        ({"nu": 0.7}, "ν"),
        ({"nu": -1.0}, "ν"),
        ({"v_l": 0.0}, "velocidades"),
        ({"v_s": -1.0}, "velocidades"),
        ({"n_prim": 0}, "positivos"),
    ],
)
def test_values_outside_the_model_are_refused(changes, match):
    values = dict(BULK, v_l=6391.53, v_s=3569.0, nu=0.27139) | changes
    with pytest.raises(ValueError, match=match):
        kappa_l(300.0, **values)


def test_kappa_l_of_the_real_thermo_pw_output_and_bulk():
    """The user's illite bulk: the Hill V_P, V_G and ν of thermo_pw, and n_prim = 19, the number of
    atoms thermo_pw prints for its cell."""
    with open(THERMO / "scf-thermo.out", encoding="utf-8") as handle:
        thermo = parse_thermo_output(handle)
    bulk = BulkFacts.from_input((THERMO / "scf-base.in").read_text(encoding="utf-8"))
    assert thermo.sound is not None and thermo.hill is not None
    assert (thermo.sound.vp, thermo.sound.vg, thermo.hill.poisson) == (6391.53, 3568.997, 0.27139)
    assert thermo.atoms_per_cell == bulk.n_prim == 19
    assert thermo.sound.vp is not None and thermo.sound.vg is not None
    values, info = kappa_l(
        np.array([300.0]),
        bulk.m_avg,
        bulk.v_atom,
        bulk.n_prim,
        thermo.sound.vp,
        thermo.sound.vg,
        thermo.hill.poisson,
    )
    assert values[0] == pytest.approx(3.723, abs=5e-4)
    assert info.theta_d == pytest.approx(512.9, abs=0.05)
    assert info.gamma == pytest.approx(1.608, abs=5e-4)


def test_the_directional_average_of_thermo_pw_gives_its_debye_temperature():
    """Spec 122 R1: thermo_pw's "Average Debye sound velocity" in the same formulas gives the
    "Debye temperature" it prints, and κ_L(300 K) = 2.643 instead of Hill's 3.723."""
    with open(THERMO / "scf-thermo.out", encoding="utf-8") as handle:
        thermo = parse_thermo_output(handle)
    bulk = BulkFacts.from_input((THERMO / "scf-base.in").read_text(encoding="utf-8"))
    assert thermo.sound is not None and thermo.hill is not None
    assert thermo.sound.vp is not None and thermo.sound.vg is not None
    assert thermo.debye_velocity == 3544.333 and thermo.debye == 457.482
    models = slack_models(
        bulk.m_avg,
        bulk.v_atom,
        bulk.n_prim,
        thermo.sound.vp,
        thermo.sound.vg,
        thermo.hill.poisson,
        thermo.debye_velocity,
    )
    assert models.directional is not None
    assert models.directional.theta_d == pytest.approx(thermo.debye, abs=0.01)
    assert models.directional.theta_a == pytest.approx(171.44, abs=0.01)
    assert float(models.directional.at(300.0)) == pytest.approx(2.643, abs=5e-4)
    assert float(models.hill.at(300.0)) == pytest.approx(3.723, abs=5e-4)
    assert models.hill.gamma == models.directional.gamma  # ν is Hill's in both
    assert bulk.density == pytest.approx(thermo.density, rel=1e-5)  # the same cell
    assert models.used("directional")[0] == "directional" and models.used("hill")[0] == "hill"


def test_without_the_directional_velocity_hill_is_used():
    models = slack_models(**BULK, v_l=6391.53, v_s=3569.0, nu=0.27139, v_debye=None)
    assert models.directional is None and models.used("directional") == ("hill", models.hill)
    no_speed = slack_models(**BULK, v_l=6391.53, v_s=3569.0, nu=0.27139, v_debye=0.0)
    assert no_speed.directional is None


def test_the_model_goes_as_one_over_t_by_its_kt():
    info = slack_info(**BULK, v_a=hill_velocity(6391.53, 3569.0), nu=0.27139)
    values, same = kappa_l(np.array([150.0, 300.0]), **BULK, v_l=6391.53, v_s=3569.0, nu=0.27139)
    assert same == info and values == pytest.approx(info.kt / np.array([150.0, 300.0]))
    with pytest.raises(ValueError, match="velocidade média"):
        slack_info(**BULK, v_a=0.0, nu=0.27139)
