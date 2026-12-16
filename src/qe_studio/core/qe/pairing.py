"""Which input belongs to a pw.x output: the one with the same name (``X.out`` → ``X.in``).

Shared by "Gerar SCF convergido" (``scf_from_relax.pair_input``) and the relax module's
``finalize`` (spec 35 R2), so both read a folder with several runs the same way.

``without_unrun_copies`` is the other side of it (spec 144 R1): the input a conversion wrote beside its
source belongs to no output until it is run.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

from ..sniff import looks_like_input

# What "Converter unidades do input…" and "Converter ibrav = 0…" add to the name of the source:
# ``scf.in`` → ``scf-units.in``, ``scf-units_2.in`` (``calc_create/convert``).
UNITS_COPY, IBRAV_COPY = "units", "ibrav"
_COPY = re.compile(rf"(?P<stem>.+)-(?:{UNITS_COPY}|{IBRAV_COPY})(?:_\d+)?")


def same_name_input(output: Path) -> Path | None:
    """``output`` with the suffix ``.in``, when that file exists and is a QE input (head only)."""
    same = output.with_suffix(".in")
    if same != output and same.is_file() and looks_like_input(same):
        return same
    return None


def without_unrun_copies(paths: Iterable[Path]) -> list[Path]:
    """``paths`` without the converted inputs nobody ran: ``X-units.in`` with its ``X.in`` in ``paths``
    and no ``X-units.out``. They are the newest inputs of the folder and say nothing about its
    outputs; one that was run, or whose source is gone, is an input like any other."""
    paths = list(paths)
    known = set(paths)

    def unrun(path: Path) -> bool:
        match = _COPY.fullmatch(path.stem)
        return (
            match is not None
            and path.with_name(match["stem"] + path.suffix) in known
            and path.with_suffix(".out") not in known
        )

    return [path for path in paths if not unrun(path)]
