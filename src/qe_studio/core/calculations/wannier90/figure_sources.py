"""The other folders of the Wannier90 figures and which figures can open (spec 114 R3, R4). No Qt.

Where each source comes from, in order (the user's decision on the spec's review):

1. what the user chose in the dialog "Pastas do Wannier90" and Lain keeps in ``.lain/``
   (``FolderMemory.sources``): an explicit choice is newer than the file;
2. the folder's ``fingerprint.md``, written by "Criar cálculo" (spec 112), which Lain never edits;
3. nothing: the dialog asks, unless the user left that source empty before
   (``FolderMemory.declined_sources``).

The thermo_pw folder of the 2D layer (spec 123) is a row only on a surface, and the dialog asks for it
by itself only when the ``.win`` sets ``boltz_2d_dir`` to x, y or z.

``plan_sources`` and ``check_source`` read the disk: they run in a worker.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ....i18n import _, ngettext
from ...analysis.layer2d import layer_structure
from ...analysis.surface import SURFACE_DIRECTIONS, looks_like_surface
from ...qe.wannier90.sources import (
    FILE_KEYS,
    SOURCE_KEYS,
    SOURCE_LABELS,
    Sources,
    sources_from_fingerprint,
)
from ...sniff import FileKind, SniffCache
from ..base import DetectionResult
from .own_files import required

if TYPE_CHECKING:
    from ...project.folder_memory import FolderMemory
    from ..base import CalculationModule

__all__ = [
    "CHOSEN",
    "FINGERPRINT",
    "SOURCE_ROWS",
    "Resolved",
    "SourcePlan",
    "SourceRow",
    "available_figures",
    "check_source",
    "chosen_figures",
    "figure_rows",
    "plan_sources",
    "resolve_sources",
    "skipped_message",
]

FINGERPRINT = "fingerprint"  # the origin of a source read from ``fingerprint.md``
CHOSEN = "chosen"  # the origin of a source the user chose (kept in ``.lain/``)
ALWAYS_ASKED = ("bands", "pdos", "thermo_pw")


@dataclass(frozen=True)
class SourceRow:
    key: str
    surface_only: bool = False  # only a surface needs it (the correction by the bulk's volume)

    @property
    def label(self) -> str:
        return SOURCE_LABELS[self.key]

    @property
    def is_file(self) -> bool:
        return self.key in FILE_KEYS


SOURCE_ROWS = (
    SourceRow("bands"),
    SourceRow("pdos"),
    SourceRow("thermo_pw"),
    SourceRow("thermo_layer", surface_only=True),  # the 2D layer's elastic constants (spec 123)
    SourceRow("bulk_scf", surface_only=True),
)


@dataclass(frozen=True)
class Resolved:
    sources: Sources
    origins: dict[str, str] = field(default_factory=dict)  # key → FINGERPRINT | CHOSEN
    declined: frozenset[str] = frozenset()  # keys the user left empty


def resolve_sources(folder: Path, memory: FolderMemory | None) -> Resolved:
    """The sources of ``folder``'s figures: the user's choices over ``fingerprint.md``, without the
    keys the user left empty. Reads the disk (worker)."""
    found = sources_from_fingerprint(folder)
    mapping = found.mapping()
    origins = dict.fromkeys(mapping, FINGERPRINT)
    declined: frozenset[str] = frozenset()
    if memory is not None:
        for key, path in memory.sources(folder).items():
            if key in SOURCE_KEYS:
                mapping[key], origins[key] = path, CHOSEN
        declined = memory.declined_sources(folder) - {k for k, o in origins.items() if o == CHOSEN}
        for key in declined:
            mapping.pop(key, None)
            origins.pop(key, None)
    return Resolved(Sources.from_mapping(mapping, found.warnings), origins, declined)


@dataclass(frozen=True)
class SourcePlan:
    """What "Gerar gráfico" knows about a Wannier90 folder before asking anything."""

    folder: Path
    resolved: Resolved
    is_surface: bool
    layer_2d: bool = (
        False  # ``boltz_2d_dir`` is x, y or z: the layer's thermo_pw is asked (spec 123)
    )

    @property
    def sources(self) -> Sources:
        return self.resolved.sources

    @property
    def rows(self) -> tuple[SourceRow, ...]:
        """The rows of the dialog: the bulk's SCF only on a surface."""
        return tuple(row for row in SOURCE_ROWS if self.is_surface or not row.surface_only)

    @property
    def asking(self) -> tuple[str, ...]:
        """The sources that are needed, unknown and not left empty before: the dialog asks for them.
        The bulk's SCF only on a surface without the thermo_pw folder (whose pw.x input is the bulk
        otherwise); the layer's thermo_pw only with ``boltz_2d_dir`` (spec 123 R1)."""
        needed: list[str] = list(ALWAYS_ASKED)
        if self.is_surface and self.layer_2d:
            needed.append("thermo_layer")
        if self.is_surface and self.sources.thermo_pw is None:
            needed.append("bulk_scf")
        known = self.sources.mapping()
        return tuple(k for k in needed if k not in known and k not in self.resolved.declined)


