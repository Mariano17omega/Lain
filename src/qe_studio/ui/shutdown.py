"""Closing the main window (spec 27-5).

``MainWindow.closeEvent`` asks the open dialogs first (``close_dialogs``: the "Criar cálculo"
window keeps what was typed until the user says so), then ``run_shutdown`` hides the window and
runs the steps of ``steps_for`` inside one budget (``TOTAL_MS``), so a slow disk or cluster never
leaves a frozen window on screen. Every step gets the milliseconds it may take and says whether it
finished in time; the ones that did not are logged. No step is skipped: with the budget gone a step
gets 0 ms and does only its non-blocking part, and the state of the user (``estado``) is written
whatever happened before. Figure exports are the exception to the budget: they are never cut short
before their own deadline (``EXPORT_WAIT_MS``: no half-written file), and the time they take is not
charged to it.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, NamedTuple

from ..core.sync import mux
from .plot.plot_export import EXPORT_WAIT_MS

if TYPE_CHECKING:
    from .main_window import MainWindow

log = logging.getLogger(__name__)

TOTAL_MS = 8000  # all the steps together, exports aside
SYNC_MS = 2000  # a running pull or push, then it is killed
SSH_MS = 1000  # stopping the shared ssh connections: local sockets only
DETECTION_MS = 2000
GRID_MS = 1000


class Step(NamedTuple):
    name: str
    run: Callable[[int], bool | None]  # given the ms it may take; False: it did not finish in time
    cap_ms: int | None = None  # its share of the budget never goes above this
    own_budget: bool = False  # waits ``cap_ms`` whatever is left, and is not charged to the total


class ShutdownReport(NamedTuple):
    elapsed_ms: int
    ok: list[str]
    late: list[str]  # steps that overran their time or raised


class ShutdownSequence:
    def __init__(
        self,
        steps: list[Step],
        total_ms: int = TOTAL_MS,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.steps, self.total_ms, self._clock = steps, total_ms, clock

    def run(self) -> ShutdownReport:
        start = self._clock()
        free = 0.0  # seconds spent in steps with their own budget
        ok: list[str] = []
        late: list[str] = []
        for step in self.steps:
            left = max(0, int(self.total_ms - (self._clock() - start - free) * 1000))
            if step.own_budget and step.cap_ms is not None:
                ms = step.cap_ms
            else:
                ms = left if step.cap_ms is None else min(step.cap_ms, left)
            began = self._clock()
            try:
                finished = step.run(ms) is not False
            except Exception:  # the steps after it still have to run (the user's state above all)
                log.exception("shutdown: %s failed", step.name)
                finished = False
            if step.own_budget:
                free += self._clock() - began
            if finished:
                ok.append(step.name)
            else:
                late.append(step.name)
                log.warning("shutdown: %s did not finish in %d ms", step.name, ms)
        elapsed = int((self._clock() - start) * 1000)
        log.info("shutdown: %d ms; ok: %s; late: %s", elapsed, ok, late or "none")
        return ShutdownReport(elapsed, ok, late)


def steps_for(window: MainWindow) -> list[Step]:
    """The steps of closing ``window``, in order (cancel, sync, ssh, exports, ``.plot``, 3D views,
    summaries, state, workers)."""

    def cancel(_ms: int) -> None:
        window.plot_workflow.cancel_loads()
        window.workspace.cancel_loads()
        window.grids.cancel()
        window.gallery.cancel()  # scans, thumbnails and the selection's loads (spec 135)
        window.derive.cancel()
        window.command_palette.cancel()
        window.project.cancel()
        window.structure3d.cancel()
        window.adsorption.cancel()
        window.convert.cancel()
        window.project_export.cancel()  # LaTeX is stopped, nothing reaches the destination (146)
        window.jobs.cancel()  # the query's ssh is killed (spec 64 R6.5)
        window.remote.cancel()  # the listings' ssh too (spec 65 R6)
        window.job_actions.cancel()  # a submission's ssh as well (spec 69 R4.6), or a mv (84)
        window.run_history.cancel()  # an evaluation's listing and copy (spec 118 R7.1)

    def close_ssh(ms: int) -> bool:
        # Even with multiplex off: only this process's masters (one opened before a reload).
        return mux.close_all(window.config.sync.ssh_binary, ms / 1000)

    def save_state(_ms: int) -> None:
        window.navigation.shutdown()
        window.settings.setValue("explorer/last_folder", str(window.current_folder()))
        window.settings.setValue("ui/theme", window.theme.mode)
        window.settings.sync()

    return [
        Step("cancelar", cancel),
        Step("sync", window.sync.shutdown, cap_ms=SYNC_MS),
        # the masters of the shared ssh connection (spec 72): no rsync uses them any more
        Step("ssh", close_ssh, cap_ms=SSH_MS),
        Step("exportações", window.plot_workflow.shutdown, cap_ms=EXPORT_WAIT_MS, own_budget=True),
        Step(".plot", window.plot_settings.close),
        # the views of the 3D windows ``close_dialogs`` closed, queued for writing (spec 47 R3)
        Step("vistas 3D", window.structure3d.shutdown),
        # the "Salvar resumo" files being written (spec 110)
        Step("resumos", window.summary_export.shutdown),
        Step("conversões", window.convert.shutdown),  # the converted input (spec 144)
        # the cancelled export of the project ends and removes its temporary folder (spec 146)
        Step("exportar projeto", window.project_export.shutdown),
        # the thumbnail being written (spec 135)
        Step("miniaturas", window.gallery.shutdown),
        # the files of the panel's buttons, "Salvar grandezas" (spec 122)
        Step("ações do painel", window.panel_actions.shutdown),
        Step("estado", save_state),
        Step("detecção", window.service.shutdown, cap_ms=DETECTION_MS),
        # last: the panels' filters stop (``current_folder`` needs them above)
        Step("grade", window.files.shutdown, cap_ms=GRID_MS),
        Step("árvore", lambda _ms: window.explorer.shutdown()),
    ]


def close_dialogs(window: MainWindow) -> bool:
    """Close the non-modal dialogs before anything is shut down; False when one stays open.

    The one that can refuse comes first: when the user keeps it, the others are not touched; the 3D
    windows (spec 43) last.
    """
    dialogs = (
        window.calc_create,
        window.grids,
        window.help,
        window.welcome,  # "Primeiros passos" (spec 131)
        window.adsorption,
        window.convert,  # the two conversion windows (spec 144)
        window.project_export,  # an export under way is cancelled (spec 146)
        window.run_history,  # "Detalhes…" of the run history (spec 119)
        window.structure3d,
    )
    return all(c.close_dialog() for c in dialogs)


def run_shutdown(window: MainWindow) -> ShutdownReport:
    """Save the layout, hide the window and run the steps; the report is what did not finish."""
    window.panel_layout.save()  # the geometry is read while the window is still on screen
    window.hide()  # nothing looks frozen while the steps wait
    return ShutdownSequence(steps_for(window)).run()
