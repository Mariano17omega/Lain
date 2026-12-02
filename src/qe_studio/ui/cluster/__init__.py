"""The cluster mode, its queue and the sync (PRD §5, specs 64–72).

- ``remote_controller``: the cluster's folders and files in the panels, on a red background
  (spec 65).
- ``remote_plot``: plotting a cluster folder through its ``tmp_remote/`` copy (spec 66).
- ``sync_coordinator``: pull and push from the window: password, preview, report.
- ``jobs_controller``: the jobs on the top bar and the queue popup (spec 64).
- ``job_actions``: "Submeter…" on a ``.qsub`` (spec 69); ``job_cancel``: "Cancelar simulação…"
  (spec 70); ``remote_trash``: "Apagar…" (spec 84).
- ``remote_terminal``: "Abrir terminal aqui" and "Abrir no cluster", a terminal of the user's own
  logged in to the cluster (spec 116).
- ``run_history``: the run history kept up to date with every answer of the queue (spec 118), and
  its "Histórico" page in the left panel with its menu (spec 119); ``run_folder``: a click on a row
  opens its folder in the current mode.

Their widgets are in ``ui/widgets/cluster``. ``cluster_controllers`` builds the ones the main window
only creates (``main_window.py`` has no room for a line each).
"""

from __future__ import annotations

from .job_actions import JobActionsController
from .job_cancel import JobCancelController
from .remote_terminal import RemoteTerminalController
from .remote_trash import RemoteTrashController
from .run_history import RunHistoryController

__all__ = ["RunHistoryController", "cluster_controllers"]


def cluster_controllers(
    window,
) -> tuple[
    JobActionsController, JobCancelController, RemoteTrashController, RemoteTerminalController
]:
    """The menu items of the cluster mode, in this order: their hooks go into the menu in it
    (``remote_terminal`` last, at its end). ``window.job_actions`` is set first: the others read it
    (its pool, its password). ``window.run_history`` (specs 118, 119) is set here too: it
    has no item in this menu, only ``window.jobs.fetched`` and its page of the left panel."""
    window.job_actions = JobActionsController.for_window(window)
    window.run_history = RunHistoryController.for_window(window)
    return (
        window.job_actions,
        JobCancelController.for_window(window),
        RemoteTrashController.for_window(window),
        RemoteTerminalController.for_window(window),
    )
