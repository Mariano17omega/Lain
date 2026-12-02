"""The figures of a result with several (a Wannier90 run, spec 114 R3, R4): what "Gerar gráfico" does
with it instead of one plot.

1. In a worker: the sources of the folder (``fingerprint.md``, the user's choices kept in ``.lain/``)
   and whether it is a surface (``figure_sources.plan_sources``); no ``.win`` or transport grid:
   one message, nothing opens.
2. A source still unknown (and not left empty before): the dialog "Pastas do Wannier90", once. Its
   answer goes to ``FolderMemory``, never to ``fingerprint.md``. "Cancelar": nothing opens.
3. In a worker: the dataset, read once for every figure (its load cache): a file that cannot be read
   is one message instead of eleven.
4. The figures that can open (the thermo_pw folder is needed for κ_L and ZT total): the one chosen
   in the panel's "Tipo de gráfico" (``FolderMemory.figure_choice``, spec 121), else all of them, or
   those the dialog "Quais gráficos?" returns when ``plot.ask_figures`` is on; each through the usual
   load (``FigureTarget``), with the "Gerar gráfico"'s export. The ones left out are said in the bar
   once the others are shown.

The panel's "Pastas do Wannier90…" (``edit_sources``) runs the same steps with the dialog always
shown, then redoes the open figures of the folder and opens those the new sources make possible.
It only orchestrates: the decisions are ``core`` and ``PlotWorkflow`` opens the tabs.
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
    chosen_figures,
    plan_sources,
    skipped_message,
)
from ...core.config import AppConfig
from ...core.detection import FigureTarget
from ...core.plotting.session import PlotSession, load_plot, plot_key
from ...core.qe.wannier90.sources import Sources
from ...core.tasks import TaskGroup
from ...i18n import _
from ..dialogs.choose_figures import ask_figures
from ..dialogs.wannier_sources import ask_wannier_sources
from ..widgets.plot.plot_view import PlotView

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
    plan: SourcePlan | None = None
    sources: Sources | None = None
    before: set[str] = field(default_factory=set)  # the figures that could open before the dialog


class FigureSetController(QObject):
    sources_changed = pyqtSignal()  # the dialog "Pastas do Wannier90" kept an answer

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
        self._batches: dict[str, set[str]] = {}  # message → plot keys still to be shown
        workflow.plot_ready.connect(self._on_ready)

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

    def cancel(self) -> None:
        """Window close: the answers still pending are not wanted any more."""
        self._tasks.cancel_all()
        for key in self._pending:
            self.workflow.busy.end(f"figures:{key}")
        self._pending.clear()

    # -- steps ------------------------------------------------------------------------------------
    def _start(
        self,
        result: DetectionResult,
        parent: CalculationModule[Any, Any],
        auto_export: bool,
        edit: bool,
    ) -> None:
        key = str(result.folder)
        self._pending[key] = _Request(result, parent, auto_export, edit)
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
        if request.edit or plan.asking:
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
        answer = ask_wannier_sources(self._dialog_parent, plan)
        if answer is None:
            self._pending.pop(key, None)
            log.info("action: sources of %s: cancelled", plan.folder)
            return
        self.workflow.memory.set_sources(plan.folder, answer.chosen, answer.declined)
        self.sources_changed.emit()
        log.info(
            "action: sources of %s: chosen %s, left empty %s",
            plan.folder,
            ", ".join(sorted(answer.chosen)) or "-",
            ", ".join(sorted(answer.declined)) or "-",
        )
        request.sources = answer.sources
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
        figures = available_figures(request.parent, sources)
        folder = request.result.folder
        choice = None if request.edit else self.workflow.memory.figure_choice(folder)
        possible, skipped = chosen_figures(figures, choice)
        if request.edit:
            shown = self._open_kinds(folder, request.parent)
            kinds = [k for k in possible if k in shown or k not in request.before]
        elif choice is not None and any(kind == choice for kind, __ in figures):
            kinds = possible  # the panel's "Tipo de gráfico": that figure alone (spec 121)
        elif self._config().plot.ask_figures:
            chosen = self._ask_figures(request.parent, figures, possible)
            if chosen is None:
                log.info("action: figures of %s: cancelled", folder)
                return
            kinds = chosen
        else:
            kinds = possible
        log.info("plot: figures of %s: %s", folder, ", ".join(kinds) or "-")
        if skipped and not request.edit:
            message = skipped_message(skipped)
            if kinds:
                self._batches[message] = {plot_key(str(folder), k) for k in kinds}
            else:
                self.workflow.message.emit(message, "warning", 8000)
        for kind in kinds:
            self.workflow.load(self._target(request, kind, sources), request.auto_export)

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

    def _open_kinds(self, folder: Path, parent: CalculationModule[Any, Any]) -> set[str]:
        """The figures of ``parent`` open for ``folder``."""
        views = (w for _key, w in self.workflow.workspace.items() if isinstance(w, PlotView))
        return {
            view.session.kind
            for view in views
            if view.session.folder == folder and view.session.kind in parent.figures
        }

    def _on_ready(self, session: PlotSession) -> None:
        """The figures left out are said after the others are shown (each shown one has its own
        message in the bar)."""
        for message, keys in list(self._batches.items()):
            keys.discard(session.key)
            if not keys:
                del self._batches[message]
                self.workflow.message.emit(message, "warning", 8000)


def _openable(parent: CalculationModule[Any, Any], sources: Sources) -> set[str]:
    return {kind for kind, reason in available_figures(parent, sources) if not reason}
