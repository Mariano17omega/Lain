"""The line and the cards of the empty workspace (spec 131 R1): the selected folder is named when
it gives a plot, and a card runs its window action."""

from __future__ import annotations

from PyQt6.QtCore import QObject


class EmptyHintController(QObject):
    def __init__(self, window, parent: QObject | None = None):
        super().__init__(parent)
        self.window = window
        self.view = window.workspace.empty

    @classmethod
    def for_window(cls, window) -> EmptyHintController:
        controller = cls(window, parent=window)
        controller.view.requested.connect(controller.run)
        window.explorer.folder_selected.connect(controller.refresh)
        window.service.detected.connect(controller.refresh)
        window.first_run.refreshed.connect(controller.refresh)
        window.remote.mode_changed.connect(controller.refresh)
        return controller

    def bind_keys(self) -> None:
        """The key of each card, from its action (the menus exist by now)."""
        for action, card in self.view.cards.items():
            card.set_key(self.window._actions[action].shortcut().toString())

    def refresh(self, *_args) -> None:
        self.view.set_folder(self.plottable_folder())

    def plottable_folder(self) -> str | None:
        """The name of the selected folder when "Gerar gráfico" would plot it."""
        window = self.window
        # In the cluster mode Ctrl+G acts on the cluster's selection, not on the local folder.
        if window.remote.active or window.first_run.shown_state is not None:
            return None
        folder = window.current_folder()
        results = window.service.results(folder)  # None while a worker detects: ``detected`` says
        if not any(result.plottable for result in results or []):
            return None
        return folder.name or str(folder)

    def run(self, action: str) -> None:
        self.window._actions[action].trigger()
