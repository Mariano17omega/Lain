"""What the folders of the Wannier90 type give its plan (spec 112 R2–R5), and its ``geracao.md``.

The plan of ``wannier90.py`` reads the values the folder fields hold (``BandsSource``, ``PdosSource``, read
in a worker) and asks this module, in order:

1. ``fermi_of``: E_F from the base SCF's output, which is the run pw2wannier90.x uses; the bands folder's,
   then the PDOS folder's, only without it. A folder whose E_F differs from the base SCF's by more than
   0.05 eV is said: it may be another structure.
2. ``edges_of``: the edges the windows start from, from the bands folder, else the PDOS folder, else the
   base SCF's output (spec 111).
3. ``report_file``: what was used and where it came from, written to ``geracao.md`` when a folder is
   filled, with the table of orbitals the user may copy into ``projections``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ....i18n import _
from ..folders import FolderInfo
from ..scf_info import ScfInfo
from ..surface.report import decimal, report_file
from ..wannier.edges import edges_from_bands, edges_from_pdos
from ..wannier.num_wann import WannierCount
from ..wannier.sources import BandsSource, PdosSource
from ..wannier.win import energy_text
from ..wannier.windows import ENERGY_KEYS, Edges, Windows, scf_edges
from .base import PlannedFile
from .wannier90_fields import BANDS_DIR, FOLDERS, PDOS_DIR

__all__ = ["Filled", "edges_of", "fermi_of", "filled", "report"]

FERMI_TOLERANCE = 0.05  # eV
SCF_SOURCE = _("saída do SCF base")
BANDS_SOURCE = _("pasta de bandas ({name})")
PDOS_SOURCE = _("pasta de PDOS ({name})")
TYPED = _("digitado")
FERMI_DIFFERS = _("O E_F de {folder} difere do SCF base em {d} eV: confira se é a mesma estrutura")


@dataclass
class Filled:
    """The folders the fields hold and what the plan took from them, for ``geracao.md``."""

    bands: BandsSource | None
    pdos: PdosSource | None
    any_folder: (
        bool  # a folder field is filled (the thermo_pw one counts): ``geracao.md`` is written
    )
    fermi: float | None = None
    fermi_source: str = ""
    edges: Edges | None = None
    edges_source: str = ""
    from_scf: bool = False  # the edges are the base SCF's (spec 111's warnings apply)
    count: WannierCount | None = None
    num_wann_source: str = ""
    path_source: str = ""
    warnings: list[str] = field(default_factory=list)


def _bands_source(bands: BandsSource) -> str:
    return BANDS_SOURCE.format(name=bands.path.name)


def _pdos_source(pdos: PdosSource) -> str:
    return PDOS_SOURCE.format(name=pdos.path.name)


def filled(values: Mapping[str, Any]) -> Filled:
    """The folders among the resolved ``values``."""
    bands, pdos = values.get(BANDS_DIR), values.get(PDOS_DIR)
    return Filled(
        bands if isinstance(bands, BandsSource) else None,
        pdos if isinstance(pdos, PdosSource) else None,
        any(isinstance(values.get(key), FolderInfo) for key in FOLDERS),
    )


def fermi_of(scf: ScfInfo, found: Filled) -> list[tuple[str, str]]:
    """Set ``found.fermi`` and its source; (folder field, warning) for each folder whose E_F differs
    from the base SCF's."""
    folders: list[tuple[str, str, float]] = []
    if found.bands is not None and found.bands.fermi is not None:
        folders.append((BANDS_DIR, _bands_source(found.bands), found.bands.fermi))
    if found.pdos is not None and found.pdos.fermi is not None:
        folders.append((PDOS_DIR, _pdos_source(found.pdos), found.pdos.fermi))
    warnings: list[tuple[str, str]] = []
    if scf.scf_fermi is not None:
        found.fermi, found.fermi_source = scf.scf_fermi, SCF_SOURCE
        for field_id, source, fermi in folders:
            if abs(fermi - scf.scf_fermi) > FERMI_TOLERANCE:
                gap = decimal(abs(fermi - scf.scf_fermi), 3)
                warnings.append((field_id, FERMI_DIFFERS.format(folder=source, d=gap)))
    elif folders:
        __, found.fermi_source, found.fermi = folders[0]
    return warnings


