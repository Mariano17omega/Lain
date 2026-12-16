"""Thermoelectric transport from the BoltzWann tensors (spec 113 R2.1): no Qt.

The real grids are the user's MeHg slab. Its MeHg states fill the gap, so no point of it is masked
(not even on the full 401 × 171 grid): the masks are checked on synthetic tables.
"""

from __future__ import annotations

import numpy as np
import pytest

from qe_studio.core.analysis.transport import (
    TransportSet,
    dft_gaps,
    off_plane,
    plane_block,
    spurious_states,
    tensor6,
    tensor9,
)
from qe_studio.core.qe.wannier90.bands import Label
from qe_studio.core.qe.wannier90.boltzwann import COMPONENTS, BoltzGrid, load_boltz

from conftest import FIXTURES

RUN = FIXTURES / "qe71_ilite_wannier"


@pytest.fixture(scope="module")
def grids() -> dict[str, BoltzGrid]:
    return {kind: load_boltz(RUN / f"ilite_{kind}.dat", n) for kind, n in COMPONENTS.items()}


@pytest.fixture(scope="module")
def real(grids) -> TransportSet:
    return TransportSet.from_grids(
        grids["seebeck"], grids["elcond"], grids["sigmas"], grids["kappa"], "z"
    )


def _six(t: np.ndarray) -> list[float]:
    return [t[0, 0], t[0, 1], t[1, 1], t[0, 2], t[1, 2], t[2, 2]]


def synthetic(
    sigma: np.ndarray,
    seebeck: np.ndarray,
    kappa: np.ndarray,
    temperatures: tuple[float, ...] = (300.0,),
    mu: tuple[float, ...] = (0.0,),
) -> dict[str, BoltzGrid]:
    """Tables with the same tensors at every (μ, T); σS as BoltzWann writes it, ``−σ·S``."""
    m, t = np.array(mu, float), np.array(temperatures, float)

    def table(values: list[float]) -> np.ndarray:
        return np.broadcast_to(np.array(values, float), (len(m), len(t), len(values))).copy()

    return {
        "seebeck": BoltzGrid(m, t, table(list(seebeck.reshape(9)))),
        "elcond": BoltzGrid(m, t, table(_six(sigma))),
        "sigmas": BoltzGrid(m, t, table(_six(-(sigma @ seebeck)))),
        "kappa": BoltzGrid(m, t, table(_six(kappa))),
    }


def transport(found: dict[str, BoltzGrid], normal: str = "z") -> TransportSet:
    return TransportSet.from_grids(
        found["seebeck"], found["elcond"], found["sigmas"], found["kappa"], normal
    )


# -- tensors -----------------------------------------------------------------------------------
def test_the_components_go_to_their_place_in_the_tensor():
    six = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])  # xx xy yy xz yz zz
    assert tensor6(six).tolist() == [[1, 2, 4], [2, 3, 5], [4, 5, 6]]
    nine = np.arange(1.0, 10.0)  # xx xy xz yx yy yz zx zy zz
    assert tensor9(nine).tolist() == [[1, 2, 3], [4, 5, 6], [7, 8, 9]]
    assert tensor6(np.zeros((4, 5, 6))).shape == (4, 5, 3, 3)


def test_the_plane_block_follows_boltz_2d_dir():
    t = tensor9(np.arange(1.0, 10.0))
    assert plane_block(t, "z").tolist() == [[1, 2], [4, 5]]  # xx xy / yx yy
    assert plane_block(t, "x").tolist() == [[5, 6], [8, 9]]  # yy yz / zy zz
    assert plane_block(t, "y").tolist() == [[1, 3], [7, 9]]  # xx xz / zx zz
    assert plane_block(t, "no") is t
    with pytest.raises(ValueError, match="boltz_2d_dir"):
        plane_block(t, "w")


