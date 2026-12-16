"""The context menu of the run history panel (spec 119 R3, spec 137 R3): "Remover do histórico",
"Atualizar status" and, for one row, "Detalhes…" and the link of a failure ("Abrir {arquivo}"),
which reaches the file from the keyboard too. What each item does is the controller's
(``run_history.py``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtWidgets import QMenu

from ...core.remote.history.store import Run
from ...i18n import _
from ..widgets.shell.workspace_tabs import add_action

if TYPE_CHECKING:
    from .run_history import RunHistoryController


def history_menu(controller: RunHistoryController, runs: list[Run]) -> QMenu:
    """The menu of the selected ``runs`` (at least one), its parent the panel."""
    ids = [run.id for run in runs]
    menu = QMenu(controller.panel)
    menu.setToolTipsVisible(True)  # the reason of a disabled item
    add_action(menu, _("Remover do histórico"), lambda: controller.remove(ids))
    reason = controller.refresh_blocked()
    add_action(
        menu,
        _("Atualizar status"),
        lambda: controller.refresh(ids),
        enabled=not reason,
        tooltip=reason,
    )
    if len(runs) == 1:
        add_action(menu, _("Detalhes…"), lambda: controller.show_details(runs[0]))
        row = next((r for r in controller.panel.rows() if r.run.id == runs[0].id), None)
        if row is not None and row.link_text and (path := row.log) is not None:
            add_action(menu, row.link_text, lambda: controller.open_log(path))
    return menu
