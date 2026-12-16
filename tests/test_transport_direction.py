"""The BoltzWann tensors along a direction n (spec 124 R3): no Qt.

The real grids are the user's MeHg slab (``qe71_ilite_wannier``, the plane block ``xy``, σ_xy up to
half of σ_xx); the bulk's 3×3 with xz ≠ 0 is synthetic: the repository has no monoclinic bulk run.
"""

from __future__ import annotations

import numpy as np
import pytest

from qe_studio.core.analysis.transport import TransportSet
from qe_studio.core.analysis.transport_direction import along, project
from qe_studio.core.qe.wannier90.boltzwann import COMPONENTS, load_boltz
from test_transport import KAPPA, SEEBECK, SIGMA, synthetic, transport

from conftest import FIXTURES

RUN = FIXTURES / "qe71_ilite_wannier"
NAMES = ("seebeck", "sigma", "sigma_s", "k", "kappa_e")
KAPPA_L = 3.0


@pytest.fixture(scope="module")
def real() -> TransportSet:
    grids = {kind: load_boltz(RUN / f"ilite_{kind}.dat", n) for kind, n in COMPONENTS.items()}
    return TransportSet.from_grids(
        grids["seebeck"], grids["elcond"], grids["sigmas"], grids["kappa"], "z"
    )


def kappa_l(t: TransportSet) -> np.ndarray:
    return np.full(len(t.temperature), KAPPA_L)


@pytest.mark.parametrize("n", [(1.0, 0.0), (2.0, 0.0), (0.0, -3.0)])
def test_an_axis_gives_that_diagonal(real, n):
    """n = (1, 0) and (2, 0) draw the xx curve, n = (0, −3) the yy one, digit for digit."""
    i = 0 if n[0] else 1
    found = along(real, n)
    for name in NAMES:
        assert np.array_equal(getattr(found, name), getattr(real, name)[..., i, i], equal_nan=True)
    assert np.array_equal(found.pf, real.pf[..., i], equal_nan=True)
    assert np.array_equal(found.zte, real.zte[..., i], equal_nan=True)
    assert np.array_equal(found.zt(kappa_l(real)), real.zt(kappa_l(real))[..., i], equal_nan=True)


def test_the_diagonal_of_the_plane(real):
    found = along(real, (1.0, 1.0))
    s, sigma = real.seebeck, real.sigma
    expected_sigma = (sigma[..., 0, 0] + 2 * sigma[..., 0, 1] + sigma[..., 1, 1]) / 2
    expected_s = (s[..., 0, 0] + s[..., 0, 1] + s[..., 1, 0] + s[..., 1, 1]) / 2
    np.testing.assert_allclose(found.sigma, expected_sigma, rtol=1e-12)
    np.testing.assert_allclose(found.seebeck, expected_s, rtol=1e-12, atol=1e-20)
    # The power factor is n̂ᵀ(Sᵀσ S)n̂, not S_n²σ_n: on this slab they differ.
    naive = found.seebeck**2 * found.sigma
    assert not np.allclose(found.pf, naive, rtol=1e-3)


@pytest.mark.parametrize("n", [(1.0, 1.0), (1.0, -0.3), (0.2, 5.0)])
def test_t_pf_plus_kappa_e_is_k_along_n(real, n):
    found = along(real, n)
    t = real.temperature[None, :]
    valid = np.isfinite(found.kappa_e)
    assert valid.any()
    error = np.abs(t * found.pf + found.kappa_e - found.k)[valid] / np.abs(found.k[valid])
    assert float(error.max()) < 1e-12
    np.testing.assert_allclose(found.zte[valid], (t * found.pf / found.kappa_e)[valid], rtol=1e-14)
    zt = found.zt(kappa_l(real))
    np.testing.assert_allclose(zt[valid], (t * found.pf / (found.kappa_e + KAPPA_L))[valid])