def test_the_components_left_out_are_relative_to_the_plane(grids):
    found = dict(off_plane(grids["elcond"].data, "z"))
    assert set(found) == {"xz", "yz", "zz"}
    assert all(0 < value < 1e-2 for value in found.values())
    assert off_plane(grids["elcond"].data, "no") == []


# -- the real grids ----------------------------------------------------------------------------
def test_the_sign_convention_holds_and_sigma_s_changes_sign(real, grids):
    assert real.sign_error < 1e-3
    file_block = plane_block(tensor6(grids["sigmas"].data), "z")
    assert np.allclose(real.sigma_s, -file_block)
    # S = σ⁻¹·(σS) with the physical sign, at every point.
    assert np.allclose(np.linalg.solve(real.sigma, real.sigma_s), real.seebeck, rtol=1e-6)


def test_kappa_e_is_k_minus_t_st_sigma_s_at_one_point(real, grids):
    i, j = 20, 3  # μ − E_F = +0.5 eV, 300 K
    s9, s6 = grids["seebeck"].data[i, j], grids["elcond"].data[i, j]
    k6 = grids["kappa"].data[i, j]
    s = np.array([[s9[0], s9[1]], [s9[3], s9[4]]])
    sigma = np.array([[s6[0], s6[1]], [s6[1], s6[2]]])
    k = np.array([[k6[0], k6[1]], [k6[1], k6[2]]])
    temperature = grids["seebeck"].temperature[j]
    assert temperature == 300.0
    expected = k - temperature * s.T @ sigma @ s
    assert real.kappa_e[i, j] == pytest.approx(expected, rel=1e-12)
    # PF = (Sᵀσ S)_ii (spec 124 R1), not the script's S_ii²·σ_ii: S_xx is small here, σ_xy is not.
    pf = np.diag(s.T @ sigma @ s)
    assert real.pf[i, j] == pytest.approx(pf, rel=1e-12)
    assert real.power[i, j] == pytest.approx(s.T @ sigma @ s, rel=1e-12)
    assert real.zte[i, j] == pytest.approx(pf * temperature / np.diag(expected), rel=1e-12)


def test_t_pf_plus_kappa_e_is_k_on_every_point(real):
    """T·PF_ii + κ_e,ii = K_ii (spec 124 R1): before, with S_ii²·σ_ii, it missed by up to 1.1 %."""
    t = real.temperature[None, :, None]
    k = np.diagonal(real.k, axis1=-2, axis2=-1)
    kappa_e = np.diagonal(real.kappa_e, axis1=-2, axis2=-1)
    valid = np.isfinite(kappa_e)
    assert valid.all()  # nothing of the real grids is masked
    assert float(np.max(np.abs(t * real.pf + kappa_e - k) / np.abs(k))) < 1e-12


def test_the_largest_pf_at_300_k_of_the_slab(real):
    """Without the surface correction: 2.759e-5 → 2.757e-5 (xx), 5.707e-5 → 5.685e-5 (yy)."""
    j = real.nearest_temperature(300.0)
    assert np.nanmax(real.pf[:, j], axis=0) == pytest.approx([2.757e-5, 5.685e-5], rel=2e-4)
    s, sigma = real.seebeck[:, j], real.sigma[:, j]
    old = np.diagonal(s, axis1=-2, axis2=-1) ** 2 * np.diagonal(sigma, axis1=-2, axis2=-1)
    assert np.nanmax(old, axis=0) == pytest.approx([2.759e-5, 5.707e-5], rel=2e-4)


def test_nothing_of_the_real_grids_is_masked(real):
    assert real.bad.sum() == 0 and real.noise.sum() == 0 and real.zte_infinite == 0
    assert np.isfinite(real.kappa_e).all() and real.axes == "xy" and real.dim == 2


# -- the masks, on synthetic tables ------------------------------------------------------------
SIGMA = np.diag([1.0e4, 2.0e4, 1.0])
SEEBECK = np.diag([1.0e-4, -2.0e-4, 0.0])
KAPPA = np.diag([1.0, 2.0, 0.1])


