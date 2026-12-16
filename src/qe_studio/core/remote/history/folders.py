"""Where a row of the run history lives locally (spec 119 R2.1).

``mirror_of`` and ``relative_folder`` are path arithmetic over ``paths.remote_root`` and
``paths.local_root``, as the config gives them (``~`` left as typed, like ``RemoteBrowser``);
``local_target`` walks up to the nearest folder that still exists and ``failure_log`` looks for the
local copy of the file that judged a failure (spec 137 R3), so they touch the disk: workers only.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from ....i18n import _
from ...config import AppConfig
from .store import FAILED, Run


def _relative(config: AppConfig, remote_dir: str) -> PurePosixPath | None:
    root = config.paths.remote_root
    if not root:
        return None
    try:
        return PurePosixPath(remote_dir).relative_to(root)
    except ValueError:
        return None


def mirror_of(config: AppConfig, remote_dir: str) -> Path | None:
    """The local folder at the same path below the roots (it may not exist); None when
    ``remote_dir`` is not under ``paths.remote_root``."""
    relative = _relative(config, remote_dir)
    if relative is None:
        return None
    return Path(config.paths.local_root).joinpath(*relative.parts)


def relative_folder(config: AppConfig, remote_dir: str) -> str:
    """``remote_dir`` relative to ``paths.remote_root`` (``.`` for the root itself); the whole path
    when it is not under it."""
    relative = _relative(config, remote_dir)
    return remote_dir if relative is None else str(relative)


def local_target(config: AppConfig, remote_dir: str, top: Path | None = None) -> Path | str:
    """The local mirror of ``remote_dir``, or the nearest folder above it that exists, never above
    ``top`` (default ``paths.local_root``; ``top`` itself when nothing below it is left). A text,
    why not, when ``remote_dir`` is not under ``paths.remote_root``. Blocking."""
    mirror = mirror_of(config, remote_dir)
    if mirror is None:
        return _("A pasta {folder} não está dentro de paths.remote_root ({root}).").format(
            folder=remote_dir, root=config.paths.remote_root
        )
    stop = Path(config.paths.local_root) if top is None else Path(top)
    folder = mirror
    while folder != stop and folder.is_relative_to(stop) and not folder.is_dir():
        folder = folder.parent
    return folder if folder.is_relative_to(stop) else stop


def failure_log(config: AppConfig, run: Run) -> Path | None:
    """The local copy of the file that judged ``run`` a failure (its ``evaluated_log``, in the mirror
    of its folder), when it exists; None for any other run, or with no copy. Blocking."""
    name = run.evaluated_log
    if run.status != FAILED or not name or PurePosixPath(name).name != name or name == "..":
        return None
    mirror = mirror_of(config, run.remote_dir)
    if mirror is None:
        return None
    path = mirror / name
    return path if path.is_file() else None
