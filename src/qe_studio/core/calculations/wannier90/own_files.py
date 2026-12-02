"""The files of the Wannier90 folder itself (spec 113 R4.1), as the user's script reads them
(``plot_wannier_pure.py:395-414``, ``:432-449``, ``:514-518``, ``:572-578``).

- the ``.win`` (role ``win``) and its seed;
- the ``.wout`` of that seed, identified by content, for its convergence (spec 125);
- E_F, the energy the BoltzWann chemical potentials are measured from: the NSCF output, then the SCF
  (roles ``nscf_out`` and ``scf_out``, identified by content);
- τ: what postw90.x printed (``.wpout``), else ``boltz_relax_time`` of the ``.win``, else
  Wannier90's default of 10 fs;
- the four transport grids and the DOS, from the files of the ``boltz`` role told apart by their
  header (``boltz_kind``);
- the bands Wannier90 interpolated, their labels and the ``.eig``, found by the seed (the names
  Wannier90 gives files without a header) and checked by their shape.

Only the ``.win`` and the four grids are required (``LoadError``); a problem with anything else is a
note and the part is None.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

import numpy as np

from ....i18n import _
from ... import cancel
from ...analysis.transport import TransportSet, off_plane
from ...qe.bands_x import BandData
from ...qe.wannier90.bands import Label, read_band_dat, read_eig, read_labelinfo
from ...qe.wannier90.boltzwann import (
    COMPONENTS,
    BoltzDos,
    BoltzGrid,
    boltz_kind,
    load_boltz,
    read_boltzdos,
    relaxation_time,
)
from ...qe.wannier90.win import WinFile, read_win
from ...qe.wannier90.wout import WoutFile, read_wout
from ...sniff import FileKind
from ..base import DetectionResult, LoadError, SniffFn

__all__ = ["DEFAULT_TAU_FS", "GRID_FILES", "OwnFiles", "companions", "read_own", "required"]

T = TypeVar("T")
DEFAULT_TAU_FS = 10.0  # Wannier90's default boltz_relax_time
GRID_FILES = {kind: f"_{kind}.dat" for kind in COMPONENTS}  # how the messages name each grid


def companions(win: Path) -> dict[str, Path]:
    """The files Wannier90 names after the seed of ``win``."""
    seed, folder = win.stem, win.parent
    return {
        "wout": folder / f"{seed}.wout",
        "band_dat": folder / f"{seed}_band.dat",
        "labelinfo": folder / f"{seed}_band.labelinfo.dat",
        "eig": folder / f"{seed}.eig",
    }


@dataclass(frozen=True, eq=False)
class OwnFiles:
    seed: str
    win: WinFile
    fermi: float | None  # eV
    fermi_file: Path | None
    tau_fs: float
    tau_source: str  # "wpout", "win" or "default"
    transport: TransportSet
    off_plane: dict[str, list[tuple[str, float]]]  # "σ", "K" → the components left out
    boltz_dos: BoltzDos | None
    w90_bands: BandData | None  # x in Å⁻¹, energies absolute
    labels: tuple[Label, ...]
    eig: np.ndarray | None  # (nk, nb), absolute
    mesh: np.ndarray | None  # the ``kpoints`` of the .win, fractional
    notes: list[str] = field(default_factory=list)
    wout: WoutFile | None = None  # None without the seed's .wout, or when it cannot be read
    wout_file: Path | None = None


def _fermi(result: DetectionResult, sniff: SniffFn) -> tuple[float | None, Path | None]:
    for role in ("nscf_out", "scf_out"):
        path = result.file(role)
        pw = sniff(path).pw if path is not None else None
        if pw is not None and pw.fermi is not None:
            return pw.fermi, path
    return None, None


def _tau(result: DetectionResult, win: WinFile, notes: list[str]) -> tuple[float, str]:
    wpout = result.file("wpout")
    if wpout is not None:
        try:
            tau = relaxation_time(wpout.read_text(encoding="utf-8", errors="replace"))
        except OSError as exc:
            tau = None
            notes.append(
                _("Não foi possível ler {name}: {error}").format(name=wpout.name, error=exc)
            )
        if tau is not None:
            return tau, "wpout"
    try:
        tau = win.number("boltz_relax_time")
    except ValueError as exc:
        notes.append(str(exc))
        tau = None
    return (tau, "win") if tau is not None else (DEFAULT_TAU_FS, "default")


def _boltz_files(result: DetectionResult, seed: str) -> dict[str, Path]:
    """The BoltzWann file of each kind; the seed's first when there are several."""
    files = sorted(result.files.get("boltz", []), key=lambda p: not p.name.startswith(seed + "_"))
    found: dict[str, Path] = {}
    for path in files:
        try:
            kind = boltz_kind(path)
        except OSError:
            continue
        if kind is not None:
            found.setdefault(kind, path)
    return found


