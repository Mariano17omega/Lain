"""The DOS of BoltzWann next to projwfc.x's (spec 113, the script's ``plot_wannier_pure.py:512-541``).

Both smear each state with a Gaussian, of different widths: projwfc.x with ``exp(−x²)/√π``,
``x = ΔE/degauss`` (degauss in Ry), BoltzWann with its fixed smearing ``w`` (eV) in the same form.
As a normal distribution, their standard deviations are ``σ = degauss·Ry/√2`` and ``σ = w/√2``. To
compare the curves, the narrower BoltzWann DOS gets the extra broadening that makes it as wide:
``σ_extra = √(σ_qe² − σ_bw²)`` (Gaussians add in quadrature).

A gap of the DFT bands should hold no state; ``gap_integral`` integrates the DOS inside one, leaving
3σ of the smearing tail at each edge, as a measure of the spurious states of the interpolation.
"""

from __future__ import annotations

import math

import numpy as np

__all__ = ["RY_EV", "broaden", "gap_integral", "gaussian_sigmas"]

RY_EV = 13.605693122994  # eV, the script's (CODATA 2018)


def gaussian_sigmas(degauss_ry: float, width_ev: float) -> tuple[float, float, float]:
    """``(σ_qe, σ_bw, σ_extra)`` in eV (``:524-527``)."""
    s_qe = degauss_ry * RY_EV / math.sqrt(2)
    s_bw = width_ev / math.sqrt(2)
    return s_qe, s_bw, math.sqrt(max(s_qe**2 - s_bw**2, 0.0))


def broaden(dos: np.ndarray, step: float, sigma: float) -> np.ndarray:
    """``dos`` on an even grid of ``step`` (eV) convolved with a Gaussian of ``sigma`` (eV), zero
    outside the grid (``:528``)."""
    from scipy.ndimage import gaussian_filter1d

    if sigma <= 0 or step <= 0:
        return np.array(dos, dtype=float)
    return gaussian_filter1d(np.asarray(dos, float), sigma / step, mode="constant")


def gap_integral(
    energy: np.ndarray, dos: np.ndarray, sigma: float, lo: float, hi: float
) -> tuple[float, float, float] | None:
    """``(start, end, ∫DOS)`` over the gap ``[lo, hi]`` less 3σ at each edge; None when the gap is
    narrower than 6σ (``:531-536``)."""
    start, end = lo + 3 * sigma, hi - 3 * sigma
    if end <= start:
        return None
    energy = np.asarray(energy, float)
    inside = (energy > start) & (energy < end)
    step = float(energy[1] - energy[0]) if len(energy) > 1 else 0.0
    return start, end, float(np.asarray(dos, float)[inside].sum() * step)
