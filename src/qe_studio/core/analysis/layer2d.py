"""The 2D moduli of a layer and its κ_L of Slack (spec 123), from a thermo_pw run on the layer's own
supercell, with vacuum (``Projeto_de_Pesquisa.pdf`` §5.5 b, eqs. 30–36).

thermo_pw gives C_ij (kbar) of the whole cell, vacuum included, so they are diluted by it: with h the
height of the cell along the layer's normal (vacuum and layer together, ``V / A``), ``C2D = h·C`` in
N/m. The vacuum lies along one lattice axis (the rule of the input checks, spec 104) and the layer's
plane must be a Cartesian one; its block of C_ij, written C11, C22, C12, C66 below, is C11, C22, C12,
C66 for xy, C22, C33, C23, C44 for yz and C11, C33, C13, C55 for xz. Then (eqs. 30–33):

    K2D = (C11 + C22 + 2·C12)/4      Y2D = (C11·C22 − C12²)/C11      G2D = C66
    ν2D = (K2D − G2D)/(K2D + G2D)

and, with the layer's thickness t, the "almost 3D" moduli X3D = X2D/t (eqs. 34–36), in GPa.

The in-plane sound velocities come from K2D and G2D (decision 1 of the spec): ``v_L = √((K2D + G2D)/ρ2D)``
and ``v_T = √(G2D/ρ2D)``, with ρ2D the mass of the layer's cell over its area. On an isotropic sheet they
are ``√(Y2D/(ρ2D(1 − ν2D²)))`` and ``√(Y2D/(2ρ2D(1 + ν2D)))``, and t does not enter them. The rest is the
Slack model of the bulk (``slack.py``): ``v_a = [(1/v_L³ + 2/v_T³)/3]^(−1/3)``, the out-of-plane mode
(ZA) taken with v_T as the second transverse one, γ from ν2D by Belomestnykh's relation (derived for
3D: not verified for 2D, decision 2), M̄ and n of the layer, and ``A·t / atoms`` as the volume per atom.
With the velocities fixed, κ_L goes as t^(−2/3).

The thickness t, when not typed, is the surface correction's (``surface.py``, decision 3): N atoms of
the layer of elements of the bulk times the bulk's volume per atom, over the area.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ...i18n import _
from ..qe.lattice import MIN_SURFACE_GAP, interplanar, vacuum_gaps
from ..qe.thermo_pw import Matrix6
from .bulk import BulkFacts
from .slack import AMU, ANGSTROM, SlackInfo, hill_velocity, slack_info
from .surface import surface_factor

__all__ = [
    "KBAR_ANGSTROM",
    "PLANES",
    "LayerFacts",
    "LayerModuli",
    "layer_moduli",
    "layer_structure",
    "no_vacuum",
    "off_axes",
    "vacuum_axis",
]

KBAR_ANGSTROM = 0.01  # kbar·Å → N/m: 1e8 Pa × 1e-10 m
AXIS_TOL = 1e-4  # 1 − |cos| between the layer's normal and a Cartesian axis (about 0.8°)
# The layer's normal (a Cartesian axis) → its plane and the Voigt indices (0-based) of C11, C22,
# C12 and C66 of that plane.
PLANES = {
    0: ("yz", ((1, 1), (2, 2), (1, 2), (3, 3))),  # C22, C33, C23, C44
    1: ("xz", ((0, 0), (2, 2), (0, 2), (4, 4))),  # C11, C33, C13, C55
    2: ("xy", ((0, 0), (1, 1), (0, 1), (5, 5))),  # C11, C22, C12, C66
}


def no_vacuum() -> str:
    return _("O thermo_pw da camada não tem vácuo: escolha o da supercélula da camada")


def off_axes() -> str:
    return _("A camada do thermo_pw não está num plano xy, yz ou xz")


@dataclass(frozen=True)
class LayerModuli:
    """The layer's plane, its block of C_ij and the 2D moduli of eqs. 30–33."""

    plane: str  # "xy" | "yz" | "xz"
    c: tuple[float, float, float, float]  # C11, C22, C12, C66 of the plane, kbar
    h: float  # Å: the cell's height along the normal, V / A
    area: float  # Å²: the area of the cell in the plane

    @property
    def names(self) -> tuple[str, ...]:
        """thermo_pw's names of the four C_ij: ``("C22", "C33", "C23", "C44")`` for yz."""
        indices = next(found for plane, found in PLANES.values() if plane == self.plane)
        return tuple(f"C{i + 1}{j + 1}" for i, j in indices)

    @property
    def c2d(self) -> tuple[float, float, float, float]:
        """C11, C22, C12, C66 in 2D, N/m: ``h·C``."""
        c11, c22, c12, c66 = (value * self.h * KBAR_ANGSTROM for value in self.c)
        return c11, c22, c12, c66

    @property
    def k2d(self) -> float:
        """The layer modulus, N/m (eq. 30)."""
        c11, c22, c12, __ = self.c2d
        return (c11 + c22 + 2 * c12) / 4

    @property
    def y2d(self) -> float:
        """Young's modulus along the plane's second axis, N/m (eq. 31)."""
        c11, c22, c12, __ = self.c2d
        return (c11 * c22 - c12**2) / c11

    @property
    def g2d(self) -> float:
        """The shear modulus, N/m (eq. 32)."""
        return self.c2d[3]

    @property
    def nu2d(self) -> float:
        """Poisson's ratio (eq. 33)."""
        return (self.k2d - self.g2d) / (self.k2d + self.g2d)

    def moduli_3d(self, t: float) -> tuple[float, float, float]:
        """K3D, Y3D and G3D (GPa) of a layer ``t`` Å thick (eqs. 34–36)."""
        to_gpa = 1.0 / (t * ANGSTROM) / 1e9
        return self.k2d * to_gpa, self.y2d * to_gpa, self.g2d * to_gpa


