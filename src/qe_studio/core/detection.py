"""Calculation type detection for a simulation folder (PRD §3)."""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from ..i18n import _
from .calculations import (
    REGISTRY,
    CalculationModule,
    DetectionResult,
    FolderListing,
    describe_plottable,
    module_for,
)
from .calculations.bands_dos import bands_dos_pair, ordered_pair, pair_result
from .calculations.base import LoadError, Method, SniffFn
from .plotting.grid import PlotRef
from .plotting.plot_file import read_plot_file
from .project.folder_memory import FolderMemory
from .sniff import FileSniff
from .sniff import sniff as default_sniff

if TYPE_CHECKING:
    from .qe.wannier90.sources import Sources


def sniff_once(sniff: SniffFn) -> SniffFn:
    """``sniff`` memoized for one detection: each file is sniffed (one ``stat`` and a cache lock,
    at best) once, whichever modules and hooks ask, neighbour folders included (spec 14 R3)."""
    seen: dict[Path, FileSniff] = {}

    def memoized(path: Path) -> FileSniff:
        if (found := seen.get(path)) is None:
            found = seen[path] = sniff(path)
        return found

    return memoized


def _sniffs_of(listing: FolderListing, sniff: SniffFn) -> dict[Path, FileSniff]:
    return {path: sniff(path) for path in listing.files}


def detect_folder(
    folder: Path,
    sniff: SniffFn = default_sniff,
    memory: FolderMemory | None = None,
    modules: Iterable[CalculationModule] = REGISTRY,
) -> list[DetectionResult]:
    """Detected calculation types in ``folder``: primary kinds first, else one fallback tag."""
    folder = Path(folder)
    listing = FolderListing.scan(folder)
    sniff = sniff_once(sniff)
    sniffs = _sniffs_of(listing, sniff)
    stored = memory.mappings(folder) if memory else {}
    modules = list(modules)
    results = []
    for module in modules:
        forced = stored.get(module.kind)
        if module.fallback and not forced:
            continue
        result = module.match(listing, sniffs, sniff, forced)
        # A remembered mapping puts a fallback kind among the primary ones, while its files exist.
        if result is not None and (not module.fallback or Method.MANUAL in result.methods.values()):
            results.append(result)
    if not results:
        for module in modules:
            if module.fallback and (result := module.match(listing, sniffs, sniff)) is not None:
                results.append(result)
                break
    return results


def manual_result(
    module: CalculationModule,
    folder: Path,
    mapping: dict[str, list[Path]],
    sniff: SniffFn = default_sniff,
) -> DetectionResult:
    """Result built from a user mapping (manual mapping dialog, PRD §3.2)."""
    listing = FolderListing.scan(folder)
    sniff = sniff_once(sniff)
    result = module.match(listing, _sniffs_of(listing, sniff), sniff, forced=mapping)
    if result is None:  # a mapping empty or with files gone, and no anchor file
        missing = [r.id for r in module.roles if r.required]
        result = DetectionResult(module, Path(folder), missing=missing)
    return result


@dataclass(frozen=True)
class ManualTarget:
    """A manual mapping (PRD §3.2), matched in the load worker: that sniffs the chosen files,
    which can be big or on a network disk."""

    module: CalculationModule
    folder: Path
    mapping: dict[str, list[Path]]
    sniff: SniffFn

    @property
    def kind(self) -> str:
        return self.module.kind

    @property
    def plot_target(self) -> Path:
        return self.module.plot_target(self.folder, self.mapping)

    @property
    def plot_id(self) -> str:
        return str(self.plot_target)

    def build(self) -> DetectionResult:
        return manual_result(self.module, self.folder, self.mapping, self.sniff)


PAIR_KIND = "bands_dos"


