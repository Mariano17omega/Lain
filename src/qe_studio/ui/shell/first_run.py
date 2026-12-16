"""First run and missing project folder (spec 18 R5): an empty state over the tree and the grid.

Two situations, told apart by the loaded config:

- no ``config.yaml`` was found (``LoadedConfig.first_run``): offer to *create* one from the
  packaged template, optionally with the chosen folder as ``paths.local_root``;
- the config exists but ``paths.local_root`` does not: offer to open it, or to browse a folder for
  this session only. An existing config is never rewritten (PRD §6: it belongs to the user).

The overlay is a child of the splitter's parent, kept on top of the splitter by an event filter,
so the layout controller (which looks at the splitter) never knows it is there.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import QEvent, QObject, pyqtSignal
from PyQt6.QtWidgets import QSplitter, QWidget

from ...core.config import LoadedConfig, user_config_path
from ...core.config_template import create_config
from ...i18n import _
from ..dialogs.first_run import ask_create_config, ask_create_with_folder, choose_folder
from ..widgets.empty_state import EmptyState

log = logging.getLogger(__name__)

TEMPORARY = _("Pasta temporária: para fixar, edite paths.local_root no config.yaml")
AFTER_EDIT = _("Depois de editar, use Ferramentas ▸ Recarregar config.yaml")


class FirstRunController(QObject):
    message = pyqtSignal(str, str, int)  # text, level, timeout ms
    refreshed = pyqtSignal()  # after every refresh: the project folder may have changed

    def __init__(
        self,
        window: QWidget,
        splitter: QSplitter,
        loaded: Callable[[], LoadedConfig],
        open_in_app: Callable[[Path], None],
        open_external: Callable[[Path], None],
        load_config_file: Callable[[Path], None],
        use_session_root: Callable[[Path], None],
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.window, self._splitter, self._loaded = window, splitter, loaded
        self._open_in_app, self._open_external = open_in_app, open_external
        self._load_config_file, self._use_session_root = load_config_file, use_session_root
        self.shown_state: str | None = None  # ``state`` as of the last refresh: no disk to read
        self.session_root: Path | None = None  # the folder chosen for this session only
        host = splitter.parentWidget() or window
        self.overlay = EmptyState(host)
        self.overlay.hide()
        splitter.installEventFilter(self)

    @classmethod
    def for_window(cls, window) -> FirstRunController:
        """The controller of a ``MainWindow``: it covers the window's splitter."""
        return cls(
            window,
            window.splitter,
            lambda: window.loaded,
            window.open_file,
            window.item_actions.open_default,
            window.load_config_file,
            window.use_session_root,
            parent=window,
        )

    # -- state ----------------------------------------------------------------------------
    @property
    def state(self) -> str | None:
        """``"first_run"``, ``"missing_root"`` or None (nothing to show)."""
        loaded = self._loaded()
        if loaded.first_run:
            return "first_run"
        return None if loaded.config.paths.local_root.is_dir() else "missing_root"

    def content(self, state: str) -> tuple[str, str, list[tuple[str, str, Callable[[], None]]]]:
        """Title, text and buttons (label, variant, slot) of a ``state``: the empty state shows
        them, and so does the first step of "Primeiros passos" (spec 131)."""
        if state == "first_run":
            return (
                _("Bem-vindo ao Lain"),
                _(
                    "Nenhum config.yaml encontrado. O Lain usa um arquivo de configuração "
                    "(não há janela de configurações)."
                ),
                [
                    (_("Criar config…"), "primary", self.create_config),
                    (_("Escolher pasta…"), "", self.choose_project_folder),
                ],
            )
        root = self._loaded().config.paths.local_root
        return (
            _("Pasta raiz não encontrada"),
            _("A pasta raiz não foi encontrada: {root}").format(root=root),
            [
                (_("Abrir config"), "primary", self.open_config),
                (_("Escolher pasta…"), "", self.choose_session_folder),
            ],
        )

    def refresh(self) -> None:
        """Show the empty state that fits the loaded config, or hide it."""
        state = self.shown_state = self.state
        if state is not None:
            self.overlay.set_content(*self.content(state))
        self.overlay.setVisible(state is not None)
        self._place()
        self.refreshed.emit()

    def _place(self) -> None:
        self.overlay.setGeometry(self._splitter.geometry())
        self.overlay.raise_()

    def eventFilter(self, obj: QObject | None, event: QEvent | None) -> bool:
        moved = (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show)
        placed = obj is self._splitter and event is not None and event.type() in moved
        if (
            placed and not self.overlay.isHidden()
        ):  # not isVisible(): the window may not be shown yet
            self._place()
        return False

    # -- actions --------------------------------------------------------------------------
    def create_config(self) -> None:
        """ "Criar config…": the template at the user config path, opened for editing."""
        path = user_config_path()
        if not path.exists():
            if not ask_create_config(self.window, path):
                return
            try:
                create_config(path)
            except OSError as exc:
                log.warning("file: could not create %s: %s", path, exc)
                text = _("Não foi possível criar {path}: {error}")
                self.message.emit(text.format(path=path, error=exc.strerror or exc), "error", 0)
                return
            log.info("file: config created %s", path)
        self._edit(path)
        self.message.emit(AFTER_EDIT, "info", 0)

    def choose_project_folder(self) -> None:
        """First run, "Escolher pasta…": a new config whose project is the chosen folder."""
        folder = choose_folder(self.window)
        if folder is None:
            return
        path = user_config_path()
        if path.exists():  # created meanwhile: do not touch it, just use it
            self._load_config_file(path)
            return
        if not ask_create_with_folder(self.window, folder):
            return
        try:
            create_config(path, local_root=folder)
        except OSError as exc:
            log.warning("file: could not create %s: %s", path, exc)
            text = _("Não foi possível criar {path}: {error}")
            self.message.emit(text.format(path=path, error=exc.strerror or exc), "error", 0)
            return
        log.info("file: config created %s", path)
        self._load_config_file(path)

    def open_config(self) -> None:
        """Missing project folder, "Abrir config": the config in the viewer and the editor."""
        path = self._loaded().path
        if path is None:
            self.create_config()
        else:
            self._edit(path)

    def choose_session_folder(self) -> None:
        """Missing project folder, "Escolher pasta…": this session only; the config is untouched."""
        folder = choose_folder(self.window)
        if folder is None:
            return
        self.session_root = folder  # before: applying it refreshes the views
        self._use_session_root(folder)
        self.message.emit(TEMPORARY, "warning", 0)

    def _edit(self, path: Path) -> None:
        self._open_in_app(path)
        self._open_external(path)
