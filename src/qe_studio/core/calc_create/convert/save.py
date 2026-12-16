"""Writing a converted input beside its source (spec 144 R1, R4): the name, the last check and the
file, never over another one."""

from __future__ import annotations

from pathlib import Path

from ....i18n import _
from ...files.unique_names import next_free, write_new_bytes
from .cif import CifSource
from .source import ConvertError, Source

__all__ = ["free_path", "write_converted"]


def free_path(path: Path) -> Path:
    """The name ``write_converted`` would use now: ``scf-units.in``, then ``_2``, ``_3``…"""
    return next_free(path, first=2)


def write_converted(source: Source | CifSource, target: Path, text: str) -> Path:
    """Write ``text``, already checked, to ``target`` (``source.output``) or its next free name, in the
    encoding of ``source``; where it went. Raises ``ConvertError`` when the source is not on the disk
    as it was read, and ``OSError``."""
    if source.path.read_bytes() != source.data:
        raise ConvertError(
            _("{name} mudou no disco depois de lido: escolha-o de novo").format(
                name=source.path.name
            )
        )
    data = text.encode(source.encoding)
    return write_new_bytes(target, data, first=2)
