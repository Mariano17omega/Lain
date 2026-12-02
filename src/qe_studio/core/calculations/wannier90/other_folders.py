"""What a Wannier90 plot reads from other folders (spec 113 R4.1, R4.2, R5), each found by content
(``detect_folder``) like any folder of the project:

- the bands run: the DFT bands along the path (Lain's own reader, ``module_for("bands")``), its E_F,
  ``alat`` (the unit of the bands.x path, 2π/alat) and the high-symmetry points;
- the PDOS run: the total DOS of projwfc.x, its E_F (NSCF, then SCF, as the script) and ``degauss``
  (printed by projwfc.x: ``ngauss,degauss=   0    0.010000``);
- the bulk: the SCF input chosen for it, else the pw.x input thermo_pw reads (``BulkFacts``);
- the thermo_pw output (``parse_thermo_output``, spec 110): the Hill V_P, V_G and ν of the Slack model;
- on a surface, the thermo_pw run of the 2D layer (spec 123): its C_ij and the pw.x input of its
  supercell (``analysis/layer2d.py:LayerFacts``).

Each part fails on its own: its key goes to ``missing`` and the reason to ``notes``, and the rest of
the plot goes on. The layer is optional and only some figures use it: why it is missing goes to
``layer_reason``, which the κ_L figures show when their "Correção 2D" is on. ``detect_folder`` and ``module_for`` are imported where used: the calculation modules
of these plots are part of the registry detection reads (spec 114).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path

import numpy as np

from ....i18n import _
from ...analysis.bulk import BulkFacts
from ...analysis.layer2d import LayerFacts
from ...qe.projwfc import PdosFormatError, load_pdos
from ...qe.thermo_pw import ThermoOutput, parse_thermo_output
from ...qe.units import BOHR_TO_ANGSTROM
from ...qe.wannier90.sources import Sources
from ...sniff import SniffCache
from ..base import DetectionResult, LoadError, SniffFn

__all__ = ["DftBands", "OtherFolders", "ProjwfcDos", "read_other"]

_DEGAUSS = re.compile(r"ngauss,degauss=\s*\S+\s+([-\d.EeDd+]+)")
_PROJWFC_HEAD_LINES = 200


@dataclass(frozen=True, eq=False)
class DftBands:
    folder: Path
    x: np.ndarray  # path length in 2π/alat (bands.x)
    energies: np.ndarray  # (nbnd, nk), eV, absolute
    fermi: float | None
    alat: float | None  # Å
    ticks: np.ndarray  # x of the high-symmetry points
    tick_labels: tuple[str, ...]


@dataclass(frozen=True, eq=False)
class ProjwfcDos:
    folder: Path
    energy: np.ndarray  # eV, absolute
    dos: np.ndarray  # the total DOS (both spins summed)
    fermi: float | None
    degauss: float | None  # Ry


@dataclass(frozen=True, eq=False)
class OtherFolders:
    dft: DftBands | None = None
    projwfc: ProjwfcDos | None = None
    bulk: BulkFacts | None = None
    bulk_file: Path | None = None
    thermo: ThermoOutput | None = None
    thermo_file: Path | None = None
    missing: tuple[str, ...] = ()
    notes: list[str] = field(default_factory=list)
    layer: LayerFacts | None = None  # the 2D layer (spec 123)
    layer_file: Path | None = None  # its thermo_pw output
    layer_input: Path | None = None  # the pw.x input of its supercell
    layer_reason: str = ""  # why there is no layer


class _Skip(Exception):
    """A part that cannot be read; the message says why."""


def _result(
    folder: Path, kind: str, sniff: SniffFn, refused: str, complete: bool = True
) -> DetectionResult:
    """The result of ``kind`` the folder holds (complete, unless ``complete`` is False)."""
    from ...detection import detect_folder

    try:
        results = detect_folder(folder, sniff)
    except OSError as exc:
        raise _Skip(str(exc)) from exc
    found = next((r for r in results if r.kind == kind and (r.complete or not complete)), None)
    if found is None:
        raise _Skip(refused)
    return found


def _alat(result: DetectionResult, sniff: SniffFn) -> float | None:
    for role in ("scf_out", "bands_out"):
        path = result.file(role)
        pw = sniff(path).pw if path is not None else None
        if pw is not None and pw.alat_bohr is not None:
            return pw.alat_bohr * BOHR_TO_ANGSTROM
    return None


def _bands(folder: Path, notes: list[str]) -> DftBands:
    from .. import module_for

    sniff = SniffCache().sniff
    result = _result(folder, "bands", sniff, _("não é uma pasta de bandas"))
    try:
        dataset = module_for("bands").load(result, sniff)
    except (LoadError, OSError, ValueError) as exc:
        raise _Skip(str(exc)) from exc
    if dataset.bands_down is not None:
        notes.append(_("A pasta de bandas tem dois canais de spin: usado o primeiro"))
    return DftBands(
        folder,
        np.asarray(dataset.bands.x, float),
        np.asarray(dataset.bands.energies, float),
        dataset.fermi,
        _alat(result, sniff),
        np.asarray(dataset.ticks, float),
        tuple(dataset.labels),
    )


def _degauss(path: Path | None) -> float | None:
    if path is None:
        return None
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            head = "".join(islice(handle, _PROJWFC_HEAD_LINES))
    except OSError:
        return None
    match = _DEGAUSS.search(head)
    return float(match.group(1).replace("D", "E").replace("d", "e")) if match else None


def _pdos(folder: Path) -> ProjwfcDos:
    sniff = SniffCache().sniff
    result = _result(folder, "pdos", sniff, _("não é uma pasta de PDOS"))
    try:
        data = load_pdos(result.files.get("pdos_atm", []), result.file("pdos_tot"))
    except (PdosFormatError, OSError, ValueError) as exc:
        raise _Skip(str(exc)) from exc
    total = data.total
    if total is None and data.series:
        total = data.series[0].channel
        for series in data.series[1:]:
            total = total + series.channel
    if total is None:
        raise _Skip(_("sem a DOS total"))
    dos = total.up if total.down is None else total.up + total.down
    fermi = None
    for role in ("nscf_out", "scf_out"):
        path = result.file(role)
        pw = sniff(path).pw if path is not None else None
        if pw is not None and pw.fermi is not None:
            fermi = pw.fermi
            break
    degauss = _degauss(result.file("projwfc_out"))
    return ProjwfcDos(
        folder, np.asarray(data.energy, float), np.asarray(dos, float), fermi, degauss
    )


def _thermo(folder: Path) -> tuple[DetectionResult, ThermoOutput | None, Path | None]:
    refused = _("não é uma pasta do thermo_pw")
    found = _result(folder, "thermo_pw", SniffCache().sniff, refused, complete=False)
    output = found.file("thermo_out")
    if output is None:
        return found, None, None
    try:
        with open(output, encoding="utf-8", errors="replace") as handle:
            return found, parse_thermo_output(handle), output
    except OSError as exc:
        raise _Skip(str(exc)) from exc


def no_layer_folder() -> str:
    return _("sem a pasta do thermo_pw da camada")


def _layer(folder: Path) -> tuple[LayerFacts, Path, Path]:
    """The layer of a thermo_pw folder: its output's C_ij and the supercell of its pw.x input."""
    found, thermo, output = _thermo(folder)
    if thermo is None or output is None:
        raise _Skip(_("a pasta do thermo_pw da camada não tem a saída do thermo_pw"))
    if thermo.elastic is None:
        raise _Skip(_("a saída do thermo_pw da camada não tem as constantes elásticas C_ij"))
    pw_in = found.file("pw_in")
    if pw_in is None:
        raise _Skip(_("a pasta do thermo_pw da camada não tem a entrada do pw.x"))
    try:
        text = pw_in.read_text(encoding="utf-8", errors="replace")
        return LayerFacts.from_input(text, thermo.elastic), output, pw_in
    except (OSError, ValueError) as exc:
        raise _Skip(str(exc)) from exc


