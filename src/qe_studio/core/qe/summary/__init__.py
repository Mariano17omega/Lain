"""Summary of a QE output file (spec 12): state, time, parallelization, system, results, messages.

``summarize(path)`` streams the file once, whatever its size. ``pw.x`` outputs also go through
``parse_relax`` in that same pass (relax and vc-relax outputs can be hundreds of MB), and the Fermi /
HOMO-LUMO values come from the ``PwOutput`` the sniff cache already holds. A thermo_pw output goes
through ``ThermoReader`` in the same pass, and the Debye file beside it is read too (spec 110).

``parse_scf`` (spec 9) is not used: it describes the first SCF cycle only, and a relax output needs
the last one.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Iterator
from pathlib import Path

from ... import cancel
from ...sniff import FileKind, sniff
from ..lowdin import LowdinReader
from ..pw_output import PwOutput
from ..relax import parse_relax
from ..thermo_pw import THERMAL_FILE, DebyeThermal, ThermoReader, read_debye_thermal
from .build import PROJWFC_PROGRAM, RELAX_CALCULATIONS, THERMO_PROGRAM, build_summary
from .mesh import k_mesh_of
from .model import Level, OutputSummary, SummaryIssue, SummaryRow, SummarySection
from .scan import Scanner
from .text import to_text

__all__ = [
    "Level",
    "OutputSummary",
    "SummaryIssue",
    "SummaryRow",
    "SummarySection",
    "summarize",
    "summarize_lines",
    "to_text",
]

log = logging.getLogger(__name__)


def _observe(
    lines: Iterable[str], scanner: Scanner, lowdin: LowdinReader, thermo: ThermoReader
) -> Iterator[str]:
    """Pass the lines through, letting the scanner see each one (so a second parser can share
    the read). The Löwdin reader only sees those after a ``Program PROJWFC`` banner, and the
    thermo_pw one those from a ``Program THERMO_PW`` banner on: the outputs of other programs (a
    relax of hundreds of MB) do not pay for their searches."""
    projwfc = thermo_pw = False
    for number, line in enumerate(lines, 1):
        if number % cancel.CHECK_EVERY_LINES == 0:
            cancel.check()
        scanner.feed(number, line)
        if projwfc:
            lowdin.feed(line, number)
        elif thermo_pw:
            thermo.feed(line, number)
        elif PROJWFC_PROGRAM in line:
            projwfc = scanner.facts.program == PROJWFC_PROGRAM
        elif THERMO_PROGRAM in line and scanner.facts.program == THERMO_PROGRAM:
            thermo_pw = True
            thermo.feed(line, number)  # the banner has the version
        yield line


def summarize_lines(lines: Iterable[str], pw: PwOutput | None = None) -> OutputSummary:
    """``pw``: the parsed pw.x output when known; without it there are no Fermi / HOMO-LUMO values,
    no calculation type and no relax steps. Lines only: no "Malha k" nor thermal rows (they come
    from other files)."""
    return _summarize(lines, pw, None, None)


def _summarize(
    lines: Iterable[str], pw: PwOutput | None, mesh: str | None, thermal: DebyeThermal | None
) -> OutputSummary:
    scanner, lowdin, thermo = Scanner(), LowdinReader(), ThermoReader()
    stream = _observe(lines, scanner, lowdin, thermo)
    relax = None
    if pw is not None and pw.calculation in RELAX_CALCULATIONS:
        relax = parse_relax(stream)
    else:
        for _ in stream:
            pass
    return build_summary(
        scanner.finish(), pw, relax, mesh, lowdin.finish(), thermo.finish(), thermal
    )


def _thermal_beside(output: Path) -> DebyeThermal | None:
    """The Debye table thermo_pw wrote beside ``output``; None without one that can be read."""
    path = output.parent / THERMAL_FILE
    try:
        return read_debye_thermal(path)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        log.warning("file: cannot read the thermal table %s: %s", path, exc)
        return None


def summarize(path: Path) -> OutputSummary:
    """Raises ``OSError`` when the file cannot be read. The input of the same name next to it, if
    any, gives the k-point mesh (spec 33 R1)."""
    info = sniff(path)
    mesh = k_mesh_of(path)
    thermal = _thermal_beside(Path(path)) if info.kind is FileKind.THERMO_OUT else None
    with open(path, encoding="utf-8", errors="replace") as handle:
        return _summarize(handle, info.pw, mesh, thermal)
