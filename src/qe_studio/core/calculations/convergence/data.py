"""The points of a convergence test: one per converged SCF, in the order of the X axis (spec 148 R2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from ....i18n import _
from ... import cancel
from ...qe.scf import read_scf
from ..base import DetectionResult, LoadError, SniffFn
from .criterion import Mesh, mesh_labels, mesh_order, steps
from .series import Run, Variable, read_series


@dataclass(frozen=True)
class Point:
    output: Path
    energy: float  # Ry
    ecutwfc: float  # Ry
    mesh: Mesh | None = None  # None in a test of the cutoff


@dataclass
class ConvergenceDataset:
    folder: Path
    variable: Variable
    points: list[Point]
    warnings: list[str] = field(default_factory=list)

    @property
    def by_mesh(self) -> bool:
        return self.variable == "kpoints"

    @cached_property
    def energies(self) -> list[float]:
        return [point.energy for point in self.points]

    @cached_property
    def deltas(self) -> list[float]:
        """The step of the energy that leads to each point, from the second one on (Ry, signed)."""
        return steps(self.energies)

    @cached_property
    def positions(self) -> list[float]:
        """Where each point is on the X axis: its cutoff, or the number of its mesh in the order."""
        if self.by_mesh:
            return [float(i) for i in range(len(self.points))]
        return [point.ecutwfc for point in self.points]

    @cached_property
    def labels(self) -> list[str]:
        """What names each point: ``90 Ry`` or ``6 4 3``."""
        if self.by_mesh:
            return mesh_labels(point.mesh for point in self.points if point.mesh is not None)
        return [f"{point.ecutwfc:.10g} Ry" for point in self.points]


def load_convergence(result: DetectionResult, sniff: SniffFn) -> ConvergenceDataset:
    """The test of the result's folder, listed again: a job still running adds outputs the result does
    not have."""
    series = read_series(result.folder, sniff)
    if series is None:
        raise LoadError(_("A pasta não tem mais um teste de convergência."))
    points, warnings = [], list(result.warnings)
    earlier = _("saída de uma série anterior, guardada em previous_series_N/; ponto ignorado")
    warnings += [f"{name}: {earlier}" for name in series.moved]
    for run in series.runs:
        cancel.check()
        point, warning = _point(run, series.variable)
        if point is not None:
            points.append(point)
        else:
            warnings.append(f"{run.output.name}: {warning}")
    if not points:
        raise LoadError(_("Nenhum SCF do teste de convergência convergiu."))
    if series.variable == "kpoints":
        points.sort(key=lambda p: mesh_order(p.mesh) if p.mesh is not None else ())
    else:
        points.sort(key=lambda p: p.ecutwfc)
    return ConvergenceDataset(result.folder, series.variable, points, list(dict.fromkeys(warnings)))


def _point(run: Run, variable: Variable) -> tuple[Point | None, str]:
    """The point of ``run``, or None and why it is left out."""
    unfinished = _("SCF não terminou ou não convergiu; ponto ignorado")
    if not run.finished:
        return None, unfinished
    try:
        scf = read_scf(run.output)
    except OSError as exc:
        return None, f"{exc.strerror or exc}"
    ecutwfc, energy = run.header.ecutwfc, scf.final_energy_ry
    if scf.status != "converged" or energy is None or ecutwfc is None:
        return None, unfinished
    if variable == "ecutwfc":
        return Point(run.output, energy, ecutwfc), ""
    if run.mesh is None:
        return None, _("sem K_POINTS automatic no input de mesmo nome em inputs/; ponto ignorado")
    return Point(run.output, energy, ecutwfc, run.mesh), ""
