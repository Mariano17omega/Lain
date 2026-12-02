"""The folders the Wannier90 type reads (spec 112 R1): bands, PDOS and the bulk's thermo_pw.

Each reader runs in a worker (the folder field calls it when the user picks a folder) and keeps only what
the plan needs, so ``plan`` reads no file:

- ``read_bands_folder``: the energy range of every band (for the gap edges near E_F, ``edges.py``), the
  folder's own E_F, the ``K_POINTS`` card of its ``bands.in`` with the cell it is written in and the
  high-symmetry points bands.x printed (for the band path, ``kpath.py``), and the labels typed in Lain
  for its plot (``plots/bands.plot``).
- ``read_pdos_folder``: one series per projection file (atom, species, wavefunction, ``l``) with the
  running trapezoid integral of its ``ldos`` (for ``num_wann``, ``num_wann.py``), the regions of the total
  DOS without states (the edges when there is no bands folder), when the NSCF printed them, its
  eigenvalues (the window checks) and, from the projwfc.x output, the fit of the projectabilities that
  gives SCDM's μ and σ (spec 126, ``scdm.py``).
- ``read_thermo_folder``: where the ``thermo_control`` and the pw.x input are, which only go to
  ``fingerprint.md`` (the plots of specs 113 and 114 read them).

The folder is recognized by content, like any other (``detect_folder``), never by its name.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ....i18n import _
from ...calculations import module_for
from ...calculations.bands.data import bands_from_pw_output
from ...calculations.base import DetectionResult, LoadError, SniffFn
from ...detection import detect_folder
from ...plotting.plot_file import read_plot_file
from ...qe.input_edit import InputEditor
from ...qe.lattice import StructureError, crystal_from_editor
from ...qe.projectability import read_projectabilities
from ...qe.projwfc import EmptyRegion, PdosFormatError, empty_regions, load_pdos
from ...qe.pw_input import KPointsCard, read_input
from ...sniff import SniffCache
from ..folders import FolderInfo, FolderInputError
from .scdm import ProjectabilityFit, fit_projectability

__all__ = [
    "BandsSource",
    "OrbitalSeries",
    "PdosSource",
    "ThermoSource",
    "read_bands_folder",
    "read_pdos_folder",
    "read_thermo_folder",
]

NOT_BANDS = _("{name} não é uma pasta de bandas")
NOT_PDOS = _("{name} não é uma pasta de PDOS")
NO_THERMO = _("{name} não tem thermo_control")
NO_PW_INPUT = _("{name} não tem o input do pw.x que o thermo_pw lê")
SPIN_BANDS = _("{name} tem dois canais de spin: o tipo Wannier90 trata um só")
UNREADABLE = _("Não foi possível ler {name}: {error}")


@dataclass(frozen=True, eq=False)
class BandsSource(FolderInfo):
    ranges: tuple[tuple[float, float], ...] = ()  # (min, max) of each band, eV
    fermi: float | None = None  # from the folder's SCF output
    card: KPointsCard | None = field(default=None, repr=False)  # the bands.in's K_POINTS
    cell: np.ndarray | None = field(default=None, repr=False)  # the bands.in's cell, rows in Å
    alat: float = 0.0  # Å, the unit of ``tpiba`` k-points
    hs_x: tuple[float, ...] = ()  # bands.x's high-symmetry points: x coordinate...
    hs_kpoints: tuple[tuple[float, ...], ...] = ()  # ... and Cartesian position (2π/alat)
    labels: tuple[str, ...] = ()  # typed in Lain for the folder's plot, one per tick ("": none)


@dataclass(frozen=True, eq=False)
class OrbitalSeries:
    atom: int
    species: str
    wfc: int
    l: str  # noqa: E741  (projwfc's letter: s, p, d, f)
    j: float | None  # spin-orbit: the total angular momentum
    cumulative: np.ndarray = field(repr=False)  # trapezoid integral of ldos from the first energy


@dataclass(frozen=True, eq=False)
class PdosSource(FolderInfo):
    energy: np.ndarray = field(default_factory=lambda: np.empty(0), repr=False)
    series: tuple[OrbitalSeries, ...] = ()
    fermi: float | None = None  # the SCF output's, else the NSCF's
    regions: tuple[EmptyRegion, ...] = ()  # of the total DOS, in energy order
    eigenvalues: np.ndarray = field(
        default_factory=lambda: np.empty((0, 0)), repr=False
    )  # (nk, nbnd)
    # The projectabilities of the projwfc.x output, fitted (spec 126): None without them.
    projectability: ProjectabilityFit | None = None


@dataclass(frozen=True, eq=False)
class ThermoSource(FolderInfo):
    thermo_in: Path | None = None
    pw_in: Path | None = None


def _results(path: Path, sniff: SniffFn) -> list[DetectionResult]:
    try:
        return detect_folder(path, sniff)
    except OSError as exc:
        raise FolderInputError(UNREADABLE.format(name=path.name, error=exc)) from exc


def _result(path: Path, kind: str, refused: str) -> tuple[DetectionResult, SniffFn]:
    """The complete result of ``kind`` the folder holds; ``refused`` when there is none."""
    sniff = SniffCache().sniff  # a fresh cache: the folder may have changed since it was listed
    found = next((r for r in _results(path, sniff) if r.kind == kind and r.complete), None)
    if found is None:
        raise FolderInputError(refused.format(name=path.name))
    return found, sniff


def _typed_labels(folder: Path) -> tuple[str, ...]:
    """The labels typed for the folder's band plot ("Rótulos", comma-separated), if any."""
    stored, __ = read_plot_file(folder, "bands")
    text = stored.get("labels") if isinstance(stored, dict) else None
    if not isinstance(text, str) or not text.strip():
        return ()
    return tuple(part.strip() for part in text.split(","))


