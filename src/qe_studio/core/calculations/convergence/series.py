"""Which folder is a convergence test (spec 148 R1), by what its files hold.

``outputs/`` has at least two finished SCFs of the same system where only the cutoffs change, or only the
k-point mesh. The cutoffs come from the outputs; pw.x never prints the mesh, so it comes from the input of
the same name in ``inputs/``. These files are the test's alone: they never join the ``FolderListing`` the
other modules look at.

The job script moves a series run with other settings to ``previous_series_N/``. A pull deletes nothing, so
a folder on this computer keeps its old copy in ``outputs/``: an output identical to a moved one is left out.
"""

from __future__ import annotations

import filecmp
import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ... import cancel
from ...qe.pw_header import PwHeader, read_pw_header
from ...qe.pw_input import KPointsCard, read_input
from ...sniff import FileKind
from ..base import SniffFn
from ..neighbours import SERIES_INPUTS, SERIES_OUTPUTS
from .criterion import Mesh

Variable = Literal["ecutwfc", "kpoints"]
MOVED_SERIES = "previous_series_*"  # where the job script keeps them (``convergence.qsub.j2``)


@dataclass(frozen=True)
class Run:
    output: Path
    input: Path | None  # the one of the same name in ``inputs/``
    header: PwHeader
    kpoints: KPointsCard | None  # of the input
    finished: bool  # pw.x said JOB DONE

    @property
    def mesh(self) -> Mesh | None:
        """The mesh of the input's ``K_POINTS automatic``; None without one."""
        card = self.kpoints
        if card is None or card.mode != "automatic" or card.points.size != 3:
            return None
        n1, n2, n3 = (int(n) for n in card.points[0])
        shifts = [int(s) for s in card.weights]
        s1, s2, s3 = shifts if len(shifts) == 3 else (0, 0, 0)
        return (n1, n2, n3, s1, s2, s3)

    @property
    def system(self) -> tuple[object, ...]:
        """What the runs of a test share: the atoms, the cell, the electrons and the smearing."""
        header = self.header
        return (header.species, header.volume, header.electrons, header.smearing)


@dataclass(frozen=True)
class Series:
    variable: Variable
    runs: tuple[Run, ...]  # the unfinished ones too, by file name
    moved: tuple[str, ...] = ()  # the outputs left out: copies of an earlier series

    @property
    def outputs(self) -> list[Path]:
        return [run.output for run in self.runs]

    @property
    def inputs(self) -> list[Path]:
        return [run.input for run in self.runs if run.input is not None]


def read_series(folder: Path, sniff: SniffFn) -> Series | None:
    """The convergence test of ``folder``, None when it is not one. Reads the disk: worker only."""
    moved: list[str] = []
    runs = tuple(_runs(folder, sniff, moved))
    variable = _variable([run for run in runs if run.finished])
    return None if variable is None else Series(variable, runs, tuple(moved))


def _moved_aside(output: Path, kept: Sequence[Path]) -> bool:
    """Whether one of ``kept`` (the outputs of the earlier series) is a copy of ``output``."""
    for copy in kept:
        try:
            if copy.name == output.name and filecmp.cmp(copy, output, shallow=False):
                return True
        except OSError:
            continue
    return False


def _runs(folder: Path, sniff: SniffFn, moved: list[str]) -> Iterable[Run]:
    """The SCF outputs of ``outputs/``, hidden names included; the names of those of an earlier series
    go to ``moved`` instead."""
    try:
        with os.scandir(folder / SERIES_OUTPUTS) as entries:
            names = sorted(entry.name for entry in entries if entry.is_file())
    except OSError:
        return
    kept = tuple(folder.glob(f"{MOVED_SERIES}/{SERIES_OUTPUTS}/*"))
    for name in names:
        cancel.check()
        output = folder / SERIES_OUTPUTS / name
        if _moved_aside(output, kept):
            moved.append(name)
            continue
        found = sniff(output)
        if found.kind is not FileKind.PW_OUT:
            continue
        finished = found.job_done is True
        # A run cut before its first iteration does not say yet what it calculates.
        if found.calculation != "scf" and (finished or found.calculation is not None):
            continue
        if (header := read_pw_header(output)) is None:
            continue
        source = folder / SERIES_INPUTS / output.with_suffix(".in").name
        parsed = read_input(source)
        yield Run(
            output,
            source if parsed is not None else None,
            header,
            parsed.kpoints if parsed is not None else None,
            finished,
        )


def _variable(runs: Sequence[Run]) -> Variable | None:
    """What changes between the finished ``runs``: the cutoffs or the mesh; None when both do,
    neither does, or they are not the same system."""
    if len(runs) < 2 or not runs[0].header.species or len({run.system for run in runs}) > 1:
        return None
    cutoffs = {(run.header.ecutwfc, run.header.ecutrho) for run in runs}
    if any(ecutwfc is None for ecutwfc, _ecutrho in cutoffs):
        return None
    if len(cutoffs) == 1:
        meshes = {run.mesh for run in runs if run.mesh is not None}
        return "kpoints" if len(meshes) > 1 else None
    if len({ecutwfc for ecutwfc, _ecutrho in cutoffs}) == 1 or not _same_kpoints(runs):
        return None
    return "ecutwfc"


def _same_kpoints(runs: Sequence[Run]) -> bool:
    """Whether every run has the same k-points: by the inputs and, when one is missing, by how many the
    outputs say (the number alone is no proof of a change: pw.x drops the symmetries the FFT grid, and
    so the cutoff, does not fit)."""
    cards = {_card_key(run.kpoints) for run in runs if run.kpoints is not None}
    if len(cards) > 1:
        return False
    if all(run.kpoints is not None for run in runs):
        return True
    return len({run.header.n_kpoints for run in runs}) == 1


def _card_key(card: KPointsCard) -> tuple[object, ...]:
    shifts = card.weights if card.weights.any() else card.weights[:0]  # no shifts = 0 0 0
    return (card.mode, card.points.tobytes(), shifts.tobytes())
