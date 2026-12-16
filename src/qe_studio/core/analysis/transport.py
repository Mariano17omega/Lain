"""Thermoelectric transport from the BoltzWann tensors (spec 113 R2.1).

A port of the physics of the user's script (``plot_wannier_pure.py:273-322`` and ``:582-646``), with
the equations of the research project (``Projeto_de_Pesquisa.pdf`` §5.4):

- BoltzWann writes, from the transport distribution function (eqs. 9–13), the electrical conductivity
  σ (``_elcond.dat``), the product σS (``_sigmas.dat``), the coefficient K (``_kappa.dat``) and the
  Seebeck tensor S (``_seebeck.dat``). σ, σS and K are symmetric (six components), S is not (nine).
- **Sign.** The files satisfy ``S_file = −σ⁻¹·(σS)_file`` (checked at every good point; the largest
  relative error is ``sign_error``, script ``:595-598``), so the σS coherent with ``S = σ⁻¹·(σS)`` is
  ``σS = −(σS)_file`` (``:598``).
- **Electronic thermal conductivity** ``κ_e = K − T·Sᵀ·σ·S`` (eq. 14, written there as ``K − SσSᵀ``
  for the symmetric case; ``:600-602``). The transpose matters when S is not symmetric.
- **The gap** (``:587-593``, ``:611-618``): a point is ``bad`` when σ (the block) is singular
  (``det σ / |∏σ_ii| ≤ 1e-10``), a diagonal σ_ii ≤ 0, or S is all zero (σ = 0 in a gap at low T,
  where BoltzWann writes S = 0). Deep in a gap κ_e is the difference of two nearly equal numbers:
  ``κ_e,ii ≤ 1e-6·K_ii`` means more than six digits were lost (or it went negative) (``noise``).
  Unlike the script, neither is NaN, which would break every curve across the gap: S, σ, σS and K
  keep the file's values (zero there), κ_e is 0 at those points and ZT_e is 0 wherever it is not
  finite (0/0). The masks are kept for the diagnostics, and the plot shades the DFT gap.
- **Figures of merit** (eqs. 19–20, spec 124 R1): ``PF_ii = (Sᵀσ S)_ii = Σ_jk S_ji σ_jk S_ki``, the
  same contraction as κ_e (S transposed on the left, not ``S σ Sᵀ``), so ``T·PF_ii + κ_e,ii = K_ii``;
  with S and σ diagonal it is the script's ``S_ii²·σ_ii``. ``ZT_e = T·PF_ii / κ_e,ii`` (no lattice
  part, so an upper bound; it does not depend on τ nor on the vacuum); ``ZT = T·PF_ii / (κ_e,ii +
  κ_L)``. The tensors along another direction are ``transport_direction.py``.
- **The 2D block.** For a slab (``boltz_2d_dir``) only the components in the periodic plane mean
  something: BoltzWann itself inverts only that 2×2 block of σ to get S (``postw90/boltzwann.F90``).
  ``plane_block`` takes it; ``"no"`` keeps the 3×3 tensors.

Units are BoltzWann's SI (``UNITS``). σ, σS, K, κ_e and PF are per volume of the cell Wannier90 was
given: for a slab, the supercell with its vacuum. ``TransportSet.scaled`` applies the surface
correction (``core/analysis/surface.py``); S and ZT_e do not change with it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from ...i18n import _
from ..qe.wannier90.bands import Label
from ..qe.wannier90.boltzwann import BoltzGrid

__all__ = [
    "NOISE_RATIO",
    "SINGULAR",
    "UNITS",
    "LabelCheck",
    "TransportSet",
    "dft_gaps",
    "off_plane",
    "plane_block",
    "spurious_states",
    "tensor6",
    "tensor9",
]

UNITS = {
    "seebeck": "V/K",
    "sigma": "S/m",
    "sigma_s": "A/(m·K)",
    "k": "W/(m·K)",
    "kappa_e": "W/(m·K)",
    "pf": "W/(m·K²)",
    "zte": "",
    "zt": "",
}
SINGULAR = 1e-10  # det σ / |∏σ_ii| at or below it: σ is singular (``:589``)
NOISE_RATIO = 1e-6  # κ_e,ii ≤ this × K_ii: lost to cancellation (``:615``)
# The six components of a symmetric tensor (xx xy yy xz yz zz) placed in a 3×3 matrix.
_SYM6 = np.array([[0, 1, 3], [1, 2, 4], [3, 4, 5]])
_PLANE = {"x": (1, 2), "y": (0, 2), "z": (0, 1)}  # the axes of the plane normal to each direction
_AXES = "xyz"


def tensor6(a: np.ndarray) -> np.ndarray:
    """``(..., 6)`` in BoltzWann's order ``xx xy yy xz yz zz`` → ``(..., 3, 3)``, symmetric."""
    return np.asarray(a)[..., _SYM6]