def test_a_singular_sigma_or_a_zero_s_is_drawn_as_zero_not_nan():
    found = synthetic(SIGMA, SEEBECK, KAPPA, mu=(0.0, 0.1, 0.2, 0.3))
    found["elcond"].data[1] = _six(np.array([[1.0, 1.0, 0], [1.0, 1.0, 0], [0, 0, 1.0]]))  # det = 0
    found["elcond"].data[2] = _six(np.diag([-1.0, 1.0, 1.0]))  # σ_xx ≤ 0
    found["seebeck"].data[3] = 0.0  # S all zero
    found["sigmas"].data[3] = 0.0
    result = transport(found)
    assert result.bad[:, 0].tolist() == [False, True, True, True]
    # No NaN (it would break every curve across the gap): the file's values, κ_e and ZT_e zero.
    for name in ("seebeck", "sigma", "sigma_s", "k", "kappa_e", "power", "zte"):
        assert np.isfinite(getattr(result, name)).all(), name
    assert (result.kappa_e[1:] == 0).all() and (result.zte[1:] == 0).all()
    assert (result.seebeck[3] == 0).all() and (result.pf[3] == 0).all()
    np.testing.assert_array_equal(result.sigma[1, 0], [[1.0, 1.0], [1.0, 1.0]])  # the file's


def test_kappa_e_lost_to_cancellation_is_zero_at_low_temperature():
    """K_xx = T·S_xx²·σ_xx (1 + 1e-9) at 50 K: κ_e,xx keeps less than seven digits of K."""
    temperatures = (50.0, 300.0)
    found = synthetic(SIGMA, SEEBECK, KAPPA, temperatures=temperatures)
    cancelled = 50.0 * 1e-8 * 1e4 * (1 + 1e-9)
    found["kappa"].data[0, 0, 0] = cancelled
    result = transport(found)
    assert result.noise[0, 0].tolist() == [True, False]  # xx at 50 K only
    assert not result.noise[0, 1].any()
    assert result.kappa_e[0, 0, 0, 0] == 0 and result.zte[0, 0, 0] == 0
    assert result.zte_infinite == 0  # a lost κ_e is not a κ_e of zero
    assert np.isfinite(result.kappa_e[0, 0, 1, 1]) and np.isfinite(result.zte[0, 1]).all()
    assert result.bad.sum() == 0  # σ is fine: only κ_e is lost


def test_a_kappa_e_of_zero_gives_no_infinite_zt():
    found = synthetic(SIGMA, SEEBECK, KAPPA)
    found["kappa"].data[0, 0, 0] = 300.0 * 1e-8 * 1e4  # κ_e,xx = 0 exactly
    result = transport(found)
    assert result.zte[0, 0, 0] == 0 and result.zte_infinite == 0


def test_the_full_tensor_with_no_2d_direction():
    result = transport(synthetic(SIGMA, SEEBECK, KAPPA), "no")
    assert result.dim == 3 and result.axes == "xyz" and result.bad.sum() == 0


def test_diagonal_s_and_sigma_keep_the_figures_of_merit_of_before():
    """With S and σ diagonal, (Sᵀσ S)_ii is S_ii²·σ_ii: PF, ZT_e and ZT as before spec 124."""
    result = transport(synthetic(SIGMA, SEEBECK, KAPPA, temperatures=(300.0, 600.0)))
    s, sigma, kappa = np.diag(SEEBECK)[:2], np.diag(SIGMA)[:2], np.diag(KAPPA)[:2]
    t = np.array([300.0, 600.0])[:, None]
    pf = s**2 * sigma
    kappa_e = kappa - t * pf
    assert result.pf[0] == pytest.approx(np.broadcast_to(pf, (2, 2)), rel=1e-15)
    assert result.zte[0] == pytest.approx(pf * t / kappa_e, rel=1e-14)
    kappa_l = np.array([2.0, 1.0])
    assert result.zt(kappa_l)[0] == pytest.approx(pf * t / (kappa_e + kappa_l[:, None]), rel=1e-14)


