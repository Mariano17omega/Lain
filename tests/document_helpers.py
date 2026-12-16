"""A project to export (spec 146): the folders of the spec's example, a Wannier90 run with its surface,
notes, and the job run directly, without the window."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from qe_studio.core.calculations.base import Stores
from qe_studio.core.config import AppConfig
from qe_studio.core.plotting.document.drawing import Services
from qe_studio.core.plotting.document.export import Outcome, Request, export_project
from qe_studio.core.plotting.document.latex import LatexError, compile_pdf, find_latex
from qe_studio.core.plotting.document.outline import FigureItem, FigureKey, FolderNode, read_project
from qe_studio.core.plotting.document.selection import Selection
from qe_studio.core.plotting.document.tex import Document
from qe_studio.core.plotting.thumbs import FigureState
from qe_studio.core.project.compounds import CompoundStore
from qe_studio.core.project.folder_memory import FolderMemory
from qe_studio.core.sniff import SniffCache

from conftest import FIXTURES
from wannier_helpers import FINGERPRINT, FOLDERS

if TYPE_CHECKING:
    from collections.abc import Callable

needs_latex = pytest.mark.skipif(find_latex() is None, reason="no pdflatex on this machine")

# One thing per line, and one that starts with a bracket: LaTeX reads it as an argument of ``\\``.
NOTE = """# Superfície (001)
Funcional: PBE + D3
[O 2s] fica fora da janela
Corte de 60 Ry e malha de 6×6×1

| Átomo | Carga |
|-------|------:|
| Al    | 1.52  |
| O     | -0.98 |

- distância Al–O de 1.91 Å
- ângulo de 120°

```
ecutwfc = 60_0
```

O gap é $E_g = E_c - E_v$ e
$$\\sigma = \\frac{n e^2 \\tau}{m^*}$$
![a célula](celula.png)
"""
BROKEN_NOTE = "Custo de 50% & mais\nerro: $\\frac{a$\nlê: $\\input{/etc/passwd}$\n"


def ilite_project(root: Path) -> Path:
    """``root/ilita``: Bulk/{1_bands, 2_PDOS}, Surfaces/001/O1/1_bands, Surfaces/001/O2/2_relax."""
    project = root / "ilita"
    project.mkdir(parents=True)
    _place("qe71_ilite_bulk_bands", project / "Bulk/1_bands")
    _place("qe71_ilite_pdos", project / "Bulk/2_PDOS")
    _place("al_bands", project / "Surfaces/001/O1/1_bands")
    _place("si_relax", project / "Surfaces/001/O2/2_relax")
    return project


def add_notes(project: Path) -> None:
    from PIL import Image

    surface = project / "Surfaces/001"
    (surface / "notes.md").write_text(NOTE, encoding="utf-8")
    Image.new("RGB", (300, 200), "#2563eb").save(surface / "celula.png")
    (project / "Bulk/notes.md").write_text(BROKEN_NOTE, encoding="utf-8")


def add_wannier(project: Path) -> Path:
    """The Wannier90 run of the slab, with the folders it reads, as ``wannier_project``."""
    for fixture, name in FOLDERS.items():
        _place(fixture, project / "Wannier" / name)
    folder = project / "Wannier/7_w90"
    text = FINGERPRINT.replace("`proj/", f"`{project.name}/Wannier/")
    (folder / "fingerprint.md").write_text(text, encoding="utf-8")
    return folder


def _place(fixture: str, folder: Path) -> None:
    folder.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(FIXTURES / fixture, folder)


def services(root: Path, state: Path) -> Services:
    """The window's own, with their files in ``state``."""
    config = AppConfig()
    config.paths.local_root = root
    memory = FolderMemory(path=state / "folders.json")
    memory.set_root(root)
    stores = Stores(CompoundStore(path=state / "compounds.json"))
    return Services(config, SniffCache().sniff, memory, stores)


def selection(project: Path, with_: Services) -> Selection:
    return Selection(read_project(project, [], with_.sniff, with_.memory))


def run_export(
    chosen: Selection,
    with_: Services,
    folder: Path,
    replace: bool = False,
    report: Callable[[str, int, int], None] = lambda *_args: None,
) -> Outcome:
    request = Request.of(chosen, folder, replace)
    return export_project(request, with_, report)


# -- without a project on disk -----------------------------------------------------------------------
def item(folder: Path, kind: str, state: FigureState = FigureState.GENERATED) -> FigureItem:
    reason = "sem a pasta de bandas" if state is FigureState.UNAVAILABLE else ""
    return FigureItem(FigureKey(folder, kind), f"Figura {kind}", state, reason)


def node(folder: Path, *children: FolderNode, figures=(), note: bool = False) -> FolderNode:
    return FolderNode(folder, tuple(figures), note, children)


# -- LaTeX -------------------------------------------------------------------------------------------
FAKE = """#!/bin/sh
echo "$@" >> "{log}"
{body}
"""
MAKES_A_PDF = "printf '%%PDF-1.5' > main.pdf; echo log > main.log"


def fake_latex(folder: Path, body: str = MAKES_A_PDF) -> Path:
    """A ``pdflatex`` that writes down how it was called (``calls.txt`` beside it) and runs
    ``body``."""
    folder.mkdir(parents=True, exist_ok=True)
    program = folder / "pdflatex"
    program.write_text(FAKE.format(log=folder / "calls.txt", body=body), encoding="utf-8")
    program.chmod(0o755)
    return program


def compiled(document: Document, folder: Path) -> LatexError | None:
    """``document`` through the real ``pdflatex`` (``needs_latex``)."""
    program = find_latex()
    assert program is not None
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "main.tex").write_text(document.source()[0], encoding="utf-8")
    return compile_pdf(program, folder)


def snapshot(folder: Path) -> dict[str, tuple[int, int]]:
    """Every file of ``folder`` with its size and date: nothing may change in a project."""
    return {
        path.relative_to(folder).as_posix(): (path.stat().st_size, path.stat().st_mtime_ns)
        for path in sorted(folder.rglob("*"))
    }
