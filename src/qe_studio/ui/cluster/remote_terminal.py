""" "Abrir terminal aqui" and "Abrir no cluster" in the cluster mode (spec 116): a local terminal
running an interactive ssh that enters the folder (of a folder: itself; of a file: the one that
holds it), or opens the file in ``cluster.editor_command``.

The items come last in the menu (``RemoteController.menu_hooks``, added by
``cluster_controllers``), for one item only, and are disabled with the reason when the terminal is
missing, the path cannot enter a command or on Windows. What runs is built in
``core/remote/terminal.py``; the click only starts the terminal, detached: no password (the user
types it there), no pool, no waiting. The terminal is the user's from then on and outlives Lain.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from pathlib import PurePosixPath

from PyQt6.QtCore import QObject, QProcess, QProcessEnvironment
from PyQt6.QtWidgets import QMenu

from ...core.appdirs import data_dir
from ...core.config import AppConfig
from ...core.remote.terminal import (
    editor_line,
    shell_line,
    terminal_argv,
    terminal_env,
    terminal_prefix,
)
from ...i18n import _
from ..widgets.cluster.remote_model import RemotePath
from ..widgets.shell.workspace_tabs import add_action
from ..widgets.toast import Toast

log = logging.getLogger(__name__)

OPEN_TERMINAL = _("Abrir terminal aqui")
OPEN_EDITOR = _("Abrir no cluster")
LINUX_ONLY = _("Disponível só no Linux por enquanto.")


class RemoteTerminalController(QObject):
    def __init__(
        self, toast: Toast, config: Callable[[], AppConfig], parent: QObject | None = None
    ):
        super().__init__(parent)
        self.toast, self._config = toast, config

    @classmethod
    def for_window(cls, window) -> RemoteTerminalController:
        controller = cls(window.toast, lambda: window.config, parent=window)
        window.remote.menu_hooks.append(controller.add_to_menu)
        return controller

    # -- the menu --------------------------------------------------------------------------------
    def add_to_menu(self, menu: QMenu, items: list[RemotePath]) -> None:
        """The two items for one item of the cluster, set apart from the others' by a separator."""
        if len(items) != 1:
            return
        item = items[0]
        config = self._config()
        actions = menu.actions()
        if actions and not actions[-1].isSeparator():
            menu.addSeparator()
        folder = item.path if item.is_dir else str(PurePosixPath(item.path).parent)
        reason = self.blocked(lambda: shell_line(config, folder))
        add_action(
            menu,
            OPEN_TERMINAL,
            lambda: self.open_terminal(folder),
            enabled=not reason,
            tooltip=reason,
        )
        if item.is_dir or not config.cluster.editor_command:
            return
        reason = self.blocked(lambda: editor_line(config, item.path))
        add_action(
            menu,
            OPEN_EDITOR,
            lambda: self.open_editor(item.path),
            enabled=not reason,
            tooltip=reason,
        )

    def blocked(self, line: Callable[[], str]) -> str:
        """Why the terminal cannot open with what ``line`` builds; "" when it can."""
        if sys.platform == "win32":  # the cluster mode on Windows is spec 106
            return LINUX_ONLY
        if problem := terminal_prefix(self._config().cluster.terminal).problem:
            return problem
        try:
            line()
        except ValueError as exc:
            return str(exc)
        return ""

    # -- opening ---------------------------------------------------------------------------------
    def open_terminal(self, remote_dir: str) -> None:
        """A terminal with the user's shell in ``remote_dir``."""
        config = self._config()
        log.info("action: terminal on the cluster in %s", remote_dir)
        self._start(config, lambda: shell_line(config, remote_dir))

    def open_editor(self, remote_file: str) -> None:
        """A terminal with ``remote_file`` in ``cluster.editor_command``."""
        config = self._config()
        log.info("action: editor on the cluster for %s", remote_file)
        self._start(config, lambda: editor_line(config, remote_file))

    def _start(self, config: AppConfig, line: Callable[[], str]) -> None:
        if self.blocked(line):  # the config changed since the menu showed
            return
        prefix = terminal_prefix(config.cluster.terminal).argv
        argv = terminal_argv(config, prefix, line())
        env = QProcessEnvironment()
        for name, value in terminal_env(config.cluster).items():
            env.insert(name, value)
        process = QProcess()
        process.setProgram(argv[0])
        process.setArguments(argv[1:])
        process.setProcessEnvironment(env)
        process.setWorkingDirectory(str(data_dir()))
        ok, _pid = process.startDetached()
        if not ok:
            log.warning("action: could not start the terminal %s", argv[0])
            text = _("Não foi possível abrir o terminal: {program}.")
            self.toast.show_message(text.format(program=argv[0]), "error")
