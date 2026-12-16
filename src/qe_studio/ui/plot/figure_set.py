"""The figures of a result with several (a Wannier90 run, spec 114 R3, R4): what "Gerar gráfico" does
with it instead of one plot.

1. In a worker: the sources of the folder (``fingerprint.md``, the user's choices kept in ``.lain/``)
   and whether it is a surface (``figure_sources.plan_sources``); no ``.win`` or transport grid:
   one message, nothing opens.
2. A source still unknown (and not left empty before): the dialog "Pastas do Wannier90", once. Its
   answer goes to ``FolderMemory``, never to ``fingerprint.md``. "Cancelar": nothing opens.
3. In a worker: the dataset, read once for every figure (its load cache): a file that cannot be read
   is one message instead of eleven.
4. The figures that can open (the thermo_pw folder is needed for κ_L and ZT total), all in the one
   tab of the folder (spec 134, ``FigureTabs``): all of them, or those the dialog "Quais gráficos?"
   returns when ``plot.ask_figures`` is on; with the tab already open, only the one it shows. Each
   goes through the usual load (``FigureTarget``), the figure the tab is to show first.
5. When the last has arrived, they are exported together (one overwrite question) if "Gerar gráfico"
   exports, and the ones left out are said.

The panel's "Pastas do Wannier90…" (``edit_sources``) runs the same steps with the dialog always
shown, then redoes the generated figures of the folder and those the new sources make possible.
It only orchestrates: the decisions are ``core`` and ``PlotWorkflow`` loads.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QObject, QSettings, QTimer, pyqtSignal
from PyQt6.QtWidgets import QMessageBox, QWidget

from ...core.calculations import DetectionResult, figure_parent, module_for
from ...core.calculations.base import CalculationModule, LoadError
from ...core.calculations.wannier90.figure_sources import (
    SourcePlan,
    available_figures,
    figure_reasons,
    plan_sources,
    skipped_message,
)
from ...core.config import AppConfig
from ...core.detection import FigureTarget
from ...core.plotting.figure_list import FigureList
from ...core.plotting.session import PlotSession, load_plot, plot_key
from ...core.qe.wannier90.sources import Sources
from ...core.tasks import TaskGroup
from ...i18n import _
from ..dialogs.choose_figures import ask_figures
from ..dialogs.wannier_sources import ask_wannier_sources

if TYPE_CHECKING:
    from .plot_workflow import PlotWorkflow

log = logging.getLogger(__name__)
FIGURES_KEY = "plot/figures"  # QSettings: <kind of the module> → the kinds last chosen, by commas


@dataclass
class _Request:
    result: DetectionResult
    parent: CalculationModule[Any, Any]
    auto_export: bool
    edit: bool  # the panel's button: the dialog always, then the open figures are redone
    only: str | None = None  # one figure asked for by itself (a thumbnail, spec 135 R4)
    plan: SourcePlan | None = None
    sources: Sources | None = None
    before: set[str] = field(default_factory=set)  # the figures that could open before the dialog


@dataclass
class _Batch:
    """The figures of one folder asked for together, until the last has arrived."""

    waiting: set[str]  # plot keys still loading
    auto_export: bool
    note: str  # what to say of the figures left out
    sessions: list[PlotSession] = field(default_factory=list)


class FigureSetController(QObject):
    sources_changed = pyqtSignal(Path)  # the folder whose other folders were just chosen

    def __init__(
        self,
        workflow: PlotWorkflow,
        dialog_parent: QWidget,
        config: Callable[[], AppConfig],
    ):
        super().__init__(workflow)
        self.workflow, self._dialog_parent, self._config = workflow, dialog_parent, config
        self._tasks = TaskGroup()  # by folder: the plan, then the dataset
        self._pending: dict[str, _Request] = {}
        self._batches: dict[str, _Batch] = {}  # by folder
        workflow.plot_ready.connect(self._on_ready)
        workflow.plot_dropped.connect(self._on_dropped)

    # -- entry points ---------------------------------------------------------------------------
    def take(self, result: DetectionResult, auto_export: bool) -> None:
        """ "Gerar gráfico" on a result whose module lists ``figures``."""
        self._start(result, result.module, auto_export, edit=False)

    def edit_sources(self) -> None:
        """The panel's "Pastas do Wannier90…": the dialog, then the figures redone."""
        session = self.workflow.params.session
        parent = figure_parent(session.kind) if session is not None else None
        if session is None or parent is None:
            return
        self._start(session.result, parent, False, edit=True)

    def open_figure(self, result: DetectionResult, kind: str) -> None:
        """A thumbnail of a folder without its tab (spec 135 R4): the same steps, for ``kind``
        alone, without exporting."""
        self._start(result, result.module, False, edit=False, only=kind)

    def cancel(self) -> None:
        """Window close: the answers still pending are not wanted any more."""
        self._tasks.cancel_all()
        for key in self._pending:
            self.workflow.busy.end(f"figures:{key}")
        self._pending.clear()
        self._batches.clear()

    def forget(self, folder: Path) -> None:
        """The tab of ``folder`` is closing: what is still being read for it opens nothing, and a
        batch still loading exports nothing (the tab may close because the folder is being
        renamed: writing then would bring the old one back)."""
        key = str(folder)
        self._batches.pop(key, None)
        if self._pending.pop(key, None) is not None:
            self._tasks.cancel(key)
            self.workflow.busy.end(f"figures:{key}")

    # -- steps ------------------------------------------------------------------------------------
    def _start(
        self,
        result: DetectionResult,
        parent: CalculationModule[Any, Any],
        auto_export: bool,
        edit: bool,
        only: str | None = None,
    ) -> None:
        key = str(result.folder)
        self._pending[key] = _Request(result, parent, auto_export, edit, only)
        self.workflow.busy.begin(f"figures:{key}", _("Lendo as pastas do cálculo…"))
        memory = self.workflow.memory
        self._tasks.submit(
            key, plan_sources, result, memory, on_done=self._on_plan, on_error=self._on_failed
        )

    def _on_plan(self, key: str, plan: SourcePlan) -> None:
        request = self._pending.get(key)
        if request is None:
            return
        request.plan = plan
        if request.edit or plan.asking or plan.must_ask_2d:
            self.workflow.busy.end(f"figures:{key}")
            # Not in the task's callback: the dialog runs its own workers.
            QTimer.singleShot(0, partial(self._ask, key))
        else:
            request.sources = plan.sources
            self._load_data(key, request)

    def _ask(self, key: str) -> None:
        request = self._pending.get(key)
        if request is None or request.plan is None:
            return
        plan = request.plan
        request.before = _openable(request.parent, plan.sources)
        answer = ask_wannier_sources(self._dialog_parent, plan, self.workflow.theme)
        if answer is None:
            self._pending.pop(key, None)
            log.info("action: sources of %s: cancelled", plan.folder)
            return
        self.workflow.memory.set_sources(plan.folder, answer.chosen, answer.declined)
        if answer.use_2d is not None:
            self.workflow.memory.set_use_2d(plan.folder, answer.use_2d)
        log.info(
            "action: sources of %s: chosen %s, left empty %s, 2D approximation %s",
            plan.folder,
            ", ".join(sorted(answer.chosen)) or "-",
            ", ".join(sorted(answer.declined)) or "-",
            {True: "on", False: "off", None: "-"}[answer.use_2d],
        )
        request.sources = answer.sources
        self.sources_changed.emit(plan.folder)
        self.workflow.busy.begin(f"figures:{key}", _("Carregando os dados…"))
        self._load_data(key, request)

    def _load_data(self, key: str, request: _Request) -> None:
        """The dataset, once, before any tab: the figures then take it from the cache."""
        first = request.parent.figures[0]
        target = self._target(request, first)
        sniff = self.workflow.service.sniff_cache.sniff
        self._tasks.submit(
            key, load_plot, target, sniff, on_done=self._on_data, on_error=self._on_failed
        )

    def _on_data(self, key: str, _loaded: object) -> None:
        request = self._pending.pop(key, None)
        self.workflow.busy.end(f"figures:{key}")
        if request is not None and request.sources is not None:
            self._open(request, request.sources)

    def _on_failed(self, key: str, error: Exception) -> None:
        if self._pending.pop(key, None) is None:
            return
        self.workflow.busy.end(f"figures:{key}")
        if isinstance(error, LoadError):
            text = str(error)
        else:  # parsing errors must reach the user, not kill the worker
            log.error("plot: figures of %s failed", key, exc_info=error)
            text = f"{type(error).__name__}: {error}"
        self.workflow.message.emit(_("Falha ao carregar os dados do gráfico."), "error", 8000)
        QMessageBox.warning(self._dialog_parent, _("Não foi possível gerar o gráfico"), text)
        self.workflow.plot_failed.emit(text)

    # -- the figures ------------------------------------------------------------------------------
    def _open(self, request: _Request, sources: Sources) -> None:
        parent, folder = request.parent, request.result.folder
        figures = available_figures(parent, sources)
        possible = [kind for kind, reason in figures if not reason]
        skipped = [(kind, reason) for kind, reason in figures if reason]
        tabs = self.workflow.figure_tabs
        view = tabs.view_for(folder, parent.kind)
        if request.only is not None:
            kinds = [k for k in possible if k == request.only]
            skipped = [f for f in skipped if f[0] == request.only]
        elif request.edit:  # the tab's figures again, and those that could not open before
            shown = set(view.generated) if view is not None else set()
            kinds = [k for k in possible if k in shown or k not in request.before]
            skipped = []
        elif view is not None:  # the tab is open: only the figure it shows (spec 134 R2)
            kinds = [k for k in possible if k == view.session.kind]
            skipped = [f for f in skipped if f[0] == view.session.kind]
        elif self._config().plot.ask_figures:
            chosen = self._ask_figures(parent, figures, possible)
            if chosen is None:
                log.info("action: figures of %s: cancelled", folder)
                return
            kinds = chosen
        else:
            kinds = possible
        log.info("plot: figures of %s: %s", folder, ", ".join(kinds) or "-")
        wanted = request.only or (view.session.kind if view is not None else None)
        if wanted is None:
            last = self.workflow.memory.last_figure(folder)
            wanted = FigureList.of(parent).opening(kinds, last)
        tabs.expect(folder, parent.kind, sources, figure_reasons(parent, sources), wanted)
        note = skipped_message(skipped)
        if not kinds:
            if note:
                self.workflow.message.emit(note, "warning", 8000)
            return
        waiting = {plot_key(str(folder), k) for k in kinds}
        auto_export = request.auto_export
        if previous := self._batches.get(str(folder)):  # asked again while loading: one batch
            waiting |= previous.waiting
            auto_export = auto_export or previous.auto_export
        self._batches[str(folder)] = _Batch(waiting, auto_export, note)
        for kind in sorted(kinds, key=lambda k: k != wanted):  # the one to show first
            self.workflow.load(self._target(request, kind, sources), auto_export=False)

    def _ask_figures(
        self,
        parent: CalculationModule[Any, Any],
        figures: list[tuple[str, str]],
        possible: list[str],
    ) -> list[str] | None:
        settings = self.workflow.params.settings or QSettings()
        name = f"{FIGURES_KEY}/{parent.kind}"
        stored = settings.value(name, None)
        last = [k for k in str(stored).split(",") if k] if stored is not None else possible
        rows = [(kind, module_for(kind).display_name, reason) for kind, reason in figures]
        chosen = ask_figures(self._dialog_parent, rows, last)
        if chosen is not None:
            settings.setValue(name, ",".join(chosen))
        return chosen

    def _target(self, request: _Request, kind: str, sources: Sources | None = None) -> FigureTarget:
        sniff = self.workflow.service.sniff_cache.sniff
        chosen = sources if sources is not None else request.sources
        return FigureTarget(request.result.folder, kind, chosen, sniff, self.workflow.memory)

    def _on_ready(self, session: PlotSession) -> None:
        batch = self._batches.get(str(session.folder))
        if batch is not None and session.key in batch.waiting:
            batch.sessions.append(session)
            self._arrived(str(session.folder), session.key)

    def _on_dropped(self, key: str) -> None:
        """A figure of a batch failed or was cancelled: the others do not wait for it."""
        for folder, batch in list(self._batches.items()):
            if key in batch.waiting:
                self._arrived(folder, key)

    def _arrived(self, folder: str, key: str) -> None:
        """The batch ends with its last figure: exported together, then what was left out is said
        (after the figures' own messages)."""
        batch = self._batches[folder]
        batch.waiting.discard(key)
        if batch.waiting:
            return
        del self._batches[folder]
        if batch.auto_export and batch.sessions:
            self.workflow.exporter.export_many(batch.sessions, note=batch.note)
        elif batch.note:
            self.workflow.message.emit(batch.note, "warning", 8000)


def _openable(parent: CalculationModule[Any, Any], sources: Sources) -> set[str]:
    return {kind for kind, reason in available_figures(parent, sources) if not reason}