def tensor9(a: np.ndarray) -> np.ndarray:
    """``(..., 9)`` in the order ``xx xy xz yx yy yz zx zy zz`` (row-major) → ``(..., 3, 3)``."""
    a = np.asarray(a)
    return a.reshape(a.shape[:-1] + (3, 3))


def plane_block(t: np.ndarray, normal: str) -> np.ndarray:
    """The 2×2 block of the plane perpendicular to ``normal`` (``x``, ``y`` or ``z``), axes in
    order (``y``: xx xz / zx zz); ``"no"`` returns the 3×3 tensor itself."""
    if normal == "no":
        return t
    if normal not in _PLANE:
        raise ValueError(_("boltz_2d_dir = {normal} não é x, y, z nem no").format(normal=normal))
    axes = np.array(_PLANE[normal])
    return t[..., axes[:, None], axes[None, :]]


def off_plane(a6: np.ndarray, normal: str) -> list[tuple[str, float]]:
    """The components of a symmetric BoltzWann table that involve ``normal`` (the ones the 2D block
    leaves out), each as its largest |value| over the largest |first in-plane diagonal| (``:620-624``:
    xz, yz and zz over xx for ``z``)."""
    if normal not in _PLANE:
        return []
    full = tensor6(a6)
    first = _PLANE[normal][0]
    reference = float(np.abs(full[..., first, first]).max())
    axis = _AXES.index(normal)
    found = []
    for other in range(3):
        i, j = sorted((other, axis))
        value = float(np.abs(full[..., i, j]).max())
        found.append((_AXES[i] + _AXES[j], value / reference if reference else float("nan")))
    return found


def _diagonal(t: np.ndarray) -> np.ndarray:
    return np.diagonal(t, axis1=-2, axis2=-1)