def read_bands_folder(path: Path) -> BandsSource:
    result, sniff = _result(path, "bands", NOT_BANDS)
    try:
        dataset = module_for("bands").load(result, sniff)
    except LoadError as exc:
        raise FolderInputError(UNREADABLE.format(name=path.name, error=exc)) from exc
    if dataset.bands_down is not None:
        raise FolderInputError(SPIN_BANDS.format(name=path.name))
    energies = np.asarray(dataset.bands.energies, dtype=float)  # (nbnd, nk)
    ranges = tuple((float(row.min()), float(row.max())) for row in energies if row.size)
    card, cell, alat = None, None, 0.0
    bands_in = result.file("bands_in")
    if bands_in is not None:
        parsed = read_input(bands_in)
        card = parsed.kpoints if parsed is not None else None
        try:
            crystal = crystal_from_editor(
                InputEditor.from_text(bands_in.read_text(errors="replace"))
            )
            cell, alat = np.asarray(crystal.cell, dtype=float), float(crystal.alat)
        except (OSError, StructureError):
            pass
    bandsx_out = result.file("bandsx_out")
    bandsx = sniff(bandsx_out).bandsx if bandsx_out is not None else None
    return BandsSource(
        path,
        ranges,
        dataset.fermi,
        card,
        cell,
        alat,
        bandsx.hs_x if bandsx is not None else (),
        bandsx.hs_kpoints if bandsx is not None else (),
        _typed_labels(path),
    )


def _running_integral(energy: np.ndarray, values: np.ndarray) -> np.ndarray:
    """``out[i]`` = the trapezoid integral of ``values`` from ``energy[0]`` to ``energy[i]``."""
    steps = np.diff(energy) * (values[1:] + values[:-1]) / 2
    return np.concatenate(([0.0], np.cumsum(steps)))


def _fermi(result: DetectionResult, sniff: SniffFn) -> float | None:
    for role in ("scf_out", "nscf_out"):
        output = result.file(role)
        pw = sniff(output).pw if output is not None else None
        if pw is not None and pw.fermi is not None:
            return pw.fermi
    return None


def _eigenvalues(result: DetectionResult, sniff: SniffFn) -> np.ndarray:
    """The NSCF's eigenvalues, (nk, nbnd); empty when it printed none (more than 100 k-points)."""
    output = result.file("nscf_out")
    if output is None:
        return np.empty((0, 0))
    try:
        bands, __ = bands_from_pw_output(output, sniff(output).pw)
    except (LoadError, OSError, ValueError):
        return np.empty((0, 0))
    return np.asarray(bands.energies, dtype=float).T


def _projectability(result: DetectionResult) -> ProjectabilityFit | None:
    """The fit of the projwfc.x output's projectabilities; None without the output, when it cannot be
    read or prints none (the folder still serves ``num_wann`` and the edges)."""
    output = result.file("projwfc_out")
    if output is None:
        return None
    try:
        energies, found = read_projectabilities(output)
    except OSError:
        return None
    return fit_projectability(energies, found)


def read_pdos_folder(path: Path) -> PdosSource:
    result, sniff = _result(path, "pdos", NOT_PDOS)
    try:
        data = load_pdos(result.files.get("pdos_atm", []), result.file("pdos_tot"))
    except (PdosFormatError, OSError) as exc:
        raise FolderInputError(UNREADABLE.format(name=path.name, error=exc)) from exc
    energy = np.asarray(data.energy, dtype=float)
    series = []
    for found in data.series:
        channel = found.channel
        ldos = channel.up if channel.down is None else channel.up + channel.down
        series.append(
            OrbitalSeries(
                found.atom,
                found.species,
                found.wfc,
                found.l,
                found.j,
                _running_integral(energy, np.asarray(ldos, dtype=float)),
            )
        )
    total = data.total
    if total is None and data.series:
        total = data.series[0].channel
        for found in data.series[1:]:
            total = total + found.channel
    regions = tuple(empty_regions(energy, total)) if total is not None else ()
    return PdosSource(
        path,
        energy,
        tuple(series),
        _fermi(result, sniff),
        regions,
        _eigenvalues(result, sniff),
        _projectability(result),
    )


def read_thermo_folder(path: Path) -> ThermoSource:
    """A thermo_pw folder: its ``thermo_control`` and the pw.x input it reads (as detection ranks
    them), with or without its output."""
    found = next((r for r in _results(path, SniffCache().sniff) if r.kind == "thermo_pw"), None)
    thermo_in = found.file("thermo_in") if found is not None else None
    if found is None or thermo_in is None:
        raise FolderInputError(NO_THERMO.format(name=path.name))
    pw_in = found.file("pw_in")
    if pw_in is None:
        raise FolderInputError(NO_PW_INPUT.format(name=path.name))
    return ThermoSource(path, thermo_in, pw_in)