def _bulk(path: Path) -> BulkFacts:
    try:
        return BulkFacts.from_input(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError) as exc:
        raise _Skip(str(exc)) from exc


def read_other(sources: Sources) -> OtherFolders:
    """Every part ``sources`` points to; ``missing`` names those that could not be read."""
    notes: list[str] = list(sources.warnings)
    missing: list[str] = []

    def failed(key: str, label: str, path: Path, exc: Exception) -> None:
        missing.append(key)
        notes.append(_("{what} ({name}): {error}").format(what=label, name=path.name, error=exc))

    dft = projwfc = bulk = thermo = None
    bulk_file = thermo_file = None
    if sources.bands is not None:
        try:
            dft = _bands(sources.bands, notes)
        except _Skip as exc:
            failed("bands", _("Pasta de bandas"), sources.bands, exc)
    else:
        missing.append("bands")
    if sources.pdos is not None:
        try:
            projwfc = _pdos(sources.pdos)
        except _Skip as exc:
            failed("pdos", _("Pasta de PDOS"), sources.pdos, exc)
    else:
        missing.append("pdos")
    thermo_result = None
    if sources.thermo_pw is not None:
        try:
            thermo_result, thermo, thermo_file = _thermo(sources.thermo_pw)
        except _Skip as exc:
            notes.append(
                _("{what} ({name}): {error}").format(
                    what=_("Pasta do thermo_pw"), name=sources.thermo_pw.name, error=exc
                )
            )
        if thermo is None and thermo_result is not None:
            notes.append(_("A pasta do thermo_pw não tem a saída do thermo_pw"))
    if thermo is None:
        missing.append("thermo_pw")
    bulk_file = sources.bulk_scf
    if bulk_file is None and thermo_result is not None:
        bulk_file = thermo_result.file("pw_in")
    if bulk_file is not None:
        try:
            bulk = _bulk(bulk_file)
        except _Skip as exc:
            failed("bulk", _("Estrutura do bulk"), bulk_file, exc)
            bulk_file = None
    else:
        missing.append("bulk")
    layer = layer_file = layer_input = None
    layer_reason = no_layer_folder()
    if sources.thermo_layer is not None:
        try:
            layer, layer_file, layer_input = _layer(sources.thermo_layer)
            layer_reason = ""
        except _Skip as exc:
            layer_reason = str(exc)
    return OtherFolders(
        dft,
        projwfc,
        bulk,
        bulk_file,
        thermo,
        thermo_file,
        tuple(missing),
        notes,
        layer,
        layer_file,
        layer_input,
        layer_reason,
    )