def required(result: DetectionResult) -> tuple[WinFile, dict[str, Path]]:
    """The ``.win`` and the BoltzWann file of each kind, the four transport grids among them, without
    reading the grids (spec 114 checks them before asking for the other folders). Raises
    ``LoadError``."""
    win_path = result.file("win")
    if win_path is None:
        raise LoadError(_("Sem o .win do Wannier90"))
    try:
        win = read_win(win_path.read_text(encoding="utf-8", errors="replace"))
    except OSError as exc:
        raise LoadError(
            _("Não foi possível ler {name}: {error}").format(name=win_path.name, error=exc)
        ) from exc
    files = _boltz_files(result, win_path.stem)
    absent = [GRID_FILES[kind] for kind in COMPONENTS if kind not in files]
    if absent:
        raise LoadError(
            _("Faltam os arquivos do BoltzWann: {names}").format(names=", ".join(absent))
        )
    return win, files


def _grids(files: dict[str, Path]) -> dict[str, BoltzGrid]:
    grids = {}
    for kind, ncomp in COMPONENTS.items():
        try:
            grids[kind] = load_boltz(files[kind], ncomp)
        except (OSError, ValueError) as exc:
            raise LoadError(str(exc)) from exc
    return grids


def _optional(read: Callable[[Path], T], path: Path, notes: list[str]) -> T | None:
    """``read(path)``, or None (with a note when the file is there but unreadable)."""
    if not path.is_file():
        return None
    try:
        return read(path)
    except (OSError, ValueError) as exc:
        notes.append(_("Não foi possível ler {name}: {error}").format(name=path.name, error=exc))
        return None


def read_own(result: DetectionResult, sniff: SniffFn) -> OwnFiles:
    """Raises ``LoadError`` without the ``.win`` or one of the four transport grids."""
    win, files = required(result)
    win_path = result.file("win")
    assert win_path is not None  # ``required`` raised otherwise
    seed = win_path.stem
    notes: list[str] = []
    grids = _grids(files)
    cancel.check()
    try:
        transport = TransportSet.from_grids(
            grids["seebeck"], grids["elcond"], grids["sigmas"], grids["kappa"], win.normal
        )
    except ValueError as exc:
        raise LoadError(str(exc)) from exc
    left_out = {
        "σ": off_plane(grids["elcond"].data, win.normal),
        "K": off_plane(grids["kappa"].data, win.normal),
    }
    del grids  # the raw tables are the big part: only the plane block stays
    fermi, fermi_file = _fermi(result, sniff)
    tau, tau_source = _tau(result, win, notes)
    dos = _optional(read_boltzdos, files["boltzdos"], notes) if "boltzdos" in files else None
    paths = companions(win_path)
    bands = _optional(read_band_dat, paths["band_dat"], notes)
    labels = _optional(read_labelinfo, paths["labelinfo"], notes) or []
    eig = _optional(read_eig, paths["eig"], notes)
    wout_file = paths["wout"] if sniff(paths["wout"]).kind is FileKind.W90_OUT else None
    wout = _optional(read_wout, wout_file, notes) if wout_file is not None else None
    try:
        mesh = win.kpoints() if win.blocks.get("kpoints") else None
    except ValueError as exc:
        notes.append(str(exc))
        mesh = None
    return OwnFiles(
        seed,
        win,
        fermi,
        fermi_file,
        tau,
        tau_source,
        transport,
        left_out,
        dos,
        bands,
        tuple(labels),
        eig,
        mesh,
        list(win.warnings) + notes,
        wout=wout,
        wout_file=wout_file,
    )
