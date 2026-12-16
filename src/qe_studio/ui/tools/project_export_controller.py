""" "Exportar projeto…" (spec 146): the window, the reading of the project, the check of the
destination and the export, each in a worker.

Nothing of the window is read by the worker while it runs: the request holds what was checked, and an
open plot goes as a copy, with its edits. The export reads the ``.plot`` files only after the edits
made until then are in them (``PlotSettingsStore.when_written``). Cancelling, closing the window or
closing Lain stops it, and it leaves nothing behind (``core/plotting/document/export.py``).
"""

from __future__ import annotations

import itertools
import logging
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QAction

from ...core.calculations.base import SniffFn
from ...core.plotting.document.drawing import Services
from ...core.plotting.document.export import Outcome, Request, export_project
from ...core.plotting.document.latex import find_latex
from ...core.plotting.document.outline import FigureKey, FolderNode, read_project
from ...core.plotting.document.selection import Selection
from ...core.plotting.document.target import Target, check_target
from ...core.plotting.session import PlotSession
from ...core.project.folder_memory import FolderMemory
from ...core.project.projects import project_of
from ...core.tasks import TaskGroup
from ...i18n import _
from ..dialogs.project_export import ProjectExportDialog, ReplaceChoice, ask_replace
from ..plot.grids_controller import open_sessions

if TYPE_CHECKING:
    from ..main_window import MainWindow

log = logging.getLogger(__name__)

ACTION = "project.export"
SETTING = "project_export/folder"  # "Salvar em", the last one
NO_PROJECT = _("Não há projetos para exportar")
CANCELLED = _("Exportação cancelada")
READ, CHECK, CONFIRM, EXPORT = "read", "check", "confirm", "export"


def _read(
    project: Path, hidden_dirs: list[str], sniff: SniffFn, memory: FolderMemory
) -> tuple[FolderNode, bool]:
    """Worker: what the project has, and whether there is a ``pdflatex``."""
    return read_project(project, hidden_dirs, sniff, memory), find_latex() is not None


