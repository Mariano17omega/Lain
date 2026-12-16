"""``pdflatex`` (spec 146 R2, R6): where it is, and ``main.tex`` compiled until its table of contents
settles. It runs without a shell of its own (``-no-shell-escape``) and stops at the first error. For
workers.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from ....i18n import _
from ... import cancel
from ...sync.command import run_command

PROGRAM = "pdflatex"
MAX_RUNS = 4  # titles, table of contents, references, and one to spare
TIMEOUT_S = 300.0
_AUXILIARY = (".aux", ".toc", ".out")  # what a run reads from the one before
_ERROR = re.compile(r"^(?:(?P<file>\S[^:\n]*):(?P<line>\d+): |! )(?P<text>.+)$", re.M)


@dataclass(frozen=True)
class LatexError:
    text: str  # the first error, one line
    line: int | None = None  # of the ``.tex`` file, when it is known
    ran: bool = True  # False: it could not run, or ran out of time


def find_latex() -> Path | None:
    """``pdflatex`` on the PATH or where TinyTeX and TeX Live put it: an app opened from the desktop's
    menu does not always have the PATH of the terminal."""
    if (found := shutil.which(PROGRAM)) is not None:
        return Path(found)
    name = f"{PROGRAM}.exe" if sys.platform == "win32" else PROGRAM
    for folder, pattern in _places():
        for candidate in sorted(folder.glob(f"{pattern}{name}"), reverse=True):  # the newest year
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return candidate
    return None


def _places() -> list[tuple[Path, str]]:
    """(folder, what is between it and the program): one folder per architecture, and per year."""
    home = Path.home()
    if sys.platform == "darwin":
        return [(home / "Library/TinyTeX/bin", "*/"), (Path("/Library/TeX/texbin"), "")]
    if sys.platform == "win32":
        return [(Path(os.environ.get("APPDATA", home)) / "TinyTeX/bin", "*/")]
    return [(home / ".TinyTeX/bin", "*/"), (Path("/usr/local/texlive"), "*/bin/*/")]


def compile_pdf(program: Path, folder: Path, name: str = "main") -> LatexError | None:
    """``<name>.pdf`` from ``<name>.tex`` in ``folder``; the first error when there is one.

    Raises ``cancel.Cancelled`` when the task is cancelled, after the program is gone."""
    command = [
        str(program),
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-file-line-error",
        "-no-shell-escape",
        f"{name}.tex",
    ]
    # One message per line in the log, whatever its length: the error is read from there.
    env = {**os.environ, "max_print_line": "1000", "openin_any": "p", "openout_any": "p"}
    before: dict[str, bytes] = {}
    for _run in range(MAX_RUNS):
        cancel.check()
        try:
            result = run_command(command, env, TIMEOUT_S, cwd=folder)
        except OSError as exc:
            return LatexError(str(exc), ran=False)
        if result.timed_out:
            text = _("O pdflatex passou de {n} s").format(n=f"{TIMEOUT_S:g}")
            return LatexError(text, ran=False)
        if result.code != 0:
            return first_error(result.stdout, f"{name}.tex")
        after = _auxiliary(folder, name)
        if after == before:
            break
        before = after
    return None if (folder / f"{name}.pdf").is_file() else LatexError(_("O PDF não foi criado"))


def first_error(output: str, source: str = "main.tex") -> LatexError:
    """The first error of what ``pdflatex`` printed, with its line when it is one of ``source``."""
    found = _ERROR.search(output)
    if found is None:
        last = [line for line in output.splitlines() if line.strip()]
        return LatexError(last[-1].strip() if last else _("O pdflatex parou sem dizer por quê"))
    inside = found["line"] and Path(found["file"]).name == source
    line = int(found["line"]) if inside else None
    return LatexError(found["text"].strip(), line)


def _auxiliary(folder: Path, name: str) -> dict[str, bytes]:
    paths = (folder / f"{name}{suffix}" for suffix in _AUXILIARY)
    return {path.suffix: path.read_bytes() for path in paths if path.is_file()}