@dataclass(frozen=True)
class PairTarget:
    """Bands + DOS of two folders (spec 22), detected and paired in the load worker: the folders
    may have changed (or gone) since the menu that offered the pair."""

    bands: Path
    dos: Path
    sniff: SniffFn
    memory: FolderMemory | None = None

    @property
    def module(self) -> CalculationModule:
        return module_for(PAIR_KIND)

    @property
    def kind(self) -> str:
        return PAIR_KIND

    @property
    def plot_target(self) -> Path:
        return self.bands

    @property
    def plot_id(self) -> str:
        return f"{self.bands}|{self.dos}"

    def build(self) -> DetectionResult:
        """The combined result; ``LoadError`` (for the user) when a folder is gone or the two no
        longer make a pair."""
        for folder, message in (
            (self.bands, _("Pasta das bandas não encontrada: {folder}")),
            (self.dos, _("Pasta da DOS não encontrada: {folder}")),
        ):
            if not folder.is_dir():
                raise LoadError(message.format(folder=folder))
        sniff = sniff_once(self.sniff)
        pair = ordered_pair(
            detect_folder(self.bands, sniff, self.memory),
            detect_folder(self.dos, sniff, self.memory),
        )
        if pair is None:
            raise LoadError(
                _("{name} e {name_2} não formam um par de bandas e DOS completos.").format(
                    name=self.bands.name, name_2=self.dos.name
                )
            )
        return pair_result(pair, self.module)

    @classmethod
    def from_plot_file(
        cls, bands: Path, sniff: SniffFn, memory: FolderMemory | None = None
    ) -> PairTarget | None:
        """The pair saved in ``bands/plots/bands_dos.plot`` (its ``dos_folder``), to reopen the
        figure from the bands folder alone; None without one. Reads a file: worker only."""
        values, _warnings = read_plot_file(bands, PAIR_KIND)
        partner = (values or {}).get("dos_folder")
        if not isinstance(partner, str) or not partner:
            return None
        return cls(bands, Path(os.path.normpath(bands / partner)), sniff, memory)

    @classmethod
    def from_selection(
        cls, paths: Sequence[Path], sniff: SniffFn, memory: FolderMemory | None = None
    ) -> PairTarget | None:
        """The pair two selected folders make, in either order (what the grid menu's "Bandas com
        DOS" offers, here for "Gerar Plot"); None for any other selection: not two folders, or two
        that make no pair. Detects both folders: worker only."""
        if len(paths) != 2 or not all(path.is_dir() for path in paths):
            return None
        once = sniff_once(sniff)
        found = bands_dos_pair(*(detect_folder(path, once, memory) for path in paths))
        return None if found is None else cls(found.bands.folder, found.dos.folder, sniff, memory)


@dataclass(frozen=True)
class FolderTarget:
    """The plot of one kind in a folder, detected again in the load worker: a grid cell whose tab
    is closed (spec 23). The folder may be gone or no longer hold that kind."""

    folder: Path
    kind: str
    sniff: SniffFn
    memory: FolderMemory | None = None

    @property
    def module(self) -> CalculationModule:
        return module_for(self.kind)

    @property
    def plot_target(self) -> Path:
        return self.folder

    @property
    def plot_id(self) -> str:
        return str(self.folder)

    def build(self) -> DetectionResult:
        if not self.folder.is_dir():
            raise LoadError(_("Pasta não encontrada: {folder}").format(folder=self.folder))
        results = detect_folder(self.folder, self.sniff, self.memory)
        found = next((r for r in results if r.kind == self.kind and r.plottable), None)
        if found is None and (figure := figure_result(results, self.kind)) is not None:
            return with_sources(figure, None, self.memory)  # a figure of a Wannier90 run (spec 114)
        if found is None:
            name = self.module.display_name.lower()
            raise LoadError(
                _("Nenhum cálculo de {name} completo em {name_2}.").format(
                    name=name, name_2=self.folder.name
                )
            )
        return found


def figure_result(results: Iterable[DetectionResult], kind: str) -> DetectionResult | None:
    """The result of the figure ``kind`` made from a detected result whose module lists it in
    ``figures`` (spec 114): the same files and methods, no detection of its own; None without one."""
    parent = next((r for r in results if kind in r.module.figures and r.complete), None)
    if parent is None:
        return None
    return replace(
        parent,
        module=module_for(kind),
        files={role: list(paths) for role, paths in parent.files.items()},
        methods=dict(parent.methods),
        missing=list(parent.missing),
        warnings=list(parent.warnings),
    )


