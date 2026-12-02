"""The lattice thermal conductivity κ_L of the Slack model (spec 113 R2.2, spec 122).

A port of ``kappa_L_slack`` of the user's script (``plot_wannier_pure.py:289-307``), with the
equations of the research project (``Projeto_de_Pesquisa.pdf`` §5.4, eqs. 17–18) in the form of
Morelli & Slack:

- ``κ_L = A · M̄ · δ · n^(1/3) · θ_a³ / (γ² · T)`` (eq. 17), W/(m·K), with M̄ the mean atomic mass
  (u), ``δ = (V/atom)^(1/3)`` (Å) and n the atoms of the **primitive** cell;
- ``A = 0.849·3·∛4 / (20π³·(1 − 0.514/γ + 0.228/γ²)) · (k_B/ħ)³ · u · Å``, which is
  ``2.43·10⁻⁶ / (1 − 0.514/γ + 0.228/γ²)`` in these units (eq. 18; Julian, 1965);
- the Grüneisen parameter from Poisson's ratio, ``γ = (3/2)(1 + ν)/(2 − 3ν)``, finite and positive
  only for −1 < ν < 2/3 (Belomestnykh & Tesleva, 2004);
- the Debye temperature ``θ_D = (2πħ/k_B)·(3N/(4πV))^(1/3)·v_a`` (N/V the atomic density) and the
  acoustic one ``θ_a = θ_D·n^(-1/3)``.

The mean sound velocity v_a of the Debye model comes from one of two averages (spec 122):

- ``"directional"``, the default: thermo_pw's "Average Debye sound velocity", the mean of 1/v³ of
  the three acoustic modes over the directions, from the whole elastic tensor (Christoffel's
  equation, thermo_pw's ``lib/debye_module.f90``);
- ``"hill"``, the script's: ``v_a = [(1/v_L³ + 2/v_S³)/3]^(-1/3)`` with the Voigt-Reuss-Hill V_P and
  V_G, the isotropic aggregate (Anderson, 1963).

ν is always the Hill Poisson's ratio thermo_pw prints (spec 110). The law 1/T holds for T ≳ θ_a, the
Umklapp regime (Slack, 1979; Morelli & Slack, 2006): below θ_a the curve is an extrapolation that
overestimates κ_L. The constants are the script's (CODATA 2018), so the port gives its numbers.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ...i18n import _

__all__ = [
    "AMU",
    "ANGSTROM",
    "AVERAGES",
    "HBAR",
    "KB",
    "SlackInfo",
    "SlackModels",
    "hill_velocity",
    "kappa_l",
    "slack_info",
    "slack_models",
]

KB = 1.380649e-23  # J/K
HBAR = 1.054571817e-34  # J·s
AMU = 1.66053906660e-27  # kg
ANGSTROM = 1e-10  # m
AVERAGES = ("directional", "hill")  # of the sound velocities: the default first


@dataclass(frozen=True)
class SlackInfo:
    """The intermediate values of the model."""

    v_a: float  # m/s
    theta_d: float  # K
    theta_a: float  # K
    gamma: float
    a: float  # the prefactor A, SI with M̄ in u and δ in Å
    delta: float  # Å
    kt: float  # κ_L·T, W/m: the model goes as 1/T

    def at(self, temperature: np.ndarray | float) -> np.ndarray:
        """κ_L (W/(m·K)) at each ``temperature`` (K)."""
        return self.kt / np.asarray(temperature, float)


@dataclass(frozen=True)
class SlackModels:
    """κ_L by the two averages of the sound velocities (spec 122): Hill's always, the directional
    one when thermo_pw printed it."""

    hill: SlackInfo
    directional: SlackInfo | None

    def used(self, average: str) -> tuple[str, SlackInfo]:
        """The average asked for and its model; Hill when the directional one is asked but absent."""
        if average == "directional" and self.directional is not None:
            return "directional", self.directional
        return "hill", self.hill


def hill_velocity(v_l: float, v_s: float) -> float:
    """``[(1/v_L³ + 2/v_S³)/3]^(-1/3)`` (m/s). Raises ``ValueError`` for a velocity that is not
    positive."""
    if v_l <= 0 or v_s <= 0:
        message = _("As velocidades do som precisam ser positivas (V_P = {v_l}, V_G = {v_s})")
        raise ValueError(message.format(v_l=v_l, v_s=v_s))
    return float(((1.0 / v_l**3 + 2.0 / v_s**3) / 3.0) ** (-1.0 / 3.0))


def slack_info(m_avg_u: float, v_atom_a3: float, n_prim: int, v_a: float, nu: float) -> SlackInfo:
    """The model with the mean sound velocity ``v_a`` (m/s). Raises ``ValueError`` for a ν outside
    (−1, 2/3), a velocity that is not positive, or a mass, volume or atom count that is not."""
    if not -1.0 < nu < 2.0 / 3.0:
        raise ValueError(_("ν = {nu} fora de (−1, 2/3): o γ de Slack não é finito").format(nu=nu))
    if v_a <= 0:
        message = _("A velocidade média do som precisa ser positiva (v_a = {v_a})")
        raise ValueError(message.format(v_a=v_a))
    if m_avg_u <= 0 or v_atom_a3 <= 0 or n_prim < 1:
        message = _(
            "A massa média, o volume por átomo e os átomos da primitiva do bulk precisam ser "
            "positivos"
        )
        raise ValueError(message)
    n_dens = 1.0 / (v_atom_a3 * ANGSTROM**3)
    theta_d = (2 * np.pi * HBAR / KB) * (3 * n_dens / (4 * np.pi)) ** (1 / 3) * v_a
    theta_a = theta_d * n_prim ** (-1 / 3)
    gamma = 1.5 * (1 + nu) / (2 - 3 * nu)
    f = 1 - 0.514 / gamma + 0.228 / gamma**2
    a = 0.849 * 3 * 4 ** (1 / 3) / (20 * np.pi**3 * f) * (KB / HBAR) ** 3 * AMU * ANGSTROM
    delta = v_atom_a3 ** (1 / 3)
    kt = a * m_avg_u * delta * n_prim ** (1 / 3) * theta_a**3 / gamma**2
    return SlackInfo(
        float(v_a), float(theta_d), float(theta_a), gamma, float(a), float(delta), float(kt)
    )


def kappa_l(
    temperature: np.ndarray | float,
    m_avg_u: float,
    v_atom_a3: float,
    n_prim: int,
    v_l: float,
    v_s: float,
    nu: float,
) -> tuple[np.ndarray, SlackInfo]:
    """κ_L (W/(m·K)) at each ``temperature`` (K) with the Hill average, and the model's values: the
    script's function. Raises ``ValueError`` as ``hill_velocity`` and ``slack_info``."""
    info = slack_info(m_avg_u, v_atom_a3, n_prim, hill_velocity(v_l, v_s), nu)
    return info.at(temperature), info


def slack_models(
    m_avg_u: float,
    v_atom_a3: float,
    n_prim: int,
    v_l: float,
    v_s: float,
    nu: float,
    v_debye: float | None,
) -> SlackModels:
    """Both averages; the directional one only with thermo_pw's ``v_debye`` (m/s), a positive one.
    Raises ``ValueError`` as ``kappa_l``."""
    hill = slack_info(m_avg_u, v_atom_a3, n_prim, hill_velocity(v_l, v_s), nu)
    directional = None
    if v_debye is not None and v_debye > 0:
        directional = slack_info(m_avg_u, v_atom_a3, n_prim, v_debye, nu)
    return SlackModels(hill, directional)
