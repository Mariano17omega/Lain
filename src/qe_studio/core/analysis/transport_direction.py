"""The BoltzWann tensors along a direction n (spec 124 R3), without Qt.

Each quantity is the component of its tensor along the unit vector ``n̂ = n/|n|``, ``n̂ᵀT n̂``, over
the axes of the plane block (``TransportSet.axes``): the Seebeck ``S_n`` measured along n with the
gradient along n, σ_n, (σS)_n and K_n. The power factor is ``PF_n = n̂ᵀ(Sᵀσ S)n̂``, which is not
``S_n²σ_n``, and ``κ_e,n = K_n − T·PF_n`` (``n̂ᵀκ_e n̂`` by linearity, from K and Sᵀσ S, not from
κ_e, whose zeroed diagonals would leak into it), so ``T·PF_n + κ_e,n = K_n``. A κ_e,n at or below
``NOISE_RATIO``·K_n, or at a point of the gap, is 0, as on the diagonals; ``ZT_e,n = T·PF_n/κ_e,n`` and
``ZT_n = T·PF_n/(κ_e,n + κ_L)``, 0 where they are not finite. The surface correction is applied before (``TransportSet.scaled``).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .transport import NOISE_RATIO, TransportSet

__all__ = ["Along", "along", "project"]


def project(t: np.ndarray, unit: np.ndarray) -> np.ndarray:
    """``n̂ᵀT n̂`` of each ``(..., d, d)`` tensor along ``unit`` (``(d,)``)."""
    return np.einsum("i,...ij,j->...", unit, t, unit)


def _finite(values: np.ndarray) -> np.ndarray:
    return np.where(np.isfinite(values), values, 0.0)


@dataclass(frozen=True, eq=False)
class Along:
    """The quantities along n on the (μ, T) grid, ``(nμ, nT)``, with ``TransportSet``'s names."""

    temperature: np.ndarray  # (nT,) K
    seebeck: np.ndarray
    sigma: np.ndarray
    sigma_s: np.ndarray
    k: np.ndarray
    kappa_e: np.ndarray  # K_n − T·PF_n, 0 where it lost its digits or in the gap
    pf: np.ndarray  # n̂ᵀ(Sᵀσ S)n̂
    zte: np.ndarray  # T·PF_n / κ_e,n
    noise: np.ndarray  # κ_e,n ≤ 1e-6·K_n at a good point

    def zt(self, kappa_l: np.ndarray) -> np.ndarray:
        """``T·PF_n / (κ_e,n + κ_L)``; ``kappa_l`` is κ_L (W/(m·K)) at each T of the grid."""
        kl = np.asarray(kappa_l, dtype=float).reshape(1, -1)
        with np.errstate(divide="ignore", invalid="ignore"):
            value = self.pf * self.temperature[None, :] / (self.kappa_e + kl)
        return _finite(value)


def along(transport: TransportSet, n: Sequence[float] | np.ndarray) -> Along:
    """The tensors of ``transport`` along ``n``, given on the block's axes (any length but zero).

    Raises ``ValueError`` when ``n`` has not one component per axis of the block, or is zero or not
    finite."""
    vector = np.asarray(n, dtype=float)
    if vector.shape != (transport.dim,):
        raise ValueError(f"direction {vector.tolist()} has not {transport.dim} components")
    norm = float(np.linalg.norm(vector))
    if not np.isfinite(norm) or norm == 0.0:
        raise ValueError(f"direction {vector.tolist()} is zero or not finite")
    unit = vector / norm
    k = project(transport.k, unit)
    pf = project(transport.power, unit)
    temperature = transport.temperature[None, :]
    kappa_e = k - temperature * pf
    with np.errstate(invalid="ignore"):
        noise = ~transport.bad & (kappa_e <= NOISE_RATIO * k)
    kappa_e = np.where(noise | transport.bad, 0.0, kappa_e)
    with np.errstate(divide="ignore", invalid="ignore"):
        zte = _finite(pf * temperature / kappa_e)
    return Along(
        transport.temperature,
        project(transport.seebeck, unit),
        project(transport.sigma, unit),
        project(transport.sigma_s, unit),
        k,
        kappa_e,
        pf,
        zte,
        noise,
    )
