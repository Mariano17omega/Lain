"""A click on a row of the run history opens its folder in the current mode (spec 119 R2).

The local mode goes to the row's local mirror, or to the nearest folder above it that still exists
(``core/remote/history/folders.py:local_target``, in a worker: it touches the disk), like a click in
the tree. The cluster mode shows the folder of the cluster, going up while the cluster does not have
it (``RemoteController.open(…, walk_up=True)``). Neither switches the mode nor the project: a folder
outside the selected project is explained in the status bar and nothing changes.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Hashable
from pathlib import Path, PurePosixPath

from PyQt6.QtCore import QObject

from ...core.config import AppConfig
from ...core.remote.failure import RemoteFailure
from ...core.remote.history.folders import local_target, mirror_of, relative_folder
from ...core.remote.history.store import Run
from ...core.tasks import TaskGroup
from ...i18n import _
from .remote_controller import RemoteController

log = logging.getLogger(__name__)

KEY = "open"
TIMEOUT_MS = 6000
OUTSIDE = _("A pasta {folder} está fora do projeto {project}: selecione-o ou “Todos” para abri-la.")
GONE = _("A pasta {folder} não existe mais: aberta {parent}.")


class RunFolderOpener(QObject):
    def __init__(
        self,
        config: Callable[[], AppConfig],
        remote: RemoteController,
        go_to: Callable[[Path], None],
        view: Callable[[], tuple[Path, str | None]],
        tell: Callable[[str, str, int], None],
        tasks: TaskGroup,
        parent: QObject | None = None,
    ):
        """``view``: the folder the window shows as its top and the selected project (None for
        "Todos"); ``tell``: the status bar; ``tasks``: the history's local pool."""
        super().__init__(parent)
        self._config, self.remote, self._go_to, self._view = config, remote, go_to, view
        self._tell, self._tasks = tell, tasks
        self._local: tuple[Run, Path | None] | None = None  # the row the worker looks for
        self._remote_wanted: str | None = None  # the cluster folder asked for, until it shows
        remote.listed.connect(self._on_listed)

    def open(self, run: Run) -> None:
        if self.remote.active:
            self._open_remote(run)
        else:
            self._open_local(run)

    def _outside(self, config: AppConfig, run: Run, project: str | None) -> None:
        folder = relative_folder(config, run.remote_dir)
        self._tell(OUTSIDE.format(folder=folder, project=project or ""), "warning", TIMEOUT_MS)
        log.info("action: history folder %s outside the project %s", run.remote_dir, project)

    # -- local -------------------------------------------------------------------------------------
    def _open_local(self, run: Run) -> None:
        config = self._config()
        top, project = self._view()
        mirror = mirror_of(config, run.remote_dir)
        if mirror is not None and not mirror.is_relative_to(top):
            self._outside(config, run, project)
            return
        self._local = (run, mirror)
        self._tasks.submit(
            KEY,
            local_target,
            config,
            run.remote_dir,
            top,
            on_done=self._on_local,
            on_error=self._on_error,
        )

    def _on_local(self, _key: Hashable, target: Path | str) -> None:
        pending, self._local = self._local, None
        if pending is None:
            return
        run, mirror = pending
        if isinstance(target, str):
            self._tell(target, "warning", TIMEOUT_MS)
            return
        log.info("action: history opens %s", target)
        self._go_to(target)
        if mirror is not None and target != mirror:
            config = self._config()
            parent = target.relative_to(config.paths.local_root).as_posix()
            folder = relative_folder(config, run.remote_dir)
            self._tell(GONE.format(folder=folder, parent=parent), "info", TIMEOUT_MS)

    def _on_error(self, _key: Hashable, error: Exception) -> None:
        self._local = None
        log.error("folder: cannot find the history folder", exc_info=error)

    # -- the cluster -------------------------------------------------------------------------------
    def _open_remote(self, run: Run) -> None:
        browser = self.remote.browser
        if browser is None:
            return
        if not browser.inside(run.remote_dir):
            self._outside(self._config(), run, self._view()[1])
            return
        log.info("action: history opens %s on the cluster", run.remote_dir)
        self._remote_wanted = run.remote_dir
        self.remote.open(run.remote_dir, walk_up=True)
        if browser.get(run.remote_dir) is not None:  # in the cache: it exists
            self._remote_wanted = None

    def _on_listed(self, folder: str, result: object) -> None:
        """A listing of the cluster mode on the way to the folder asked for. The wait ends when the
        grid shows a listed folder at or above it (listed now, or from the cache, where a walk up
        lands without a new listing); above it, the folder is gone and the status bar says so."""
        wanted, browser = self._remote_wanted, self.remote.browser
        if wanted is None or browser is None:
            return
        current = self.remote.current
        if isinstance(result, RemoteFailure) and not result.missing and folder == current:
            self._remote_wanted = None  # an error on screen: no walk any more
            return
        if browser.get(current) is None or not PurePosixPath(wanted).is_relative_to(current):
            return  # still walking, or the user went elsewhere
        self._remote_wanted = None
        if current != wanted:
            config = self._config()
            self._tell(
                GONE.format(
                    folder=relative_folder(config, wanted), parent=relative_folder(config, current)
                ),
                "info",
                TIMEOUT_MS,
            )