def vacuum_axis(cell: np.ndarray, frac: np.ndarray) -> int:
    """The lattice axis of the widest vacuum, at least ``MIN_SURFACE_GAP`` (spec 104). Raises
    ``ValueError`` (``no_vacuum``) without one."""
    gaps = vacuum_gaps(cell, frac)
    axis = int(np.argmax(gaps))
    if gaps[axis] < MIN_SURFACE_GAP:
        raise ValueError(no_vacuum())
    return axis


def layer_moduli(elastic: Matrix6, cell: np.ndarray, frac: np.ndarray) -> LayerModuli:
    """The moduli of the layer whose cell is ``cell`` (rows in Å) with the atoms at ``frac``.
    Raises ``ValueError`` without a vacuum, for a plane that is not a Cartesian one, or for a C11 of
    the plane that is zero."""
    cell = np.asarray(cell, float)
    axis = vacuum_axis(cell, frac)
    normal = np.cross(cell[(axis + 1) % 3], cell[(axis + 2) % 3])
    area = float(np.linalg.norm(normal))
    unit = np.abs(normal / area)
    cartesian = int(np.argmax(unit))
    if unit[cartesian] < 1.0 - AXIS_TOL:
        raise ValueError(off_axes())
    plane, indices = PLANES[cartesian]
    c11, c22, c12, c66 = (float(elastic[i][j]) for i, j in indices)
    if c11 == 0:
        raise ValueError(_("C11 do plano da camada é zero"))
    return LayerModuli(plane, (c11, c22, c12, c66), float(interplanar(cell)[axis]), area)


def layer_structure(text: str) -> BulkFacts:
    """The layer's cell from its pw.x input. Raises ``ValueError`` when it cannot be read or has no
    vacuum (``no_vacuum``)."""
    structure = BulkFacts.from_input(text, layer=True)
    assert structure.frac is not None
    vacuum_axis(structure.cell, structure.frac)
    return structure


@dataclass(frozen=True, eq=False)
class LayerFacts:
    """The layer read: its moduli and its cell (cell, atoms, masses, n of the primitive)."""

    moduli: LayerModuli
    structure: BulkFacts

    @property
    def mass(self) -> float:
        """The mass of the layer's cell, u."""
        return self.structure.m_avg * self.structure.nat

    @property
    def rho2d(self) -> float:
        """kg/m²: the cell's mass over its area."""
        return self.mass * AMU / (self.moduli.area * ANGSTROM**2)

    @property
    def v_l(self) -> float:
        """The in-plane longitudinal velocity, m/s: ``√((K2D + G2D)/ρ2D)``."""
        return float(np.sqrt((self.moduli.k2d + self.moduli.g2d) / self.rho2d))

    @property
    def v_t(self) -> float:
        """The in-plane transverse velocity, m/s: ``√(G2D/ρ2D)``."""
        return float(np.sqrt(self.moduli.g2d / self.rho2d))

    def auto_thickness(self, bulk: BulkFacts) -> float:
        """t (Å) by the surface correction: N atoms of elements of the bulk × the bulk's volume per
        atom, over the area. Raises ``ValueError`` when the bulk has none of the layer's elements."""
        structure = self.structure
        found = surface_factor(structure.cell, structure.labels, bulk)
        return found.v_material / self.moduli.area

    def slack(self, t: float) -> SlackInfo:
        """The Slack model of the layer ``t`` Å thick. Raises ``ValueError`` as ``slack_info`` (a ν2D
        outside (−1, 2/3))."""
        structure = self.structure
        v_atom = self.moduli.area * t / structure.nat
        v_a = hill_velocity(self.v_l, self.v_t)
        return slack_info(structure.m_avg, v_atom, structure.n_prim, v_a, self.moduli.nu2d)

    @classmethod
    def from_input(cls, text: str, elastic: Matrix6) -> LayerFacts:
        """The layer of the pw.x input ``text`` with thermo_pw's ``elastic`` (kbar). Raises
        ``ValueError`` with the reason: the structure, no vacuum, a plane off the axes, or moduli
        that give no real velocity (G2D ≤ 0 or K2D + G2D ≤ 0)."""
        structure = layer_structure(text)
        assert structure.frac is not None
        moduli = layer_moduli(elastic, structure.cell, structure.frac)
        if moduli.g2d <= 0 or moduli.k2d + moduli.g2d <= 0:
            message = _(
                "As constantes do plano da camada não dão velocidades reais "
                "(K2D = {k} N/m, G2D = {g} N/m)"
            )
            raise ValueError(message.format(k=f"{moduli.k2d:.2f}", g=f"{moduli.g2d:.2f}"))
        return cls(moduli, structure)
