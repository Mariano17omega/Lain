"""``fingerprint.md``: where a new calculation came from (spec 80).

Written next to the inputs when step 1's "Gerar fingerprint.md" is on: a title and a two-column table
with the type, the folder, the time, the Lain version and one row per SCF or folder the calculation
was made from. A path inside the project's ``local_root`` is shown relative to it, any other one
absolute. The text is in the interface's language, like ``geracao.md``. Qt-free; ``shown_path``
resolves links, so the writer (a worker) calls it with the disk, and the "Arquivos" preview without, on
the paths ``real_paths`` resolved in a worker: both write the same text.

A field with a ``source_key`` (spec 112: the Wannier90 folders) writes it after the label, in code
(``| Pasta do cálculo de bandas (`bands`) | `proj/5_bands` |``): the label is translated, the key is
not, so ``read_sources`` finds the paths again in a file written in any language.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from ... import __version__
from ...i18n import _
from ..files.paths import real_path
from .folders import FolderInfo
from .scf_info import ScfInfo
from .types.base import DEFAULT_MODE, CalcType, FormField, Mode, shown_fields

__all__ = [
    "FINGERPRINT_NAME",
    "Source",
    "fingerprint_text",
    "read_sources",
    "real_paths",
    "shown_path",
    "sources",
]

FINGERPRINT_NAME = "fingerprint.md"
TITLE = _("# Fingerprint do cálculo")
_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
# The kinds of field that list what they read.
_READ: dict[str, type[ScfInfo] | type[FolderInfo]] = {"scf_file": ScfInfo, "folder": FolderInfo}


@dataclass(frozen=True)
class Source:
    """One SCF or folder the calculation came from: what it is for (step 1's label, a field's label),
    where, and the key a reader finds it by (the field's ``source_key``; "": none)."""

    label: str
    path: Path
    key: str = ""


def sources(
    calc_type: CalcType,
    scf: ScfInfo,
    fields: Sequence[FormField],
    values: Mapping[str, Any],
    scfs: Sequence[ScfInfo] = (),
    mode: Mode = DEFAULT_MODE,
) -> list[Source]:
    """The SCFs and folders of the calculation, in the order the window shows them. A ``multi_scf``
    type lists its ``scfs`` ("SCF 1", "SCF 2"…) and nothing else; any other, the base SCF (with step
    1's label for it) and every SCF or folder a field picked (the molecule, the "outro SCF", the
    bands folder) that the plan reads: a field the ``mode`` or a ``shown_when`` hides is left out,
    whatever it still holds. An SCF without a path is left out."""
    if calc_type.multi_scf:
        return [
            Source(_("SCF {n}").format(n=n), info.path)
            for n, info in enumerate(scfs, 1)
            if info.path is not None
        ]
    found = [Source(calc_type.scf_label, scf.path)] if scf.path is not None else []
    for form_field in shown_fields(fields, mode, values):
        value = values.get(form_field.id)
        read = _READ.get(form_field.kind)
        path = value.path if read is not None and isinstance(value, read) else None
        if path is not None:
            found.append(Source(form_field.label, path, form_field.source_key))
    return found


def shown_path(path: Path, root: Path, resolve: bool = True) -> str:
    """``proj/0_Relax/scf.in`` when ``path`` is inside ``root``, else its absolute path (``/`` as
    the separator in the relative one). ``resolve=False`` only normalizes the text, no disk: for the
    GUI thread, on paths ``real_paths`` already followed the links of."""
    if resolve:
        full, base = real_path(path), real_path(root)
    else:
        full, base = Path(os.path.abspath(path)), Path(os.path.abspath(root))
    if full.is_relative_to(base):
        return full.relative_to(base).as_posix()
    return str(full)


def real_paths(paths: Iterable[Path]) -> dict[Path, Path]:
    """Each of ``paths`` with its links followed, as ``shown_path`` resolves it, keyed by the path
    as given. Touches the disk: a worker."""
    return {path: real_path(path) for path in paths}


def _cell(text: str) -> str:
    """Plain text in a table cell: a ``|`` would end the cell."""
    return text.replace("|", "\\|")


def _code(text: str) -> str:
    """``text`` as inline code that survives a ``|`` (a table cell) and a backtick in it."""
    text = _cell(text)
    fence = "``" if "`" in text else "`"
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def _labelled(source: Source) -> str:
    """The row's label, with the key in code after it when there is one."""
    return f"{_cell(source.label)} ({_code(source.key)})" if source.key else _cell(source.label)


def fingerprint_text(
    calc_type: CalcType,
    folder_name: str,
    found: Sequence[Source],
    root: Path,
    created: datetime,
    *,
    resolve: bool = True,
) -> str:
    """The Markdown of ``fingerprint.md``; ``created`` is local time."""
    rows = [
        (_("Tipo de cálculo"), f"{calc_type.label} ({_code(calc_type.id)})"),
        (_("Pasta"), _code(folder_name)),
        (_("Criado em"), created.strftime(_TIME_FORMAT)),
        (_("Lain"), __version__),
        *((_labelled(source), _code(shown_path(source.path, root, resolve))) for source in found),
    ]
    # Outside the f-string: Python 3.11 does not tokenize inside one, so xgettext would miss them.
    field, value = _("Campo"), _("Valor")
    table = [f"| {field} | {value} |", "|---|---|"]
    table += [f"| {label} | {value} |" for label, value in rows]
    return "\n".join([TITLE, "", *table]) + "\n"


# A row whose label ends with a key in code, then a path in code: ``| … (`bands`) | `proj/b` |``. The
# path's fence is one or two backticks (``_code``), padded by a space when the path starts or ends with
# one; a ``|`` inside it is escaped.
_KEYED_ROW = re.compile(
    r"^\|.*\(`(?P<key>[A-Za-z0-9_]+)`\)\s*\|\s*(?P<fence>``?)(?P<path>.+?)(?P=fence)\s*\|\s*$"
)


def read_sources(text: str) -> dict[str, str]:
    """The paths of the keyed rows of a ``fingerprint.md`` (key → path as written: one relative to the
    project's root stays relative), in any language; ``{}`` for a file without them."""
    found: dict[str, str] = {}
    for line in text.splitlines():
        match = _KEYED_ROW.match(line.strip())
        if match is None:
            continue
        path = match.group("path")
        if match.group("fence") == "``" and path.startswith(" ") and path.endswith(" "):
            path = path[1:-1]
        found.setdefault(match.group("key"), path.replace("\\|", "|"))
    return found
