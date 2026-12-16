"""The dataset of the Wannier90 plots (spec 113 R4): everything the user's script read and computed
(``plot_wannier_pure.py``), loaded in a worker and kept in the dataset cache (``load_cache.py``).

``load_wannier`` reads the folder's own files (``own_files.py``: the ``.win`` and the four BoltzWann
grids are required), the other folders (``other_folders.py``: the bands, the PDOS, the bulk and
thermo_pw, each optional, from ``result.sources`` or else the folder's ``fingerprint.md``), and
derives what the figures share:

- the surface correction (``analysis/surface.py``), when there is a bulk;
- κ_L of the Slack model (``analysis/slack.py``) by both averages of the sound velocities, the
  directional one of thermo_pw and the Hill one (spec 122), with the bulk and thermo_pw's Poisson's
  ratio: each figure takes the average of its panel (``kappa_slack.py``); on a surface, the 2D layer's
  moduli (spec 123, ``analysis/layer2d.py``), whose κ_L each figure computes with its thickness t
  (``kappa_layer.py``);
- the DFT gaps (``analysis/transport.py:dft_gaps``), from the bands of the path and the eigenvalues
  of the NSCF mesh (``.eig``), as the script (``:449-451``), but whole: every gap that reaches the
  outer window, the μ grid or the zoom, not cut at the script's ±3 eV (spec 121);
- the comparison of the Wannier90 states with the DFT ones at the high-symmetry points
  (``spurious_states``, ``:454-481``) and, when the two paths agree, at every k of the DFT path
  (``analysis/band_match.py``, spec 121);
- the outer and the frozen windows as Wannier90 takes them (``energy_windows``);
- what the ``.wout`` says of the convergence (spec 125, ``convergence.py``);
- the lines of the script's ``diagnostico.txt`` (``diagnostics.py``), where its ``raise`` became a
  warning so the figure still comes out and says the problem.

The transport tensors stay as BoltzWann wrote them: the correction is a choice of each figure (spec
114), applied with ``TransportSet.scaled(dataset.surface.factor)``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from ....i18n import _
from ... import cancel
from ...analysis.band_match import PathMismatch, path_mismatches
from ...analysis.bulk import BulkFacts
from ...analysis.layer2d import LayerFacts
from ...analysis.slack import SlackModels, slack_models
from ...analysis.surface import SurfaceFactor, looks_like_surface, surface_factor
from ...analysis.transport import LabelCheck, TransportSet, dft_gaps, spurious_states
from ...qe.bands_x import BandData
from ...qe.thermo_pw import ThermoOutput
from ...qe.wannier90.bands import Label
from ...qe.wannier90.boltzwann import BoltzDos
from ...qe.wannier90.sources import Sources, sources_from_fingerprint
from ...qe.wannier90.win import WinFile
from ...qe.wannier90.wout import WoutFile
from ..base import DetectionResult, SniffFn
from ..load_cache import CACHE
from ..stamps import stamp_files
from .other_folders import (
    DftBands,
    OtherFolders,
    ProjwfcDos,
    bulk_layer,
    layer_off_surface,
    read_other,
)
from .own_files import OwnFiles, companions, read_own

__all__ = [
    "E_ZOOM",
    "GAP_MIN",
    "POINTS_TOL",
    "T_REF",
    "TOL_SPURIOUS",
    "WannierDataset",
    "energy_windows",
    "load_wannier",
]

# The script's CONFIG (``:35-39``).
T_REF = 300.0  # K: the temperature of the single-temperature figures and of the maxima reported
E_ZOOM = (-2.0, 2.0)  # eV (E − E_F): the zoom of the bands
GAP_MIN = 0.10  # eV: the narrowest gap shaded
TOL_SPURIOUS = 0.05  # eV: a Wannier90 state farther than this from every DFT state is spurious
POINTS_TOL = 2e-3  # 2π/alat: the high-symmetry points of the two paths agree (``:440``)
WINDOW_KEYS = ("dis_win_min", "dis_win_max", "dis_froz_min", "dis_froz_max")


@dataclass(frozen=True, eq=False)
class WannierDataset:
    folder: Path
    seed: str
    win: WinFile
    fermi: float | None  # eV: the E_F of the Wannier90 run (μ − E_F, bands, DOS)
    fermi_file: Path | None
    tau_fs: float
    tau_source: str  # "wpout", "win" or "default"
    transport: TransportSet  # as BoltzWann wrote it, without the surface correction
    off_plane: dict[str, list[tuple[str, float]]]
    boltz_dos: BoltzDos | None
    w90_bands: BandData | None  # x in Å⁻¹
    labels: tuple[Label, ...]
    eig: np.ndarray | None  # (nk, nb), absolute
    dft: DftBands | None
    projwfc: ProjwfcDos | None
    bulk: BulkFacts | None
    bulk_file: Path | None
    thermo: ThermoOutput | None
    thermo_file: Path | None
    surface: SurfaceFactor | None  # None without a bulk (or without its species)
    is_surface: bool  # ``looks_like_surface``: the default of the correction (spec 114)
    # κ_L of the bulk by both averages (spec 122); None without the bulk or thermo_pw, or with the
    # thermo_pw of a layer.
    slack: SlackModels | None
    gaps: tuple[tuple[float, float], ...]  # eV, E − E_F
    spurious: tuple[LabelCheck, ...]
    sources: Sources
    missing: tuple[str, ...]  # "bands", "pdos", "bulk", "thermo_pw"
    diagnostics: tuple[str, ...] = ()
    # The same lines by subject (``diagnostics.GROUPS``, plus "read": what could not be read).
    groups: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # The detection's and the sources' (a path of ``fingerprint.md`` that is gone): the panel shows them.
    warnings: list[str] = field(default_factory=list)
    # The windows (E − E_F) as Wannier90 takes them (``energy_windows``): None when unknown.
    outer_window: tuple[float, float] | None = None
    frozen_window: tuple[float, float] | None = None
    # The comparison along the whole DFT path (spec 121); None when it could not be made (no DFT
    # path, no alat or E_F, or paths whose high-symmetry points differ): only the points' marks.
    path_check: PathMismatch | None = None
    # The 2D layer (specs 123, 149), on a surface: from the thermo_pw of its own supercell
    # (``layer_run``, whose pw.x input is ``layer_input``) or from the bulk's C_ij; and why there is
    # none ("" when there is one, and off a surface).
    layer_run: bool = False
    layer: LayerFacts | None = None
    layer_input: Path | None = None
    layer_reason: str = ""
    # The convergence of the run (spec 125): ``wout_file`` None without the seed's .wout, ``wout``
    # None also when it cannot be read (a "read" note says it).
    wout: WoutFile | None = None
    wout_file: Path | None = None
    # Every file read, of this folder and the others, with its date then (spec 135).
    stamps: dict[str, int] = field(default_factory=dict)

    @property
    def has_kappa(self) -> bool:
        """A κ_L can be asked for: the bulk's, or a 2D layer's."""
        return self.slack is not None or self.layer is not None

    @property
    def num_wann(self) -> int | None:
        return self.win.num_wann

    def window(self, key: str) -> float | None:
        """A window of the ``.win`` (``dis_win_min``…) relative to E_F; None when absent."""
        try:
            value = self.win.number(key)
        except ValueError:
            return None
        if value is None or self.fermi is None:
            return None
        return value - self.fermi

    @property
    def x_scale(self) -> float | None:
        """The factor from the Wannier90 path (Å⁻¹) to the bands.x one (2π/alat): ``alat/2π``."""
        if self.dft is None or self.dft.alat is None:
            return None
        return self.dft.alat / (2 * math.pi)


def _numbers(win: WinFile, keys: tuple[str, ...]) -> dict[str, float | None]:
    found: dict[str, float | None] = {}
    for key in keys:
        try:
            found[key] = win.number(key)
        except ValueError:
            found[key] = None
    return found


def energy_windows(
    win: WinFile, fermi: float | None, eig: np.ndarray | None
) -> tuple[tuple[float, float] | None, tuple[float, float] | None]:
    """The outer and the frozen windows relative to E_F, as Wannier90 reads them (spec 121): a
    ``dis_win_*`` left out is the lowest or highest eigenvalue of the ``.eig``; without
    ``dis_froz_max`` there is no frozen window, and a ``dis_froz_min`` left out is the bottom of the
    outer window, since a frozen state is one of its states. None when E_F or a bound is unknown."""
    if fermi is None:
        return None, None
    found = _numbers(win, WINDOW_KEYS)
    has_eig = eig is not None and eig.size > 0
    lo = found["dis_win_min"]
    hi = found["dis_win_max"]
    if lo is None and has_eig and eig is not None:
        lo = float(eig.min())
    if hi is None and has_eig and eig is not None:
        hi = float(eig.max())
    outer = (lo - fermi, hi - fermi) if lo is not None and hi is not None and hi > lo else None
    froz_hi = found["dis_froz_max"]
    froz_lo = found["dis_froz_min"] if found["dis_froz_min"] is not None else lo
    frozen = None
    if froz_hi is not None and froz_lo is not None and froz_hi > froz_lo:
        frozen = (froz_lo - fermi, froz_hi - fermi)
    return outer, frozen


def _surface(own: OwnFiles, bulk: BulkFacts | None, notes: list[str]) -> SurfaceFactor | None:
    if bulk is None:
        return None
    try:
        labels, __ = own.win.atoms()
        return surface_factor(own.win.cell(), labels, bulk)
    except ValueError as exc:
        notes.append(str(exc))
        return None


def _slack(other: OtherFolders, notes: list[str]) -> SlackModels | None:
    bulk, thermo = other.bulk, other.thermo
    if bulk is None or thermo is None or other.layer_run:
        return None
    sound, hill = thermo.sound, thermo.hill
    v_l = sound.vp if sound is not None else None
    v_s = sound.vg if sound is not None else None
    nu = hill.poisson if hill is not None else None
    if v_l is None or v_s is None or nu is None:
        notes.append(_("Sem V_P, V_G e ν do thermo_pw: sem κ_L e sem ZT total"))
        return None
    try:
        return slack_models(
            bulk.m_avg, bulk.v_atom, bulk.n_prim, v_l, v_s, nu, thermo.debye_velocity
        )
    except ValueError as exc:
        notes.append(str(exc))
        return None


def gap_span(own: OwnFiles) -> tuple[float, float]:
    """Where a gap is worth showing (E − E_F): the outer window, the μ grid and the zoom together."""
    mu = own.transport.mu - (own.fermi or 0.0)
    lows, highs = [E_ZOOM[0], float(mu.min())], [E_ZOOM[1], float(mu.max())]
    outer, __ = energy_windows(own.win, own.fermi, own.eig)
    if outer is not None:
        lows.append(outer[0])
        highs.append(outer[1])
    return min(lows), max(highs)


def gaps_reaching(
    ranges: list[tuple[float, float]], span: tuple[float, float]
) -> tuple[tuple[float, float], ...]:
    """The gaps of ``ranges`` at least ``GAP_MIN`` wide that reach ``span``, each whole: one that
    goes past an end of it is not cut there (the 4 eV gap of a slab is not a 3 eV one, spec 121)."""
    found = dft_gaps(ranges, -math.inf, math.inf, GAP_MIN)
    return tuple((a, b) for a, b in found if b > span[0] and a < span[1])


def _gaps(own: OwnFiles, dft: DftBands | None) -> tuple[tuple[float, float], ...]:
    """The script's ``:449-451``: the bands of the path (to their E_F) and of the mesh (to the
    Wannier90 run's E_F)."""
    ranges: list[tuple[float, float]] = []
    if dft is not None and dft.fermi is not None and dft.energies.size:
        rel = dft.energies - dft.fermi
        ranges += list(zip(rel.min(1).tolist(), rel.max(1).tolist(), strict=True))
    if own.eig is not None and own.fermi is not None:
        rel = own.eig - own.fermi
        ranges += list(zip(rel.min(0).tolist(), rel.max(0).tolist(), strict=True))
    if not ranges:
        return ()
    return gaps_reaching(ranges, gap_span(own))


