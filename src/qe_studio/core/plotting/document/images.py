"""The files of ``Imagens/`` (spec 146 R2, R7): their names, and the pictures a note shows, checked
before LaTeX reads them (a broken PNG would stop the whole PDF). For workers.
"""

from __future__ import annotations

import logging
import re
import shutil
import unicodedata
from pathlib import Path
from urllib.parse import unquote

from PIL import Image

from ...files.paths import real_path
from ..names import SEPARATOR, join_stem
from .tex import IMAGES_DIR

log = logging.getLogger(__name__)

PICTURES = {"PNG": ".png", "JPEG": ".jpg"}  # what ``pdflatex`` reads, by content
_ADDRESS = re.compile(r"(?:[a-z][a-z0-9+.-]+:|//|#)", re.I)  # a scheme of two letters or more


def ascii_name(text: str) -> str:
    """``text`` with only the letters, digits, ``_`` and ``-`` every system and LaTeX accept."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9_-]+", "_", plain).strip("_") or "x"


class ImageFolder:
    """``<work>/Imagens``. What it returns is the path ``main.tex`` uses, with a ``/`` always."""

    def __init__(self, work: Path, project: Path):
        self.work, self.project = work, project
        self._real_project = real_path(project)
        self._taken: set[str] = set()  # without case: the folder may go to another system
        self._copied: dict[Path, str | None] = {}
        (work / IMAGES_DIR).mkdir(parents=True, exist_ok=True)

    def new(self, folder: Path, name: str, suffix: str) -> str:
        """A free name for a picture of ``folder``: the folders from the project, then ``name``."""
        parts = [ascii_name(part) for part in folder.relative_to(self.project).parts]
        stem = join_stem(SEPARATOR.join(parts), ascii_name(name))
        number, free = 1, stem
        while free.lower() in self._taken:
            number += 1
            free = f"{stem}_{number}"
        self._taken.add(free.lower())
        return f"{IMAGES_DIR}/{free}{suffix}"

    def files(self) -> dict[str, Path]:
        """Path inside the exported folder → the file."""
        found = sorted((self.work / IMAGES_DIR).iterdir())
        return {f"{IMAGES_DIR}/{path.name}": path for path in found}

    def copy(self, folder: Path, address: str) -> str | None:
        """The picture a note of ``folder`` shows, copied here; None when it is not a PNG, JPG or PDF
        inside the project that can be read."""
        if not address or _ADDRESS.match(address):
            return None
        try:
            source = real_path(folder / unquote(address))
            if not source.is_relative_to(self._real_project):
                return None
            if source not in self._copied:
                self._copied[source] = self._copy(folder, source)
            return self._copied[source]
        except (OSError, ValueError) as exc:  # ValueError: a null byte in the address
            log.info("export: picture of a note left out: %s", exc)
            return None

    def _copy(self, folder: Path, source: Path) -> str | None:
        suffix = _suffix(source)
        if suffix is None:
            return None
        name = self.new(folder, source.stem, suffix)
        shutil.copyfile(source, self.work / name)
        return name


def _suffix(path: Path) -> str | None:
    """By content: the extension the picture should have, or None when it cannot be used."""
    with path.open("rb") as handle:
        if handle.read(5) == b"%PDF-":
            return ".pdf"
    try:
        with Image.open(path) as picture:
            suffix = PICTURES.get(picture.format or "")
            if suffix is not None:
                picture.load()  # cut short, or damaged: an error here, not in LaTeX
            return suffix
    except Exception as exc:  # Pillow raises many kinds, its limit of pixels included
        log.info("export: picture of a note left out: %s: %s", path.name, exc)
        return None
