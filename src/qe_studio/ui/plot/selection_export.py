"""Exporting the figures selected in the "Gráficos" tab (spec 135 R4): the exported ones, each into
the ``plots/`` of its folder, with one overwrite question.

A figure open in a tab is exported as it is there (unsaved edits too); the others are loaded off the
GUI thread, as a grid's cells are.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QObject, pyqtSignal

from ...core.calculations import DetectionResult, figure_parent
from ...core.calculations.base import LoadError
from ...core.config import AppConfig
from ...core.detection import FigureTarget
from ...core.plotting.gallery import FolderFigures
from ...core.plotting.session import PlotSession, build_session, load_plot, target_key
from ...core.tasks import TaskGroup
from ...i18n import _, ngettext

if TYPE_CHECKING:
    from .plot_workflow import PlotWorkflow

log = logging.getLogger(__name__)
BUSY = "selection"


@dataclass
class _Batch:
    missing: int  # selected but never generated
    order: list[str] = field(default_factory=list)  # task keys, as selected
    waiting: set[str] = field(default_factory=set)
    sessions: dict[str, PlotSession] = field(default_factory=dict)
    loaded: dict[str, tuple[DetectionResult, Any]] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


class SelectionExport(QObject):
    prepared = pyqtSignal(object)  # PlotSession just loaded (it gets a thumbnail)

    def __init__(
        self,
        workflow: PlotWorkflow,
        config: Callable[[], AppConfig],
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.workflow, self._config = workflow, config
        self._tasks = TaskGroup()
        self._batch: _Batch | None = None

    @property
    def busy(self) -> bool:
        return self._batch is not None

    def start(self, picks: list[tuple[FolderFigures, str]]) -> None:
        workflow = self.workflow
        if self._batch is not None:
            return
        generated = [
            (data, kind)
            for data, kind in picks
            if any(e.kind == kind and e.exported for e in data.figures())
        ]
        if not generated:
            message = _("Nenhuma das figuras selecionadas foi gerada ainda.")
            workflow.message.emit(message, "warning", 5000)
            return
        log.info("action: export %d selected figures", len(generated))
        batch = self._batch = _Batch(len(picks) - len(generated))
        workflow.stores.set_root(self._config().paths.local_root)
        previews = workflow.tabs.previews
        open_now = {
            (s.folder, s.kind): s
            for view in workflow.tabs.views()
            for s in view.sessions
            if not s.composite and s.key not in previews
        }
        for data, kind in generated:
            key = f"{BUSY}:{kind}:{data.folder}"
            batch.order.append(key)
            if session := open_now.get((data.folder, kind)):
                batch.sessions[key] = session
                continue
            batch.waiting.add(key)
            self._load(key, data, kind)
        if batch.waiting:
            workflow.busy.begin(BUSY, _("Preparando a exportação…"))
        self._finish_if_done()

    def cancel(self) -> None:
        self._tasks.cancel_all()
        if self._batch is not None:
            for key in self._batch.waiting:
                self.workflow.settings.cancel_read(key)
            self.workflow.busy.end(BUSY)
            self._batch = None

    def _load(self, key: str, data: FolderFigures, kind: str) -> None:
        sniff = self.workflow.service.sniff_cache.sniff
        target: DetectionResult | FigureTarget = data.results[kind]
        if figure_parent(kind) is not None:
            target = FigureTarget(Path(data.folder), kind, None, sniff, self.workflow.memory)
        self.workflow.settings.flush(target_key(target))  # before the read of its .plot
        self._tasks.submit(
            key, load_plot, target, sniff, on_done=self._on_data, on_error=self._on_failed
        )

    def _on_data(self, key: str, loaded: tuple[DetectionResult, Any]) -> None:
        if self._batch is None:
            return
        self._batch.loaded[key] = loaded
        result = loaded[0]
        self.workflow.settings.read(
            key, result.folder, result.kind, on_done=self._on_stored, on_error=self._on_failed
        )

    def _on_stored(self, key: str, stored: tuple[dict[str, Any] | None, list[str]]) -> None:
        batch = self._batch
        if batch is None:
            return
        result, dataset = batch.loaded.pop(key)
        session, _warnings = build_session(
            result,
            dataset,
            self._config(),
            stored,
            self.workflow.memory,
            stores=self.workflow.stores,
        )
        batch.sessions[key] = session
        self.prepared.emit(session)
        batch.waiting.discard(key)
        self._finish_if_done()

    def _on_failed(self, key: str, error: Exception) -> None:
        batch = self._batch
        if batch is None:
            return
        if not isinstance(error, LoadError):
            log.error("export: loading a selected figure failed", exc_info=error)
        log.warning("export: %s: %s", key, error)
        batch.errors.append(str(error))
        batch.waiting.discard(key)
        self._finish_if_done()

    def _finish_if_done(self) -> None:
        batch = self._batch
        if batch is None or batch.waiting:
            return
        self._batch = None
        workflow = self.workflow
        workflow.busy.end(BUSY)
        note = ""
        if batch.errors:
            text = ngettext(
                "{n} figura não pôde ser lida: {reason}",
                "{n} figuras não puderam ser lidas: {reason}",
                len(batch.errors),
            )
            note = text.format(n=len(batch.errors), reason=batch.errors[0])
        sessions = [batch.sessions[key] for key in batch.order if key in batch.sessions]
        if sessions:
            workflow.exporter.export_many(sessions, missing=batch.missing, note=note)
        elif note:
            workflow.message.emit(note, "warning", 8000)
