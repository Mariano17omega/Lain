"""Where the exported project goes (spec 146 R1, R2, R6): the check of the folder the user chose, and
the finished files put there, all at once. Touches the disk: for workers.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from ....i18n import _
from ... import cancel
from ...files.paths import real_path
from ...files.unique_names import make_new_dir

FIRST_NUMBER = 2  # ``projeto_2``, as the figures' own versions


@dataclass(frozen=True)
class Target:
    """What "Exportar" would do in the folder chosen, decided before anything is drawn."""

    folder: Path  # ``<destination>/<project>``
    exists: bool = False  # ask before replacing the files in it
    other: Path | None = None  # the first free ``<project>_N``, offered instead
    error: str = ""  # why not there, for the user


def check_target(destination: Path, project: Path, root: Path) -> Target:
    """``root`` is the simulations' folder: nothing is ever exported into it, whatever the links on
    the way, nor over a folder that contains it."""
    folder = destination / project.name
    if not destination.is_dir():
        return Target(folder, error=_("Pasta não encontrada: {folder}").format(folder=destination))
    real_root = real_path(root)
    wanted = (real_path(destination), real_path(folder))
    if any(path.is_relative_to(real_root) for path in wanted) or real_root.is_relative_to(
        wanted[1]
    ):
        text = _("Escolha uma pasta fora das simulações: {project}/ ali seria o próprio projeto.")
        return Target(folder, error=text.format(project=project.name))
    if not os.access(destination, os.W_OK | os.X_OK):
        text = _("Sem permissão para escrever em {folder}")
        return Target(folder, error=text.format(folder=destination))
    if folder.is_dir():
        return Target(folder, exists=True, other=_numbered(folder))
    # A file of that name, or a broken link: nothing to replace in it.
    return Target(_numbered(folder) if os.path.lexists(folder) else folder)


def _numbered(folder: Path) -> Path:
    """The number at the end of the whole name, a dot in it or not (``Al.v2_2``)."""
    number = FIRST_NUMBER
    while os.path.lexists(found := folder.with_name(f"{folder.name}_{number}")):
        number += 1
    return found


def publish(files: Mapping[str, Path], folder: Path, replace: bool) -> Path:
    """Put ``files`` (path inside the folder → finished file) in ``folder``; returns where they are.

    They are copied whole to a hidden folder beside it first. A new folder then only takes its name
    (the next free one, when somebody took it meanwhile); with ``replace`` each file takes the place
    of the old one, in the order given, and nothing else in ``folder`` is touched. A failure or a
    cancellation before that leaves the destination as it was."""
    hidden = make_new_dir(folder.with_name(f".{folder.name}.tmp"))
    try:
        for name, source in files.items():
            cancel.check()
            copy = hidden / name
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, copy)
        cancel.check()
        if not (replace and folder.is_dir()):
            while os.path.lexists(folder):  # ``rename`` would take the place of an empty folder
                folder = _numbered(folder)
            hidden.rename(folder)
            return folder
        for name in files:
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
        for name in files:
            os.replace(hidden / name, folder / name)
        return folder
    finally:
        shutil.rmtree(hidden, ignore_errors=True)