def with_sources(
    result: DetectionResult, sources: Sources | None, memory: FolderMemory | None
) -> DetectionResult:
    """``result`` with the other folders its plot reads: ``sources`` as given, or (None) resolved
    now from the user's choices and ``fingerprint.md``. Their warnings join the result's. Reads the
    disk: worker only."""
    if sources is None:
        from .calculations.wannier90.figure_sources import resolve_sources

        sources = resolve_sources(result.folder, memory).sources
    result.sources = sources.mapping()
    result.warnings = list(dict.fromkeys([*result.warnings, *sources.warnings]))
    return result


@dataclass(frozen=True)
class FigureTarget:
    """One figure of a result with ``figures`` (a Wannier90 run, spec 114), detected again in the
    load worker with the sources "Gerar gráfico" resolved (None: resolved there)."""

    folder: Path
    kind: str
    sources: Sources | None
    sniff: SniffFn
    memory: FolderMemory | None = None

    @property
    def module(self) -> CalculationModule:
        return module_for(self.kind)

    @property
    def plot_target(self) -> Path:
        return self.folder

    @property
    def plot_id(self) -> str:
        return str(self.folder)

    def build(self) -> DetectionResult:
        if not self.folder.is_dir():
            raise LoadError(_("Pasta não encontrada: {folder}").format(folder=self.folder))
        found = figure_result(detect_folder(self.folder, self.sniff, self.memory), self.kind)
        if found is None:
            raise LoadError(
                _("Nenhum cálculo de {name} completo em {name_2}.").format(
                    name=self.module.display_name.lower(), name_2=self.folder.name
                )
            )
        return with_sources(found, self.sources, self.memory)


def ref_target(
    ref: PlotRef, sniff: SniffFn, memory: FolderMemory | None = None
) -> ManualTarget | PairTarget | FolderTarget:
    """How to plot a grid cell's ``ref`` again: a figure of two folders, the output file of a
    single-file module, or a folder's detection. Stats the path (worker): a missing output file
    raises ``LoadError`` here, a missing folder in ``build``."""
    module = module_for(ref.kind)
    if ref.partner is not None:
        return PairTarget(ref.path, ref.partner, sniff, memory)
    if module.single_file_role is not None and not ref.path.is_dir():
        if not ref.path.is_file():
            raise LoadError(_("Arquivo não encontrado: {path}").format(path=ref.path))
        return ManualTarget(module, ref.path.parent, {module.single_file_role: [ref.path]}, sniff)
    return FolderTarget(ref.path, ref.kind, sniff, memory)


@dataclass(frozen=True)
class Chosen:
    """One complete plottable result: plot it."""

    result: DetectionResult


@dataclass(frozen=True)
class Ambiguous:
    """Several complete plottable kinds in one folder (e.g. BANDS + PDOS): the user picks one."""

    results: list[DetectionResult]


@dataclass(frozen=True)
class NeedsMapping:
    """Nothing complete to plot: the user maps the files (``message`` says why, or is empty)."""

    message: str


def plot_choice(results: list[DetectionResult]) -> Chosen | Ambiguous | NeedsMapping:
    """What "Gerar gráfico" does with a folder's detection results (PRD §3.2)."""
    complete = [r for r in results if r.module.plottable and r.complete]
    if len(complete) > 1:
        return Ambiguous(complete)
    if complete:
        return Chosen(complete[0])
    return NeedsMapping(mapping_message(results))


def mapping_message(results: list[DetectionResult]) -> str:
    """Why the manual mapping dialog opens, for the user ("" when a plottable kind was found but
    is incomplete: the dialog shows what is missing)."""
    detected = [r.badge for r in results if not r.module.plottable]
    if detected and not any(r.module.plottable for r in results):
        return _(
            "Esta pasta foi identificada como {join}, que não tem gráfico próprio. Para plotar {describe_plottable}, indique os arquivos."
        ).format(join=", ".join(detected), describe_plottable=describe_plottable())
    if not results:
        return _(
            "Nenhum cálculo reconhecido nesta pasta (nomes e conteúdo). "
            "Indique o tipo de cálculo e os arquivos manualmente."
        )
    return ""


def plottable_modules(
    modules: Iterable[CalculationModule] = REGISTRY,
) -> list[CalculationModule]:
    """The kinds the manual mapping dialog offers (not the figures made from several folders)."""
    return [m for m in modules if m.plottable and m.selectable]