def _search(frozen: tuple[float, float]) -> tuple[float, float]:
    """Where a spurious state is looked for: the frozen window and the zoom (the script's)."""
    return (min(frozen[0], E_ZOOM[0]), max(frozen[1], E_ZOOM[1]))


def _spurious(
    own: OwnFiles, dft: DftBands | None, window: tuple[float, float] | None
) -> tuple[LabelCheck, ...]:
    """The script's ``:454-481``, with the frozen window (the zoom when there is none)."""
    bands, fermi = own.w90_bands, own.fermi
    if bands is None or not own.labels or fermi is None:
        return ()
    frozen = window or E_ZOOM
    search = _search(frozen)
    # The DFT path only with its alat (the unit of its x) and E_F; the .eig needs neither.
    scale, dft_x, dft_rel, ticks = 1.0, None, None, None
    if dft is not None and dft.alat is not None and dft.fermi is not None:
        scale, dft_x, dft_rel, ticks = (
            dft.alat / (2 * math.pi),
            dft.x,
            dft.energies - dft.fermi,
            dft.ticks,
        )
    x_labels = np.array([label.x for label in own.labels]) * scale
    eig = own.eig - fermi if own.eig is not None else None
    checks = spurious_states(
        own.labels,
        x_labels,
        bands.energies - fermi,
        frozen,
        search,
        TOL_SPURIOUS,
        eig=eig,
        mesh=own.mesh,
        dft_x=dft_x,
        dft=dft_rel,
        ticks=ticks,
    )
    return tuple(checks)