def edges_of(scf: ScfInfo, found: Filled) -> list[tuple[str, str]]:
    """Set ``found.edges`` (None: no E_F at all) and their source; (folder field, warning) when the
    folder shows no gap near E_F."""
    fermi = found.fermi
    if fermi is None:
        return []
    note, field_id = None, ""
    if found.bands is not None and found.bands.ranges:
        found.edges, note = edges_from_bands(found.bands.ranges, fermi)
        found.edges_source, field_id = _bands_source(found.bands), BANDS_DIR
    elif found.pdos is not None and found.pdos.energy.size:
        found.edges, note = edges_from_pdos(found.pdos.regions, fermi)
        found.edges_source, field_id = _pdos_source(found.pdos), PDOS_DIR
    elif scf.scf_fermi is not None:
        found.edges = scf_edges(scf.scf_fermi, scf.scf_lumo, scf.scf_fermi_kind)
        found.edges_source, found.from_scf = SCF_SOURCE, True
    else:  # E_F from a folder that gives no edges (a PDOS without a grid): E_F on both sides
        found.edges, found.edges_source = Edges(fermi, fermi), found.fermi_source
    return [(field_id, note)] if note else []


def _orbital_table(count: WannierCount) -> str:
    atom, species, orbital = _("Átomo"), _("Espécie"), _("Orbital")
    share, mult, counted = _("Fração"), _("Multiplicidade"), _("Contado")
    rows = [
        _("## Orbitais na janela externa"),
        "",
        f"| {atom} | {species} | {orbital} | {share} | {mult} | {counted} |",
        "|---:|---|---|---:|---:|---|",
    ]
    yes = _("sim")
    rows += [
        f"| {row.atom} | {row.species} | {row.orbital} | {decimal(row.fraction, 4)} | "
        f"{row.multiplicity} | {yes if row.counted else ''} |"
        for row in count.rows
    ]
    return "\n".join(rows)


def report(
    found: Filled,
    windows: Windows,
    num_wann: int | None,
    notes: Sequence[str],
    projections: Sequence[tuple[str, str]] = (),
    blocks: Sequence[str] = (),
) -> PlannedFile:
    """``geracao.md``: the E_F and the edges with their sources, the six energies with their rules,
    ``num_wann`` and the orbitals, the band path's source, the lines of the initial projections
    (``wannier90_scdm.report_lines``, spec 126) and the warnings; ``blocks`` after the table of
    orbitals (the projections of the PDOS, spec 142)."""
    unknown = _("desconhecido")

    def energy(value: float | None) -> str:
        return energy_text(value) if value is not None else unknown

    def level(value: float | None) -> str:  # E_F and the edges, with the 4 decimals QE prints
        return decimal(value, 4) if value is not None else unknown

    lines: list[tuple[str, str]] = [
        ("E_F", f"{level(found.fermi)} eV ({found.fermi_source or unknown})"),
    ]
    if found.edges is not None:
        edges = found.edges
        lines.append(
            (
                _("Bordas"),
                f"{edges.low_name} = {level(edges.low)} eV, {edges.high_name} = "
                f"{level(edges.high)} eV ({found.edges_source})",
            )
        )
    values = windows.by_key()
    for key in ENERGY_KEYS:
        rule = windows.rules.get(key)
        lines.append((key, f"{energy(values[key])} eV ({rule or TYPED})"))
    lines.append(
        ("num_wann", f"{num_wann if num_wann is not None else unknown} ({found.num_wann_source})")
    )
    lines.append(("kpoint_path", found.path_source or unknown))
    lines += projections
    lines += [(_("Aviso"), text) for text in dict.fromkeys([*found.warnings, *notes])]
    tables = [_orbital_table(found.count)] if found.count and found.count.rows else []
    return report_file(lines, [*tables, *blocks])