def plan_sources(result: DetectionResult, memory: FolderMemory | None) -> SourcePlan:
    """The sources of ``result``'s folder and whether it is a surface (its ``.win``). Raises
    ``LoadError`` without the ``.win`` or a transport grid: then nothing is asked nor opened."""
    win, __ = required(result)
    return SourcePlan(
        result.folder,
        resolve_sources(result.folder, memory),
        looks_like_surface(win),
        win.normal in SURFACE_DIRECTIONS,
    )


def check_source(key: str, path: Path) -> str:
    """Why ``path`` cannot be the source ``key`` ("" when it can), as spec 112 checks the folders of
    "Criar cálculo": a complete bands or PDOS run, a thermo_pw folder, a pw.x input; the layer's
    thermo_pw folder also needs a vacuum in its pw.x input (spec 123 R1). Worker."""
    from ...calc_create.folders import FolderInputError
    from ...calc_create.wannier.sources import NOT_BANDS, NOT_PDOS, read_thermo_folder
    from ...detection import detect_folder

    sniff = SniffCache().sniff  # a fresh cache: the folder may have changed since it was listed
    try:
        if key in ("bands", "pdos"):
            results = detect_folder(path, sniff)
            if not any(r.kind == key and r.complete for r in results):
                return (NOT_BANDS if key == "bands" else NOT_PDOS).format(name=path.name)
        elif key == "thermo_pw":
            read_thermo_folder(path)
        elif key == "thermo_layer":
            pw_in = read_thermo_folder(path).pw_in  # never None: it raises without one
            if pw_in is not None:
                layer_structure(pw_in.read_text(encoding="utf-8", errors="replace"))
        elif key == "bulk_scf" and sniff(path).kind is not FileKind.PW_IN:
            return _("{name} não é uma entrada do pw.x").format(name=path.name)
    except (FolderInputError, ValueError) as exc:
        return str(exc)
    except OSError as exc:
        return _("Não foi possível ler {name}: {error}").format(name=path.name, error=exc)
    return ""


def available_figures(
    parent: CalculationModule[Any, Any], sources: Sources
) -> list[tuple[str, str]]:
    """``(kind, reason)`` for each figure of ``parent``, in order: the reason it cannot open (a
    source it ``needs`` is missing) or "" when it can."""
    from .. import module_for

    found = []
    for kind in parent.figures:
        needs: Iterable[str] = getattr(module_for(kind), "needs", ())
        missing = [key for key in needs if getattr(sources, key) is None]
        reason = "; ".join(MISSING_TEXT[key] for key in missing)
        found.append((kind, reason))
    return found


def figure_rows(result: DetectionResult, memory: FolderMemory | None) -> list[tuple[str, str]]:
    """The figures of ``result``'s folder for the panel's "Tipo de gráfico" (spec 121), as
    ``(kind, reason)``: the reason only when a source the figure needs was left empty, since an
    unknown one is asked for when the figures open. Reads the disk (worker)."""
    from .. import module_for

    resolved = resolve_sources(result.folder, memory)
    rows = []
    for kind in result.module.figures:
        needs: Iterable[str] = getattr(module_for(kind), "needs", ())
        left = [k for k in needs if getattr(resolved.sources, k) is None and k in resolved.declined]
        rows.append((kind, "; ".join(MISSING_TEXT[key] for key in left)))
    return rows


def chosen_figures(
    figures: list[tuple[str, str]], choice: str | None
) -> tuple[list[str], list[tuple[str, str]]]:
    """What "Gerar Plot" opens with the panel's "Tipo de gráfico" (spec 121), from
    ``available_figures``: with no choice (all of them) every figure that can open; with one, that
    figure alone. Also the ``(kind, reason)`` of those left out because they cannot open (a choice
    no longer among the figures is all of them)."""
    if choice is not None and any(kind == choice for kind, __ in figures):
        figures = [(kind, reason) for kind, reason in figures if kind == choice]
    return [kind for kind, reason in figures if not reason], [f for f in figures if f[1]]


MISSING_TEXT = {
    "bands": _("Sem a pasta de bandas"),
    "pdos": _("Sem a pasta de PDOS"),
    "thermo_pw": _("Sem a pasta do thermo_pw"),
    "bulk_scf": _("Sem o SCF do bulk"),
}


def skipped_message(skipped: list[tuple[str, str]]) -> str:
    """The status message for the figures that did not open: "Sem a pasta do thermo_pw: κ_L (Slack)
    e ZT total não foram gerados"."""
    from .. import module_for

    if not skipped:
        return ""
    reasons = "; ".join(dict.fromkeys(reason for __, reason in skipped))
    names = [module_for(kind).display_name for kind, __ in skipped]
    figures = (
        names[0]
        if len(names) == 1
        else _("{items} e {last}").format(items=", ".join(names[:-1]), last=names[-1])
    )
    text = ngettext(
        "{reason}: {figures} não foi gerado", "{reason}: {figures} não foram gerados", len(names)
    )
    return text.format(reason=reasons, figures=figures)