def test_the_surface_correction_scales_what_is_per_volume(real):
    plain, scaled = along(real, (1.0, 1.0)), along(real.scaled(3.0), (1.0, 1.0))
    for name in ("sigma", "sigma_s", "k", "kappa_e", "pf"):
        np.testing.assert_allclose(getattr(scaled, name), getattr(plain, name) * 3.0, rtol=1e-12)
    np.testing.assert_array_equal(scaled.seebeck, plain.seebeck)
    np.testing.assert_allclose(scaled.zte, plain.zte, rtol=1e-12)


def test_kappa_e_lost_to_cancellation_along_n_is_zero():
    """K along n = T·PF_n (1 + 1e-9): κ_e,n keeps less than seven digits of K_n."""
    found = synthetic(SIGMA, SEEBECK, KAPPA, temperatures=(50.0, 300.0))
    found["kappa"].data[0, 0, 0] = 50.0 * 1e-8 * 1e4 * (1 + 1e-9)  # K_xx at 50 K
    result = along(transport(found), (1.0, 0.0))
    assert result.noise[0].tolist() == [True, False]
    assert result.kappa_e[0, 0] == 0 and result.zte[0, 0] == 0
    assert np.isfinite(result.kappa_e[0, 1]) and np.isfinite(result.zte[0, 1])
    # Along y nothing is lost, even though κ_e,xx is zeroed on the diagonal.
    along_y = along(transport(found), (0.0, 1.0)).kappa_e
    assert (along_y > 0).all()


def test_a_bad_point_is_zero_along_n():
    found = synthetic(SIGMA, SEEBECK, KAPPA, mu=(0.0, 0.1))
    found["seebeck"].data[1] = 0.0  # S all zero
    found["sigmas"].data[1] = 0.0
    result = along(transport(found), (1.0, 1.0))
    for name in (*NAMES, "pf", "zte"):
        assert np.isfinite(getattr(result, name)).all(), name
    for name in ("seebeck", "sigma_s", "kappa_e", "pf", "zte"):
        assert (getattr(result, name)[1] == 0).all(), name
    assert (result.zte[0] > 0).all()


def test_the_bulk_3x3_with_xz_along_101():
    """A monoclinic-like bulk: σ and S with xz ≠ 0, ``boltz_2d_dir = no``, n = (1, 0, 1)."""
    sigma = np.array([[1.0e4, 0.0, 3.0e3], [0.0, 2.0e4, 0.0], [3.0e3, 0.0, 0.5e4]])
    seebeck = np.array([[1.0e-4, 0.0, 4.0e-5], [0.0, -2.0e-4, 0.0], [-1.0e-5, 0.0, 2.0e-4]])
    kappa = np.diag([1.0, 2.0, 0.5])
    result = transport(synthetic(sigma, seebeck, kappa), "no")
    found = along(result, (1.0, 0.0, 1.0))
    unit = np.array([1.0, 0.0, 1.0]) / np.sqrt(2.0)
    power = seebeck.T @ sigma @ seebeck
    assert found.pf[0, 0] == pytest.approx(unit @ power @ unit, rel=1e-12)
    assert found.seebeck[0, 0] == pytest.approx(unit @ seebeck @ unit, rel=1e-12)
    assert found.kappa_e[0, 0] == pytest.approx(unit @ (kappa - 300.0 * power) @ unit, rel=1e-12)
    assert found.pf[0, 0] != pytest.approx(found.seebeck[0, 0] ** 2 * found.sigma[0, 0], rel=1e-3)
    # The diagonals of the 3×3 follow R1 too: PF_xx = (Sᵀσ S)_xx.
    assert result.pf[0, 0] == pytest.approx(np.diag(power), rel=1e-12)


@pytest.mark.parametrize("n", [(0.0, 0.0), (1.0, 0.0, 0.0), (np.nan, 1.0)])
def test_a_zero_or_wrong_vector_is_refused(real, n):
    with pytest.raises(ValueError, match="direction"):
        along(real, n)


def test_project_is_n_t_n():
    t = np.arange(9.0).reshape(3, 3)
    unit = np.array([0.6, 0.8, 0.0])
    assert project(t, unit) == pytest.approx(unit @ t @ unit)