@dataclass(frozen=True, eq=False)
class TransportSet:
    """The tensors of the plane block on the (μ, T) grid, masked, in SI units (``UNITS``)."""

    mu: np.ndarray  # (nμ,) eV, absolute
    temperature: np.ndarray  # (nT,) K
    normal: str  # ``boltz_2d_dir``
    seebeck: np.ndarray  # (nμ, nT, n, n)
    sigma: np.ndarray
    sigma_s: np.ndarray  # the physical sign: −(σS)_file
    k: np.ndarray  # BoltzWann's coefficient K, not κ_e
    kappa_e: np.ndarray  # K − T·Sᵀσ S, 0 at a bad point and where the diagonal lost its digits
    power: np.ndarray  # Sᵀσ S (symmetric): the power factor tensor, PF its diagonal
    zte: np.ndarray  # (nμ, nT, n): T·PF_ii / κ_e,ii, 0 where it is not finite
    bad: np.ndarray  # (nμ, nT): σ singular or S all zero (the gap); its values are zero
    noise: np.ndarray  # (nμ, nT, n): κ_e,ii ≤ 1e-6·K_ii at a good point
    sign_error: float  # max |S_file + σ⁻¹(σS)_file| / max |S_file| over the good points
    zte_infinite: int  # points where κ_e,ii = 0 and PF_ii ≠ 0 (ZT_e set to 0)
    factor: float = 1.0  # the surface correction applied (``scaled``)

    @property
    def dim(self) -> int:
        return int(self.sigma.shape[-1])

    @property
    def pf(self) -> np.ndarray:
        """``(nμ, nT, n)``: PF_ii = (Sᵀσ S)_ii."""
        return _diagonal(self.power)

    @property
    def axes(self) -> str:
        """The axis names of the block: ``xy`` for ``z``, ``xyz`` for ``no``."""
        if self.normal in _PLANE:
            return "".join(_AXES[i] for i in _PLANE[self.normal])
        return _AXES

    @classmethod
    def from_grids(
        cls,
        seebeck: BoltzGrid,
        elcond: BoltzGrid,
        sigmas: BoltzGrid,
        kappa: BoltzGrid,
        normal: str,
    ) -> TransportSet:
        """Raises ``ValueError`` when the four tables are not on the same (μ, T) grid."""
        for name, grid in (("elcond", elcond), ("sigmas", sigmas), ("kappa", kappa)):
            if not grid.same_grid(seebeck):
                message = _("A grade (μ, T) de {name} difere da do Seebeck")
                raise ValueError(message.format(name=name))
        sig = plane_block(tensor6(elcond.data), normal)
        nu_file = plane_block(tensor6(sigmas.data), normal)
        kc = plane_block(tensor6(kappa.data), normal)
        s = plane_block(tensor9(seebeck.data), normal)
        diag = _diagonal(sig)
        with np.errstate(divide="ignore", invalid="ignore"):  # σ = 0 exactly (a gap at low T)
            if sig.shape[-1] == 2:  # the script's expression (``:588``), digit for digit
                det = sig[..., 0, 0] * sig[..., 1, 1] - sig[..., 0, 1] * sig[..., 1, 0]
            else:
                det = np.linalg.det(sig)
            rel_det = det / np.abs(np.prod(diag, axis=-1))
        bad = (
            ~np.isfinite(rel_det)
            | (rel_det <= SINGULAR)
            | np.any(diag <= 0, axis=-1)
            | np.all(s == 0.0, axis=(-2, -1))
        )
        good = ~bad
        sign_error = float("nan")
        if good.any():
            s_calc = -np.linalg.solve(sig[good], nu_file[good])
            scale = float(np.abs(s[good]).max())
            if scale > 0:
                sign_error = float(np.abs(s_calc - s[good]).max()) / scale
        temperature = np.asarray(seebeck.temperature, dtype=float)
        t4 = temperature[None, :, None, None]
        power = np.einsum("...ji,...jk,...kl->...il", s, sig, s)  # Sᵀσ S, κ_e's and PF's
        kappa_e = np.array(kc - t4 * power, dtype=float)
        noise = good[..., None] & (_diagonal(kappa_e) <= NOISE_RATIO * _diagonal(kc))
        kappa_e[bad] = 0.0
        for i in range(kappa_e.shape[-1]):
            kappa_e[..., i, i] = np.where(noise[..., i], 0.0, kappa_e[..., i, i])
        with np.errstate(divide="ignore", invalid="ignore"):
            zte = _diagonal(power) * temperature[None, :, None] / _diagonal(kappa_e)
        infinite = int((np.isinf(zte) & ~noise & good[..., None]).sum())  # κ_e = 0 in the file
        zte = np.where(np.isfinite(zte), zte, 0.0)
        return cls(
            np.asarray(seebeck.mu, dtype=float),
            temperature,
            normal,
            np.asarray(s, dtype=float),
            np.asarray(sig, dtype=float),
            -np.asarray(nu_file, dtype=float),
            np.asarray(kc, dtype=float),
            kappa_e,
            power,
            zte,
            bad,
            noise,
            sign_error,
            infinite,
        )

    def zt(self, kappa_l: np.ndarray) -> np.ndarray:
        """``T·PF_ii / (κ_e,ii + κ_L)``, ``(nμ, nT, n)``; ``kappa_l`` is κ_L (W/(m·K)) at each T of
        the grid. κ_L is the bulk's: on a slab, apply the surface correction first."""
        kl = np.asarray(kappa_l, dtype=float).reshape(1, -1, 1)
        with np.errstate(divide="ignore", invalid="ignore"):
            value = self.pf * self.temperature[None, :, None] / (_diagonal(self.kappa_e) + kl)
        return np.where(np.isfinite(value), value, 0.0)

    def scaled(self, factor: float) -> TransportSet:
        """The quantities per volume (σ, σS, K, κ_e, PF) times ``factor``; S and ZT_e unchanged."""
        return replace(
            self,
            sigma=self.sigma * factor,
            sigma_s=self.sigma_s * factor,
            k=self.k * factor,
            kappa_e=self.kappa_e * factor,
            power=self.power * factor,
            factor=self.factor * factor,
        )

    def nearest_temperature(self, value: float) -> int:
        """The index of the grid temperature closest to ``value``."""
        return int(np.argmin(np.abs(self.temperature - value)))


