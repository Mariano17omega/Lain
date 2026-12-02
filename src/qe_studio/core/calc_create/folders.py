"""A folder a "Criar cálculo" field reads (spec 112 R0): what the reader kept and why it refused one.

A ``folder`` field's ``FormField.data`` is its reader, ``Callable[[Path], FolderInfo]``: the window runs
it in a worker when the user picks a folder, and the plan uses only what it returned (``plan`` reads no
file). A reader returns a subclass of ``FolderInfo`` with what its type needs, and raises
``FolderInputError`` with the sentence the field shows when the folder is not the one it asks for.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

__all__ = ["FolderInfo", "FolderInputError"]


@dataclass(frozen=True)
class FolderInfo:
    path: Path  # the folder picked, as given (``fingerprint.md`` shows it)


class FolderInputError(ValueError):
    """The folder cannot be used: the message is what the field shows, in the interface's language."""
