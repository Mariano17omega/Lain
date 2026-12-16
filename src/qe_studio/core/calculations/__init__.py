"""Registry of calculation modules. Add new calculation types here (NFR §7)."""

from typing import Any

from ...i18n import join_or
from ..sniff import FileSniff
from .bands import BandsModule
from .bands_dos import BandsDosModule
from .base import CalculationModule, DetectionResult, FileRole, FolderListing, Method
from .convergence import ConvergenceModule
from .grid import GridModule
from .info import CalcModule, ThermoPwModule, Wannier90Module
from .load_cache import CLOSE_DROP_MIN_BYTES, drop_cached
from .pdos import PdosModule
from .relax import RelaxModule
from .scf import ScfModule
from .wannier90.module import FIGURES as WANNIER90_FIGURES

REGISTRY: tuple[CalculationModule[Any, Any], ...] = (
    BandsModule(),
    PdosModule(),
    RelaxModule(),
    ConvergenceModule(),
    ScfModule(),
    ThermoPwModule(),
    Wannier90Module(),
    CalcModule(),
    BandsDosModule(),  # never detected: made from two folders (spec 22)
    GridModule(),  # never detected: made from open plots (spec 23)
    *WANNIER90_FIGURES,  # never detected: the figures of a Wannier90 run (spec 114)
)


def module_for(kind: str) -> CalculationModule[Any, Any]:
    return next(m for m in REGISTRY if m.kind == kind)


def figure_parent(kind: str) -> CalculationModule[Any, Any] | None:
    """The module whose ``figures`` lists ``kind`` (spec 114), or None."""
    return next((m for m in REGISTRY if kind in m.figures), None)


def source_label(key: str) -> str:
    """What the plot panel calls a source of ``DetectionResult.sources`` (spec 114 R3.5)."""
    from ..qe.wannier90.sources import SOURCE_LABELS

    return SOURCE_LABELS.get(key, key)


def module_for_file(
    sniff: FileSniff | None, modules: tuple[CalculationModule[Any, Any], ...] = REGISTRY
) -> CalculationModule[Any, Any] | None:
    """The plottable module that can plot this one file alone (its ``single_file_role``), if any."""
    if sniff is None:
        return None
    return next(
        (
            m
            for m in modules
            if m.plottable and m.single_file_role and m.role(m.single_file_role).accepts(sniff)
        ),
        None,
    )


def describe_plottable(modules: tuple[CalculationModule[Any, Any], ...] = REGISTRY) -> str:
    """Names of the calculations one can map by hand, for a sentence: "a, b ou c" (lowercase)."""
    names = [m.display_name.lower() for m in modules if m.plottable and m.selectable]
    return join_or(names)


__all__ = [
    "CLOSE_DROP_MIN_BYTES",
    "REGISTRY",
    "CalculationModule",
    "DetectionResult",
    "FileRole",
    "FolderListing",
    "Method",
    "describe_plottable",
    "drop_cached",
    "figure_parent",
    "module_for",
    "module_for_file",
    "source_label",
]