def _path_check(
    own: OwnFiles, dft: DftBands | None, frozen: tuple[float, float] | None
) -> PathMismatch | None:
    """Wannier90 against DFT at every k of the DFT path (spec 121): only with the DFT path's alat
    (the unit of its x) and E_F, and when the high-symmetry points of the two paths agree."""
    bands, fermi = own.w90_bands, own.fermi
    if bands is None or fermi is None or not own.labels:
        return None
    if dft is None or dft.alat is None or dft.fermi is None or not len(dft.ticks):
        return None
    scale = dft.alat / (2 * math.pi)
    x_labels = np.array([label.x for label in own.labels]) * scale
    ticks = np.asarray(dft.ticks, dtype=float)
    if len(ticks) != len(x_labels) or float(np.abs(ticks - x_labels).max()) > POINTS_TOL:
        return None
    return path_mismatches(
        bands.x * scale,
        bands.energies - fermi,
        dft.x,
        dft.energies - dft.fermi,
        frozen,
        _search(frozen or E_ZOOM),
        TOL_SPURIOUS,
    )


def build_dataset(result: DetectionResult, sniff: SniffFn, sources: Sources) -> WannierDataset:
    """``load_wannier`` without the cache. Raises ``LoadError``."""
    from .diagnostics import diagnostic_groups

    own = read_own(result, sniff)
    cancel.check()
    other = read_other(sources)
    cancel.check()
    notes = list(own.notes) + list(other.notes)
    surface = _surface(own, other.bulk, notes)
    slack = _slack(other, notes)
    is_surface = looks_like_surface(own.win)
    layer, layer_reason = None, ""
    if is_surface:
        layer, layer_reason = (
            (other.layer, other.layer_reason) if other.layer_run else bulk_layer(own.win, other)
        )
    elif other.layer_run:
        notes.append(layer_off_surface())
    outer, frozen = energy_windows(own.win, own.fermi, own.eig)
    dataset = WannierDataset(
        result.folder,
        own.seed,
        own.win,
        own.fermi,
        own.fermi_file,
        own.tau_fs,
        own.tau_source,
        own.transport,
        own.off_plane,
        own.boltz_dos,
        own.w90_bands,
        own.labels,
        own.eig,
        other.dft,
        other.projwfc,
        other.bulk,
        other.bulk_file,
        other.thermo,
        other.thermo_file,
        surface,
        is_surface,
        slack,
        _gaps(own, other.dft),
        _spurious(own, other.dft, frozen),
        sources,
        other.missing,
        outer_window=outer,
        frozen_window=frozen,
        path_check=_path_check(own, other.dft, frozen),
        layer_run=other.layer_run,
        layer=layer,
        layer_input=other.layer_input,
        layer_reason=layer_reason,
        wout=own.wout,
        wout_file=own.wout_file,
        stamps=stamp_files(_files_read(result, other)),
    )
    groups = {"read": tuple(notes)} | {
        name: tuple(lines) for name, lines in diagnostic_groups(dataset).items()
    }
    warnings = list(dict.fromkeys([*result.warnings, *sources.warnings]))
    lines = tuple(line for part in groups.values() for line in part)
    return replace(dataset, diagnostics=lines, groups=groups, warnings=warnings)


