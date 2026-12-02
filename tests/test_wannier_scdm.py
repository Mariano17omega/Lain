"""Spec 126 R3: the projectabilities of projwfc.x and the rule of Vitale et al. for SCDM's μ and σ.

The numbers are those measured on the real outputs: the Al fixture (QE 7.3.1, its NSCF up to 86 eV) passes
the rule; the user's slab (``qe71_ilite_pdos``, 3432 states up to 5.74 eV) and bulk do not.
"""

from pathlib import Path

import numpy as np
import pytest
from scipy.special import erfc

from qe_studio.core.calc_create.wannier.scdm import (
    NO_PROJECTABILITY,
    NOT_CONVERGED,
    OUTSIDE,
    SHORT,
    ProjectabilityFit,
    fit_projectability,
    fit_summary,
    vitale,
)
from qe_studio.core.qe.projectability import read_projectabilities
from reference_helpers import needs_reference

from conftest import FIXTURES

AL = FIXTURES / "al_pdos_flat" / "al.projwfc.out"
SLAB = FIXTURES / "qe71_ilite_pdos" / "proj.out"
BULK = (
    Path(__file__).parents[1]
    / "Documentation"
    / "Exemplos_Thermo_PW_e_Wannier90"
    / "Bulk"
    / "2_PDOS"
    / "projwfc.out"
)
# As projwfc.x prints them (QE:PP/src/projwfc.f90:441-482): continuation lines of ``psi =``, a state
# with no projection over 0.001, and one whose band index and energy overflowed their format.
EXCERPT = """\
     Program PROJWFC v.7.1 starts on 28May2026 at  1: 2: 3

 k =   0.0000000000  0.0000000000  0.0000000000
==== e(   5) =   -31.01031 eV ====
     psi = 0.977*[# 217]+0.002*[# 184]+0.002*[# 192]+0.001*[#  19]+0.001*[#  27]
          +0.001*[#  55]+0.001*[# 179]+0.001*[# 187]+0.001*[# 215]

    |psi|^2 = 1.000
==== e(****) = *********** eV ====

    |psi|^2 = 0.500
==== e(   7) =     5.00000 eV ====

    |psi|^2 = 0.123
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "projwfc.out"
    path.write_text(text, encoding="utf-8")
    return path


def fit_of(path: Path) -> ProjectabilityFit:
    fit = fit_projectability(*read_projectabilities(path))
    assert fit is not None
    return fit


# -- the reader ------------------------------------------------------------------------------------
def test_every_state_of_the_al_output_is_read():
    energies, found = read_projectabilities(AL)
    assert energies.shape == found.shape == (62,)
    assert (energies[0], found[0]) == (pytest.approx(-3.22604), 1.0)
    assert (energies.min(), energies.max()) == (pytest.approx(-3.22604), pytest.approx(86.38252))
    assert found[4] == pytest.approx(0.925)  # e(5): the first p state


def test_continuation_lines_and_an_overflowed_state_are_skipped(tmp_path):
    energies, found = read_projectabilities(write(tmp_path, EXCERPT))
    assert energies.tolist() == [-31.01031, 5.0] and found.tolist() == [1.0, 0.123]


def test_a_rerun_appended_to_the_output_starts_over(tmp_path):
    first = EXCERPT.replace("-31.01031", "-99.00000")
    energies, __ = read_projectabilities(write(tmp_path, first + EXCERPT))
    assert energies.tolist() == [-31.01031, 5.0]


def test_an_output_without_projections_gives_nothing(tmp_path):
    energies, found = read_projectabilities(write(tmp_path, EXCERPT.split(" k =")[0]))
    assert energies.size == found.size == 0
    assert fit_projectability(energies, found) is None
    assert vitale(None).reason == NO_PROJECTABILITY


# -- the fit and the rule --------------------------------------------------------------------------
def test_the_al_fixture_passes_the_rule():
    """Started from the median of the energies: from μ = 0 the fit falls into μ_fit = 0.29."""
    fit = fit_of(AL)
    assert (fit.count, fit.tail_mean) == (62, 0.0)
    assert fit.mu_fit == pytest.approx(18.426, abs=1e-3)
    assert fit.sigma_fit == pytest.approx(12.713, abs=1e-3)
    rule = vitale(fit)
    assert rule.holds and (rule.mu, rule.sigma) == (-19.713, 12.713)
    assert fit_summary(fit) == (
        "μ_fit = 18.426 eV, σ_fit = 12.713 eV (62 estados, de -3.23 a 86.38 eV; média de p_nk 0.00 "
        "no último 1 eV)"
    )


def test_the_slab_stops_before_the_poorly_projected_states():
    fit = fit_of(SLAB)
    assert fit.count == 3432 and fit.tail_mean == pytest.approx(0.3607, abs=1e-4)
    rule = vitale(fit)
    assert not rule.holds and rule.mu is None and rule.sigma is None
    assert rule.reason == SHORT.format(p="0.36", e="5.74", mu="-9.04")
    assert rule.reason == (
        "O NSCF da PDOS não chega aos estados de projetabilidade baixa (média 0.36 no último 1 eV, "
        "até 5.74 eV): a regra de Vitale extrapolaria (μ = -9.04 eV)"
    )


def test_an_exact_erfc_gives_its_own_mu_and_sigma():
    energies = np.linspace(-10.0, 30.0, 400)
    fit = fit_projectability(energies, 0.5 * erfc((energies - 5.0) / 2.0))
    assert fit is not None and fit.tail_mean < 1e-6
    rule = vitale(fit)
    assert rule.holds and (rule.mu, rule.sigma) == (-1.0, 2.0)


def test_a_fit_centred_above_every_state_is_outside():
    energies = np.linspace(0.0, 10.0, 50)
    fit = fit_projectability(energies, 0.5 * erfc((energies - 15.0) / 3.0))
    assert fit is not None and fit.mu_fit == pytest.approx(15.0, abs=1e-3)
    assert vitale(fit).reason == OUTSIDE.format(mu="15.00", lo="0.00", hi="10.00")


@pytest.mark.parametrize(
    "fit",
    [
        fit_projectability(np.array([0.0, 1.0]), np.array([1.0, 0.0])),  # two states
        ProjectabilityFit(10, 0.0, 9.0, 0.0, 4.0, -1.0),  # a rising erfc
        ProjectabilityFit(10, 0.0, 9.0, 0.0, None, None),
    ],
)
def test_a_fit_that_did_not_converge_is_said(fit):
    assert vitale(fit).reason == NOT_CONVERGED


def test_a_fit_that_did_not_converge_is_told_in_the_report():
    fit = ProjectabilityFit(2, 0.0, 1.0, 0.5)
    assert (
        fit_summary(fit)
        == "não convergiu (2 estados, de 0.00 a 1.00 eV; média de p_nk 0.50 no último 1 eV)"
    )


@needs_reference
@pytest.mark.skipif(not BULK.is_file(), reason="the user's bulk PDOS run is not here")
def test_the_users_bulk_is_fitted_above_all_its_states():
    fit = fit_of(BULK)
    assert fit.count == 10140 and fit.mu_fit == pytest.approx(15.336, abs=1e-3)
    assert vitale(fit).reason == OUTSIDE.format(mu="15.34", lo="-23.94", hi="14.22")
