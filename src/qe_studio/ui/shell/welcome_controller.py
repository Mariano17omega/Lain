"""The "Primeiros passos" window (spec 131 R2, R3): when each step is done, and when the window
opens by itself.

Nothing here reads the disk: the project folder is what the first-run controller last saw, the
cluster is what the monitor last said and the first plot is remembered in QSettings.
"""

from __future__ import annotations

from PyQt6.QtCore import QObject, QSettings

from ...i18n import _
from ..dialogs.welcome import Step, StepButton, WelcomeDialog

HIDE_KEY = "welcome/hide"  # "Não mostrar de novo"
PLOTTED_KEY = "welcome/plotted"  # a plot was made on this machine


class WelcomeController(QObject):
    def __init__(self, window, settings: QSettings, parent: QObject | None = None):
        super().__init__(parent)
        self.window, self.settings = window, settings
        self.dialog: WelcomeDialog | None = None
        self._cluster = "disabled"  # the monitor's last state, a sync aside
        self._waiting = False  # at startup, for the first answer of the cluster

    @classmethod
    def for_window(cls, window) -> WelcomeController:
        controller = cls(window, window.settings, parent=window)
        window.first_run.refreshed.connect(controller.refresh)
        window.sync.cluster_changed.connect(controller.on_cluster)
        window.plot_ready.connect(controller.on_plot)
        window.activity.welcome_requested.connect(controller.show)
        return controller

    # -- the steps ----------------------------------------------------------------------------
    @property
    def folder_done(self) -> bool:
        return self.window.first_run.shown_state is None

    @property
    def cluster_done(self) -> bool:
        return self._cluster == "online"

    @property
    def plot_done(self) -> bool:
        return self.settings.value(PLOTTED_KEY, False, type=bool)

    def steps(self) -> list[Step]:
        return [self._folder_step(), self._cluster_step(), self._plot_step()]

    def _folder_step(self) -> Step:
        title = _("Pasta dos cálculos")
        first_run = self.window.first_run
        if first_run.shown_state is not None:
            _title, text, buttons = first_run.content(first_run.shown_state)
            return Step(title, text, False, tuple(StepButton(b[0], b[2], b[1]) for b in buttons))
        root = self.window.root
        if root == first_run.session_root:
            text = _("Pasta temporária desta sessão: {root}.")
        else:
            text = _("Lida do config.yaml: {root}.")
        button = StepButton("config.yaml", self.window.open_config, "ghost", "edit")
        return Step(title, text.format(root=root), True, (button,))

    def _cluster_step(self) -> Step:
        button = StepButton(
            _("Testar conexão"),
            self.window.sync.check_connection,
            icon="check_circle",
            enabled=self._cluster != "disabled",
        )
        text = _("Defina host e usuário no config.yaml para sincronizar e acompanhar a fila.")
        return Step(_("Cluster (opcional)"), text, self.cluster_done, (button,))

    def _plot_step(self) -> Step:
        button = StepButton(_("Mostrar"), self.show_tree, "primary")
        text = _("Escolha uma pasta na árvore e use Ctrl+G.")
        return Step(_("Seu primeiro gráfico"), text, self.plot_done, (button,))

    # -- what changes them --------------------------------------------------------------------
    def refresh(self) -> None:
        if self.dialog is not None:
            self.dialog.set_steps(self.steps())

    def on_cluster(self, _label: str, state: str) -> None:
        if state == "syncing":  # says nothing new about the connection
            return
        self._cluster = state
        self.refresh()
        if self._waiting and state != "unknown":
            self._waiting = False
            if state != "online":
                self.show()

    def on_plot(self, *_args) -> None:
        if not self.plot_done:
            self.settings.setValue(PLOTTED_KEY, True)
            self.refresh()

    # -- the window ---------------------------------------------------------------------------
    def show_at_startup(self) -> None:
        """Open when a step is to do, unless "Não mostrar de novo" (spec 131 R3). With only the
        cluster still unanswered, its first answer decides."""
        if self.settings.value(HIDE_KEY, False, type=bool):
            return
        if not self.folder_done or not self.plot_done:
            self.show()
        elif self._cluster == "unknown":
            self._waiting = True
        elif not self.cluster_done:
            self.show()

    def show(self) -> None:
        """One non-modal window: asking again brings the open one to the front."""
        self._waiting = False
        if self.dialog is None:
            hidden = self.settings.value(HIDE_KEY, False, type=bool)
            dialog = WelcomeDialog(self.window.theme, hidden, self.window)
            dialog.hide_toggled.connect(self._set_hidden)
            dialog.shortcuts_requested.connect(self.window.help.show_shortcuts)
            dialog.finished.connect(self._on_closed)
            self.dialog = dialog
            self.refresh()
            dialog.show()
        else:
            self.dialog.raise_()
            self.dialog.activateWindow()
        self.window.activity.welcome_button.setChecked(True)

    def show_tree(self) -> None:
        """ "Mostrar": the window goes and the focus is on the folder tree."""
        self.close_dialog()
        self.window.activateWindow()
        self.window.focus_areas.focus_tree()

    def close_dialog(self) -> bool:
        """Also the main window closing: nothing here to lose."""
        dialog = self.dialog
        return dialog is None or dialog.close()

    def _set_hidden(self, hidden: bool) -> None:
        self.settings.setValue(HIDE_KEY, hidden)

    def _on_closed(self, _result: int) -> None:
        self.dialog = None
        self.window.activity.welcome_button.setChecked(False)