def _files_read(result: DetectionResult, other: OtherFolders) -> list[Path]:
    win = result.file("win")
    own = [path for paths in result.files.values() for path in paths]
    return [*own, *(companions(win).values() if win is not None else ()), *other.files]


def _sources(result: DetectionResult) -> Sources:
    """The sources resolved by the caller (spec 114: fingerprint, the user's choices), else the
    folder's ``fingerprint.md``."""
    if result.sources is not None:
        return Sources.from_mapping(result.sources)
    return sources_from_fingerprint(result.folder)


def _stamp(path: Path) -> tuple[str, int, int]:
    try:
        stat = path.stat()
    except OSError:
        return (str(path), 0, 0)
    return (str(path), stat.st_mtime_ns, stat.st_size)


def load_wannier(result: DetectionResult, sniff: SniffFn) -> WannierDataset:
    """The dataset of ``result`` (a ``wannier90`` detection), cached on the folder's files (their
    mtime and size), the companions of the seed and the paths of the sources; the source folders are
    among the cached paths, so a refresh or sync of any of them drops it. Raises ``LoadError``."""
    sources = _sources(result)
    files = [p for paths in result.files.values() for p in paths]
    win = result.file("win")
    extra = list(companions(win).values()) if win is not None else []
    key = (
        "wannier90",
        result.folder,
        tuple(result.warnings),
        tuple(
            sorted((role, tuple(_stamp(p) for p in paths)) for role, paths in result.files.items())
        ),
        tuple(_stamp(p) for p in extra),
        tuple(sorted((k, str(p)) for k, p in sources.mapping().items())),
        sources.warnings,
    )
    paths = [*files, *extra, *sources.mapping().values()]
    return CACHE.get_or_load(key, paths, lambda: build_dataset(result, sniff, sources))
