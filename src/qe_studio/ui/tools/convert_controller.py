"""The conversions of the "Ferramentas" menu: "Converter unidades do input…" and
"Converter ibrav = 0…" (spec 144), "Converter CIF para input do pw.x…" (spec 145).

A window per tool, opened on the file selected in "Arquivos" (a pw.x input, or a CIF); asking again
brings it to the front. The reading, the preview and the writing run in workers: a newer reading or preview of a
window replaces the one under way, and a file being written is never dropped (``shutdown`` waits).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QWidget

from ...core.calc_create.convert import CifSource, ConvertError, Preview, Source, save
from ...core.config import JobsConfig
from ...core.tasks import TaskGroup
from ...i18n import _
from ..dialogs.convert import CifDialog, ConvertDialog, IbravDialog, UnitsDialog
from ..theme.manager import ThemeManager
from ..widgets.toast import Toast
from .structure3d_controller import selected_input

log = logging.getLogger(__name__)


def selected_cif(paths: list[Path]) -> Path | None:
    """The one item selected when it is a ``.cif``, by its name: the window reads it and says."""
    return paths[0] if len(paths) == 1 and paths[0].suffix.lower() == ".cif" else None


class ConvertController(QObject):
    converted = pyqtSignal(object)  # the Preview a window now shows (tests and scripts wait on it)
    saved = pyqtSignal(object)  # Path written
    failed = pyqtSignal(str)  # the message shown

    def __init__(
        self,
        theme: ThemeManager,
        toast: Toast,
        refresh: Callable[[Path], None],
        selected: Callable[[], Path | None],
        selected_cif: Callable[[], Path | None],
        jobs: Callable[[], JobsConfig],
        current_folder: Callable[[], Path],
        dialog_parent: QWidget,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.theme, self.toast, self.refresh = theme, toast, refresh
        self.selected, self.current_folder = selected, current_folder
        self.selected_cif, self.jobs = selected_cif, jobs
        self.dialog_parent = dialog_parent
        self.dialogs: dict[str, ConvertDialog] = {}  # the open window of each kind
        # Both by kind of window, a reading superseding the preview of the file before it.
        self._tasks = TaskGroup()
        self._saves = TaskGroup()
        self._saved_texts: dict[str, str] = {}  # the toast of the window that asked

    @classmethod
    def for_window(cls, window) -> ConvertController:
        """The controller of a ``MainWindow``: its grid's selection, toast and panels."""
        return cls(
            window.theme,
            window.toast,
            window.refresh_folder,
            lambda: selected_input(window.files, window.service),
            lambda: selected_cif(window.files.selected_paths()),
            lambda: window.config.jobs,
            window.current_folder,
            window,
            window,
        )

    # -- the windows ---------------------------------------------------------------------------
    def open_units(self) -> None:
        self._open(UnitsDialog)

    def open_ibrav(self) -> None:
        self._open(IbravDialog)

    def open_cif(self) -> None:
        self._open(CifDialog)

    def _open(self, window: type[ConvertDialog]) -> None:
        dialog = self.dialogs.get(window.kind)
        if dialog is not None:
            dialog.raise_()
            dialog.activateWindow()
            return
        dialog = window(self.theme, self.current_folder(), self.dialog_parent)
        if isinstance(dialog, CifDialog):
            dialog.pseudo_dir = self._pseudo_dir
        dialog.file_chosen.connect(self.load)
        dialog.conversion_requested.connect(self.convert)
        dialog.save_requested.connect(self.save)
        dialog.closed.connect(self._on_closed)
        self.dialogs[dialog.kind] = dialog
        dialog.show()
        path = self.selected_cif() if window is CifDialog else self.selected()
        if path is not None:
            self.load(dialog, path)

    def _pseudo_dir(self) -> str | None:
        return self.jobs().pseudo_dir  # read at each preview: the config may have been reloaded

    def _on_closed(self, dialog: ConvertDialog) -> None:
        if self.dialogs.get(dialog.kind) is dialog:
            del self.dialogs[dialog.kind]
            self._tasks.cancel(dialog.kind)

    # -- reading and preview -------------------------------------------------------------------
    def load(self, dialog: ConvertDialog, path: Path) -> None:
        dialog.set_reading(path)
        self._tasks.submit(
            dialog.kind, dialog.reader, path, on_done=self._on_read, on_error=self._on_read_error
        )

    def _on_read(self, kind: str, source: Source | CifSource) -> None:
        dialog = self.dialogs.get(kind)
        if dialog is not None:
            dialog.set_source(source)

    def _on_read_error(self, kind: str, exc: BaseException) -> None:
        log.error("file: reading an input to convert failed", exc_info=exc)
        self._fail(kind, _("Não foi possível ler o arquivo: {error}").format(error=exc))

    def convert(self, dialog: ConvertDialog) -> None:
        self._tasks.submit(
            dialog.kind,
            dialog.conversion(),
            dialog.source,
            on_done=self._on_converted,
            on_error=self._on_convert_error,
        )

    def _on_converted(self, kind: str, preview: Preview) -> None:
        dialog = self.dialogs.get(kind)
        if dialog is not None:
            dialog.set_preview(preview)
            self.converted.emit(preview)

    def _on_convert_error(self, kind: str, exc: BaseException) -> None:
        log.error("action: converting an input failed", exc_info=exc)
        self._fail(kind, _("Não foi possível converter o input: {exc}").format(exc=exc))

    # -- writing -------------------------------------------------------------------------------
    def save(self, dialog: ConvertDialog) -> None:
        preview = dialog.preview
        if preview is None or self._saves.active(dialog.kind) is not None:
            return
        dialog.set_saving(True)
        self._saved_texts[dialog.kind] = dialog.saved_text  # it may close before the file is there
        self._saves.submit(
            dialog.kind, save, preview, on_done=self._on_saved, on_error=self._on_save_error
        )

    def _on_saved(self, kind: str, path: Path) -> None:
        log.info("file: converted input written to %s", path)
        self.refresh(path.parent)
        text = self._saved_texts.pop(kind, ConvertDialog.saved_text)
        self.toast.show_message(text.format(name=path.name), "success", str(path))
        dialog = self.dialogs.get(kind)
        if dialog is not None:
            dialog.set_saving(False)
            dialog.options_changed()  # the name just used is taken: the next one is shown
        self.saved.emit(path)

    def _on_save_error(self, kind: str, exc: BaseException) -> None:
        if isinstance(exc, ConvertError):  # already a sentence for the user
            log.warning("file: the converted input was not written: %s", exc)
            self._fail(kind, str(exc))
            return
        log.error("file: writing the converted input failed", exc_info=exc)
        self._fail(kind, _("Não foi possível gravar o input: {error}").format(error=exc))

    def _fail(self, kind: str, message: str) -> None:
        dialog = self.dialogs.get(kind)
        if dialog is not None:
            dialog.set_failure(message)
        else:  # closed while it was being written: the message still has to be seen
            self.toast.show_message(message, "error")
        self.failed.emit(message)

    # -- closing -------------------------------------------------------------------------------
    def close_dialog(self) -> bool:
        """The main window is closing: the windows of every tool close."""
        for dialog in list(self.dialogs.values()):
            dialog.close()
        return True

    def cancel(self) -> None:
        """Window close: the readings and previews not finished are dropped."""
        self._tasks.cancel_all()

    def shutdown(self, timeout_ms: int) -> bool:
        """Window close: wait for the file being written."""
        written = self._saves.wait(timeout_ms)
        self._saves.shutdown(0)
        return written