class ProjectExportController(QObject):
    read = pyqtSignal(object)  # the Selection on show (tests and scripts wait on these)
    checked = pyqtSignal(object)  # Target
    finished = pyqtSignal(object)  # Outcome
    failed = pyqtSignal(str)  # the message shown
    _progressed = pyqtSignal(int, str, int, int)  # from the worker: which export, the step

    def __init__(self, window: MainWindow):
        super().__init__(window)
        self.window = window
        self.dialog: ProjectExportDialog | None = None
        self._action: QAction | None = None
        self._tasks = TaskGroup()
        self._exports = TaskGroup()
        self._runs = itertools.count(1)
        self._run = 0  # the export on show
        self._name = ""  # the project on show
        self._destination: Path | None = None
        self._progressed.connect(self._on_progress)
        window.project.listed.connect(self._update_action)

    # -- the action ----------------------------------------------------------------------------
    def bind_actions(self, actions: dict[str, QAction]) -> None:
        self._action = actions.get(ACTION)
        self._update_action()

    def _update_action(self, *_args) -> None:
        if self._action is not None:
            found = bool(self.window.project.names)
            self._action.setEnabled(found)
            self._action.setToolTip("" if found else NO_PROJECT)

    # -- the window ----------------------------------------------------------------------------
    def open(self) -> None:
        """One window: asking again brings the open one to the front."""
        if self.dialog is not None:
            self.dialog.raise_()
            self.dialog.activateWindow()
            return
        names = self.window.project.names
        if not names:
            return
        dialog = self.dialog = ProjectExportDialog(self.window.theme, self.window)
        dialog.choices.project_chosen.connect(self.load)
        dialog.choices.folder_chosen.connect(self.set_destination)
        dialog.export_requested.connect(self.export)
        dialog.cancel_requested.connect(self.cancel_export)
        dialog.closed.connect(self._on_closed)
        current = self._first_project(names)
        dialog.choices.set_projects(names, current)
        dialog.show()
        last = self.window.settings.value(SETTING, "", type=str)
        self._destination = Path(last) if last else None
        self.load(current)

    def _first_project(self, names: list[str]) -> str:
        """The selected project; in "Todos os projetos", the one of the open folder."""
        of_folder = project_of(self.window.current_folder(), self.window.root)
        found = (self.window.project.project, of_folder, names[0])
        return next(name for name in found if name in names)

    def _on_closed(self) -> None:
        self.dialog = None
        self._tasks.cancel_all()
        if self._exports.active(EXPORT) is not None:
            log.info("action: export of project %s cancelled, its window was closed", self._name)
        self._exports.cancel_all()

    @property
    def _project(self) -> Path:
        return self.window.root / self._name

    # -- the project and the destination -------------------------------------------------------
    def load(self, name: str) -> None:
        """Read what project ``name`` has to export."""
        if self.dialog is None:
            return
        self._name = name
        self.dialog.choices.set_reading()
        self._tasks.submit(
            READ,
            _read,
            self._project,
            list(self.window.config.ui.hidden_dirs),
            self.window.service.sniff_cache.sniff,
            self.window.memory,
            on_done=self._on_read,
            on_error=self._on_read_failed,
        )
        if self._destination is not None:
            self._check(self._destination)

    def _on_read(self, _key: str, found: tuple[FolderNode, bool]) -> None:
        if self.dialog is None:
            return
        tree, has_latex = found
        selection = Selection(tree)
        self.dialog.choices.set_latex(has_latex)
        self.dialog.choices.set_selection(selection)
        self.read.emit(selection)

    def _on_read_failed(self, _key: str, error: Exception) -> None:
        if self.dialog is not None:
            self.dialog.choices.set_selection(None)
            self.dialog.show_choices(
                _("Não foi possível ler o projeto: {error}").format(error=error)
            )

    def set_destination(self, folder: Path) -> None:
        """ "Salvar em": remembered once it is a folder that can be used."""
        self._destination = folder
        self._check(folder)

    def _check(self, folder: Path) -> None:
        if self.dialog is not None:
            self.dialog.choices.set_folder(folder)
        self._tasks.submit(
            CHECK,
            check_target,
            folder,
            self._project,
            self.window.root,
            on_done=self._on_checked,
            on_error=self._on_check_failed,
        )

    def _on_checked(self, _key: str, target: Target) -> None:
        if self.dialog is None:
            return
        if not target.error:
            self.window.settings.setValue(SETTING, str(target.folder.parent))
        self.dialog.choices.set_target(target)
        self.checked.emit(target)

    def _on_check_failed(self, _key: str, error: Exception) -> None:
        if self.dialog is not None and self._destination is not None:
            self.dialog.choices.set_target(Target(self._destination, error=str(error)))

    # -- the export ----------------------------------------------------------------------------
    def export(self) -> None:
        """The destination is checked again: the folder may have appeared since it was chosen."""
        if self.dialog is None or self.dialog.choices.missing or self._destination is None:
            return
        self._tasks.submit(
            CONFIRM,
            check_target,
            self._destination,
            self._project,
            self.window.root,
            on_done=self._on_confirmed,
            on_error=self._on_check_failed,
        )

    def _on_confirmed(self, key: str, target: Target) -> None:
        dialog = self.dialog
        if dialog is None or dialog.exporting:
            return
        if target.error:
            self._on_checked(key, target)
            return
        folder, replace = target.folder, False
        if target.exists and target.other is not None:
            choice = ask_replace(dialog, target.folder, target.other)
            if choice is ReplaceChoice.CANCEL or self.dialog is not dialog:
                return
            replace = choice is ReplaceChoice.REPLACE
            folder = target.folder if replace else target.other
        selection = dialog.choices.selection
        if selection is None or selection.empty:
            return
        request = Request.of(selection, folder, replace)
        log.info(
            "action: export project %s to %s%s: %d figures, %d notes",
            self._name,
            folder,
            " (replacing its files)" if replace else "",
            len(request.figures),
            len(request.notes),
        )
        self._run = next(self._runs)
        dialog.start(_("Preparando…"))
        # The figures read their .plot: after the edits still waiting to be written.
        self.window.plot_settings.when_written(
            f"{ACTION}:{self._run}", partial(self._on_written, self._run, request)
        )

    def _on_written(self, run: int, request: Request, *_args) -> None:
        if run != self._run or self.dialog is None or not self.dialog.exporting:
            return  # cancelled meanwhile
        self._exports.submit(
            EXPORT,
            export_project,
            request,
            self._services(),
            partial(self._progressed.emit, run),
            on_done=self._on_exported,
            on_error=self._on_export_failed,
        )

    def _services(self) -> Services:
        window = self.window
        workflow = window.plot_workflow
        workflow.stores.set_root(window.root)  # the atoms chosen for a PDOS
        return Services(
            window.config,
            window.service.sniff_cache.sniff,
            window.memory,
            workflow.stores,
            self._open_plots(),
        )

    def _open_plots(self) -> dict[FigureKey, PlotSession]:
        """The figures open in a tab, as they are now: their edits may not be in the file yet."""
        previews = self.window.plot_workflow.tabs.previews
        return {
            FigureKey(session.folder, session.kind): session.copy()
            for session in open_sessions(self.window.workspace)
            if not session.composite and session.key not in previews
        }

    def _on_progress(self, run: int, text: str, done: int, total: int) -> None:
        if run == self._run and self.dialog is not None and self.dialog.exporting:
            self.dialog.progress.set_progress(text, done, total)

    def _on_exported(self, _key: str, outcome: Outcome) -> None:
        if self.dialog is not None:
            self.dialog.show_outcome(outcome)
        self.finished.emit(outcome)

    def _on_export_failed(self, _key: str, error: Exception) -> None:
        log.error("export: project %s was not exported", self._name, exc_info=error)
        text = str(error) if isinstance(error, OSError) else f"{type(error).__name__}: {error}"
        if self.dialog is not None:
            self.dialog.show_failure(text)
        self.failed.emit(text)

    def cancel_export(self) -> None:
        """ "Cancelar": back to the choices; the worker stops at its next check."""
        log.info("action: export of project %s cancelled", self._name)
        self._exports.cancel_all()
        self._run = 0
        if self.dialog is not None:
            self.dialog.show_choices(CANCELLED)

    # -- closing -------------------------------------------------------------------------------
    def close_dialog(self) -> bool:
        """The main window is closing: so does this one, and its export stops."""
        return self.dialog is None or self.dialog.close()

    def cancel(self) -> None:
        self._tasks.cancel_all()
        self._exports.cancel_all()

    def shutdown(self, timeout_ms: int) -> bool:
        """Window close: the cancelled export stops LaTeX and removes its temporary folder."""
        return self._exports.shutdown(timeout_ms)
