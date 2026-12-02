"""Lain's metadata folder (spec 118): ``<local_root>/Metadados/``, beside the projects, where the run
history lives (``core/remote/history/``). It is the local counterpart of the cluster's ``trash``
(spec 84): never a project, never a project's name, never synced.

This module only names the folder, with no import of the project, so that the fixed exclusion of a
sync of the root (``core/sync/rsync.py``), the refusal of a sync of it (``core/sync/request.py``), the
project names (``core/project/projects.py``) and the history read it. Pure: nothing is read.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

METADATA_DIR = "Metadados"
# The rsync pattern of a transfer of the root itself: anchored, so a ``Metadados`` folder anywhere
# else is the user's and syncs like any other.
METADATA_EXCLUDE = "/" + METADATA_DIR + "/"


def metadata_of(local_root: Path) -> Path:
    """The metadata folder of ``local_root``."""
    return Path(local_root) / METADATA_DIR


def in_metadata(local_root: Path, path: Path) -> bool:
    """``path`` is the metadata folder of ``local_root`` or lies inside it (path arithmetic: give
    both resolved, or both as they are)."""
    return Path(path).is_relative_to(metadata_of(local_root))


def mirrors_metadata(remote_root: str, remote_path: str) -> bool:
    """``remote_path``, the cluster side of a local folder, mirrors the metadata folder or lies
    inside it: what a sync of it would carry (no ``resolve``: the mirror already followed links)."""
    root = PurePosixPath(remote_root) / METADATA_DIR
    return bool(remote_root) and PurePosixPath(remote_path).is_relative_to(root)
