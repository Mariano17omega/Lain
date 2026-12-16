"""The buttons of the plot panel (fields of kind ``"action"``, spec 122), such as "Salvar grandezas".

The module runs the action in a worker (``CalculationModule.run_action``) with a copy of the plot's
parameters, so an edit made meanwhile is not this run's; a notice then says the field's
``PanelAction.done`` with the path written, or its ``failed`` with the cause, and the grid shows the
new file. Closing the window waits for the files still being written.
"""

from __future__ import annotations

import copy
import itertools
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal

from ...core.calculations.params import PanelAction
from ...core.plotting.session import PlotSession
from ...core.tasks import TaskGroup

log = logging.getLogger(__name__)

Key = tuple[int, str, str]  # a number of its own (two clicks both run), the plot's key, the field
DONE_MS = 10_000  # the bar's old timeout; the notice lasts its own (spec 130)


class PanelActionController(QObject):
    finished = pyqtSignal(object)  # Path written (tests wait on it)
    failed = pyqtSignal(str)  # the message shown

    def __init__(
        self,
        tell: Callable[[str, str, int], None],
        refresh: Callable[[], None],
        parent: QObject | None = None,
    ):
        """``tell(text, level, timeout_ms)``: the window's notices; ``refresh``: the grid, after a write."""
        super().__init__(parent)
        self.tell, self.refresh = tell, refresh
        self._tasks = TaskGroup()
        self._count = itertools.count(1)
        self._actions: dict[Key, PanelAction] = {}

    @classmethod
    def for_window(cls, window) -> PanelActionController:
        """The controller of a ``MainWindow``: its panel, notices and grid."""
        controller = cls(window.toast.tell, window.files.refresh, window)
        window.params.action_requested.connect(controller.run)
        return controller

    def run(self, session: PlotSession[Any, Any], name: str) -> None:
        schema = session.module.param_schema(session.dataset)
        field = next((f for f in schema if f.name == name and f.kind == "action"), None)
        if field is None or field.action is None or field.action.unavailable:
            return
        key: Key = (next(self._count), session.key, name)
        self._actions[key] = field.action
        log.info("action: %s of %s", name, session.folder)
        self._tasks.submit(
            key,
            session.module.run_action,
            name,
            session.dataset,
            copy.deepcopy(session.params),
            session.folder,
            on_done=self._on_done,
            on_error=self._on_error,
        )

    def _on_done(self, key: Key, written: Path) -> None:
        action = self._actions.pop(key)
        log.info("export: %s of %s saved to %s", key[2], key[1], written)
        self.refresh()
        self.tell(action.done.format(path=written), "info", DONE_MS)
        self.finished.emit(written)

    def _on_error(self, key: Key, exc: BaseException) -> None:
        action = self._actions.pop(key)
        if isinstance(exc, OSError | ValueError):
            log.warning("export: %s of %s failed: %s", key[2], key[1], exc)
        else:
            log.error("export: %s of %s failed", key[2], key[1], exc_info=exc)
        message = action.failed.format(error=exc)
        self.tell(message, "error", 0)
        self.failed.emit(message)

    def shutdown(self, timeout_ms: int) -> bool:
        """Window close: wait for the files being written."""
        written = self._tasks.wait(timeout_ms)
        self._tasks.shutdown(0)
        return written
