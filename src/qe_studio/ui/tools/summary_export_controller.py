"""The "Salvar resumo" item of the context menu (spec 110 R3): a thermo_pw output to Markdown.

The output is read and the file written in a worker (``core/qe/summary/markdown.save_summary``:
beside the output, never over a file); then the panels are refreshed and a toast says the name
written, or why it could not be. Closing the window waits for the writes still running.
"""

from __future__ import annotations

import itertools
import logging
from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal

from ...core.qe.summary.markdown import save_summary
from ...core.tasks import TaskGroup
from ...i18n import _
from ..widgets.toast import Toast

log = logging.getLogger(__name__)

Key = tuple[int, Path]  # of a save: a number of its own (two saves of one output both run), output


class SummaryExportController(QObject):
    saved = pyqtSignal(object)  # Path of the file written (tests wait on it)
    failed = pyqtSignal(str)  # the message shown

    def __init__(
        self, toast: Toast, refresh: Callable[[Path], None], parent: QObject | None = None
    ):
        super().__init__(parent)
        self.toast, self.refresh = toast, refresh
        self._tasks = TaskGroup()
        self._count = itertools.count(1)

    @classmethod
    def for_window(cls, window) -> SummaryExportController:
        """The controller of a ``MainWindow``: its context menu, toast and panels."""
        controller = cls(window.toast, window.refresh_folder, window)
        window.item_actions.save_summary_requested.connect(controller.save)
        return controller

    def save(self, path: Path) -> None:
        key: Key = (next(self._count), Path(path))
        self._tasks.submit(
            key, save_summary, key[1], on_done=self._on_saved, on_error=self._on_error
        )

    def _on_saved(self, key: Key, written: Path) -> None:
        log.info("export: summary of %s saved to %s", key[1], written)
        self.refresh(written.parent)
        message = _("Resumo salvo em {name}").format(name=written.name)
        self.toast.show_message(message, "success", str(written))
        self.saved.emit(written)

    def _on_error(self, key: Key, exc: BaseException) -> None:
        log.error("export: summary of %s failed", key[1], exc_info=exc)
        message = _("Não foi possível salvar o resumo: {error}").format(error=exc)
        self.toast.show_message(message, "error")
        self.failed.emit(message)

    def shutdown(self, timeout_ms: int) -> bool:
        """Window close: wait for the files being written."""
        written = self._tasks.wait(timeout_ms)
        self._tasks.shutdown(0)
        return written