def test_the_grids_must_share_mu_and_t():
    found = synthetic(SIGMA, SEEBECK, KAPPA)
    other = found["kappa"]
    found["kappa"] = BoltzGrid(other.mu + 1.0, other.temperature, other.data)
    with pytest.raises(ValueError, match="kappa"):
        transport(found)


# -- figures of merit and the surface correction -----------------------------------------------
def test_zt_adds_kappa_l_and_scaled_multiplies_what_is_per_volume(real):
    kappa_l = np.full(len(real.temperature), 3.0)
    zt = real.zt(kappa_l)
    t = real.temperature[None, :, None]
    kappa_e = np.diagonal(real.kappa_e, axis1=-2, axis2=-1)
    assert zt == pytest.approx(real.pf * t / (kappa_e + 3.0), rel=1e-12)
    scaled = real.scaled(3.0181)
    assert scaled.factor == pytest.approx(3.0181)
    for name in ("sigma", "sigma_s", "k", "kappa_e", "pf"):
        assert getattr(scaled, name) == pytest.approx(getattr(real, name) * 3.0181, rel=1e-12)
    assert np.array_equal(scaled.seebeck, real.seebeck)
    assert np.array_equal(scaled.zte, real.zte, equal_nan=True)
    assert scaled.zt(kappa_l) == pytest.approx(
        real.pf * 3.0181 * t / (kappa_e * 3.0181 + 3.0), rel=1e-12
    )


def test_the_nearest_temperature(real):
    assert real.temperature[real.nearest_temperature(300.0)] == 300.0
    assert real.temperature[real.nearest_temperature(340.0)] == 300.0


# -- DFT gaps and spurious states --------------------------------------------------------------
def test_dft_gaps_merge_bands_and_keep_the_wide_gaps():
    ranges = [(-5.0, -2.0), (-2.5, -1.0), (-0.95, -0.5), (0.5, 2.0), (3.5, 4.0)]
    assert dft_gaps(ranges, -3.0, 3.0, 0.1) == [(-0.5, 0.5), (2.0, 3.0)]
    assert dft_gaps(ranges, -3.0, 3.0, 2.0) == []
    assert dft_gaps([], -3.0, 3.0, 0.1) == []


def test_a_wannier90_state_with_no_dft_state_nearby_is_spurious():
    labels = [Label("G", 0, 0.0, (0.0, 0.0, 0.0)), Label("X", 1, 0.5, (0.5, 0.0, 0.0))]
    labels.append(Label("G", 2, 1.0, (1.0, 0.0, 0.0)))  # Γ again at the end: checked once
    w90 = np.array([[-1.0, -1.0, -1.0], [0.3, 0.2, 0.3], [1.5, 1.5, 1.5]])  # (n_wann, nk)
    eig = np.array([[-1.001, 1.5, 4.0]])  # Γ on the mesh
    mesh = np.array([[0.0, 0.0, 0.0]])
    dft_x = np.array([0.0, 0.5, 1.0])
    dft = np.array([[-1.0, -1.02, -1.0], [1.5, 1.49, 1.5]])
    checks = spurious_states(
        labels,
        np.array([0.0, 0.5, 1.0]),
        w90,
        (-2.0, 1.0),
        (-2.0, 2.0),
        0.05,
        eig=eig,
        mesh=mesh,
        dft_x=dft_x,
        dft=dft,
    )
    assert [(c.label, c.source, c.mesh_index) for c in checks] == [
        ("G", "eig", 0),
        ("X", "bands", None),
    ]
    gamma, x = checks
    assert gamma.spurious == (0.3,) and gamma.n_frozen_dft == 1 and gamma.n_frozen_w90 == 2
    assert gamma.max_deviation == pytest.approx(0.001)
    assert gamma.marks == ((0.0, 0.3), (1.0, 0.3))  # at each end of the path
    assert x.spurious == (0.2,) and x.max_deviation == pytest.approx(0.02)
