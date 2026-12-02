"""The other folders a Wannier90 plot reads (spec 113 R3.1): the bands run, the PDOS run, the bulk's
thermo_pw run, the bulk's SCF input and, on a surface, the thermo_pw run of the 2D layer (spec 123).

"Criar cálculo" writes their paths into the ``fingerprint.md`` of the new folder under fixed keys
(spec 112, ``core/calc_create/fingerprint.py:read_sources``): ``bands``, ``pdos``, ``thermo_pw`` and
``bulk_scf`` (a file); ``thermo_layer`` is only chosen in the dialog of spec 114. A path inside the
project's ``local_root`` is written relative to it, so it is looked for walking up from the folder
(the first ancestor ``A`` where ``A / path`` exists), which needs no knowledge of the root and
survives moving the project. A path that no longer exists is left out with a warning.

The order of use (spec 114): the ``fingerprint.md``, then what the user chose and Lain keeps
(``FolderMemory.sources``), then a dialog. Runs in a worker (it touches the disk).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path

from ....i18n import _

__all__ = ["FILE_KEYS", "SOURCE_KEYS", "SOURCE_LABELS", "Sources", "sources_from_fingerprint"]

SOURCE_KEYS = ("bands", "pdos", "thermo_pw", "bulk_scf", "thermo_layer")
FILE_KEYS = frozenset({"bulk_scf"})  # the others are folders
# What the plot panel and the dialog of spec 114 call each one.
SOURCE_LABELS = {
    "bands": _("Pasta de bandas"),
    "pdos": _("Pasta de PDOS"),
    "thermo_pw": _("Pasta do thermo_pw (bulk)"),
    "bulk_scf": _("SCF do bulk"),
    "thermo_layer": _("Pasta do thermo_pw (camada 2D)"),
}


@dataclass(frozen=True)
class Sources:
    bands: Path | None = None  # folder of the bands run (pw.x bands + bands.x)
    pdos: Path | None = None  # folder of the PDOS run (projwfc.x)
    thermo_pw: Path | None = None  # folder of the bulk's thermo_pw run
    bulk_scf: Path | None = None  # the bulk's SCF input (a file)
    thermo_layer: Path | None = None  # folder of the 2D layer's thermo_pw run (spec 123)
    warnings: tuple[str, ...] = ()

    @classmethod
    def from_mapping(cls, found: Mapping[str, Path], warnings: tuple[str, ...] = ()) -> Sources:
        return cls(
            **{key: Path(found[key]) for key in SOURCE_KEYS if found.get(key)}, warnings=warnings
        )

    def mapping(self) -> dict[str, Path]:
        """The paths that are set, by key."""
        return {
            item.name: value
            for item in fields(self)
            if item.name in SOURCE_KEYS and (value := getattr(self, item.name)) is not None
        }


def _resolved(folder: Path, text: str) -> Path | None:
    path = Path(text).expanduser()
    if path.is_absolute():
        return path if path.exists() else None
    for base in (folder, *folder.parents):
        candidate = base / path
        if candidate.exists():
            return candidate
    return None


def sources_from_fingerprint(folder: Path) -> Sources:
    """The paths of ``<folder>/fingerprint.md``; an empty ``Sources`` without the file."""
    # Here: "Criar cálculo" imports the calculation registry, whose Wannier90 figures import this.
    from ...calc_create.fingerprint import FINGERPRINT_NAME, read_sources

    folder = Path(folder).absolute()
    try:
        text = (folder / FINGERPRINT_NAME).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return Sources()
    found: dict[str, Path] = {}
    warnings = []
    for key, written in read_sources(text).items():
        if key not in SOURCE_KEYS:
            continue
        path = _resolved(folder, written)
        if path is not None:
            found[key] = path
        elif key in FILE_KEYS:
            warnings.append(
                _("O arquivo {caminho} do fingerprint.md não existe mais").format(caminho=written)
            )
        else:
            warnings.append(
                _("A pasta {caminho} do fingerprint.md não existe mais").format(caminho=written)
            )
    return Sources.from_mapping(found, tuple(warnings))