def dft_gaps(
    ranges: Sequence[tuple[float, float]], lo: float, hi: float, gmin: float
) -> list[tuple[float, float]]:
    """The intervals with no DFT state, from the ``(min, max)`` of every band, at least ``gmin``
    wide, clipped to ``[lo, hi]`` (``:310-320``)."""
    merged: list[list[float]] = []
    for a, b in sorted(ranges):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    gaps = [
        (merged[i][1], merged[i + 1][0])
        for i in range(len(merged) - 1)
        if merged[i + 1][0] - merged[i][1] >= gmin
    ]
    return [(max(a, lo), min(b, hi)) for a, b in gaps if b > lo and a < hi]


@dataclass(frozen=True)
class LabelCheck:
    """Wannier90 against DFT at one high-symmetry point (``:462-481``)."""

    label: str
    source: str  # "eig" (a k of the NSCF mesh) or "bands" (the bands.x path)
    mesh_index: int | None  # 0-based k of the ``.eig`` when on the mesh
    n_frozen_dft: int  # DFT states in the frozen window
    n_frozen_w90: int  # Wannier90 states in it
    max_deviation: float  # eV: the largest distance of a frozen DFT state to a Wannier90 one
    spurious: tuple[float, ...]  # E − E_F of the Wannier90 states with no DFT state within ``tol``
    marks: tuple[tuple[float, float], ...]  # (x, E − E_F) to mark on the band plot


def spurious_states(
    labels: Sequence[Label],
    x_labels: np.ndarray,
    w90: np.ndarray,
    frozen: tuple[float, float],
    search: tuple[float, float],
    tol: float,
    *,
    eig: np.ndarray | None = None,
    mesh: np.ndarray | None = None,
    dft_x: np.ndarray | None = None,
    dft: np.ndarray | None = None,
    ticks: np.ndarray | None = None,
) -> list[LabelCheck]:
    """Compare the Wannier90 states (``w90``: ``(n_wann, nk)``, E − E_F) at each high-symmetry point
    with the DFT ones: the ``.eig`` when the point is on the NSCF ``mesh`` (``eig``: ``(nk, nb)``,
    E − E_F), else the nearest point of the bands.x path (``dft``: ``(nbnd, nk)`` along ``dft_x``).
    ``x_labels`` are the points' x in the unit of ``dft_x``; ``ticks`` the DFT's own (marks go
    there when there are as many). A point seen twice (Γ at both ends) is checked once."""
    seen: set[tuple[str, tuple[float, ...]]] = set()
    checks = []
    x_labels = np.asarray(x_labels, dtype=float)
    mark_x = np.asarray(
        ticks if ticks is not None and len(ticks) == len(x_labels) else x_labels, dtype=float
    )

    def key_of(label: Label) -> tuple[str, tuple[float, ...]]:
        k = np.asarray(label.k, dtype=float)
        return label.label, tuple(float(v) for v in np.round(k % 1.0, 5))

    where: dict[tuple[str, tuple[float, ...]], list[int]] = {}
    for n, label in enumerate(labels):  # every place a point is on the path (Γ at both ends)
        where.setdefault(key_of(label), []).append(n)
    for label, xl in zip(labels, x_labels, strict=True):
        k = np.asarray(label.k, dtype=float)
        key = key_of(label)
        if key in seen or not 0 <= label.index < w90.shape[1]:
            continue
        seen.add(key)
        ew = w90[:, label.index]
        on_mesh = np.empty(0, dtype=int)
        if eig is not None and mesh is not None and len(mesh) == len(eig):
            on_mesh = np.where(np.all(np.abs((mesh - k + 0.5) % 1.0 - 0.5) < 1e-5, axis=1))[0]
        if len(on_mesh) and eig is not None:
            ed, source, index = np.sort(eig[on_mesh[0]]), "eig", int(on_mesh[0])
        elif dft is not None and dft_x is not None:
            ed, source, index = np.sort(dft[:, int(np.argmin(np.abs(dft_x - xl)))]), "bands", None
        else:
            continue
        fd = ed[(ed > frozen[0]) & (ed < frozen[1])]
        fw = ew[(ew > frozen[0]) & (ew < frozen[1])]
        repro = max(float(np.abs(ew - e).min()) for e in fd) if len(fd) else float("nan")
        spurious = tuple(
            float(e) for e in ew if search[0] < e < search[1] and np.abs(ed - e).min() > tol
        )
        marks = tuple((float(mark_x[n]), e) for n in where[key] for e in spurious)
        checks.append(
            LabelCheck(label.label, source, index, len(fd), len(fw), repro, spurious, marks)
        )
    return checks
