"""The dialog "Pastas do Wannier90" (spec 114 R3.2): the bands, PDOS and thermo_pw folders and the
bulk's SCF the figures of a Wannier90 run read, and the 2D layer's thermo_pw folder (spec 123).

Each row shows the path in use and where it came from (``fingerprint.md`` or a choice kept in
``.lain/``), with "Escolher…" and "Limpar". A path picked here is checked in a worker
(``figure_sources.check_source``, as "Criar cálculo" checks the same folders, spec 112); a wrong one
shows why and blocks "Plotar" until it is changed or cleared. The bulk's SCF and the layer's rows
only on a surface (``SourcePlan.rows``).

Interface only: the caller keeps the answer (``FolderMemory.set_sources``) and never writes
``fingerprint.md``. Modal: read after ``exec()``, then ``deleteLater()``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...core.calc_create.folders import FolderInputError
from ...core.calculations.wannier90.figure_sources import (
    CHOSEN,
    FINGERPRINT,
    SourcePlan,
    SourceRow,
    check_source,
)
from ...core.qe.wannier90.sources import Sources
from ...i18n import _
from ..theme.scale import scaled
from ..widgets.common import set_variant
from .calc_create.labels import show_message
from .calc_create.read_field import ReadField

ORIGINS = {FINGERPRINT: _("do fingerprint.md"), CHOSEN: _("escolhida antes")}


def choose_path(parent: QWidget, row: SourceRow, start: Path) -> Path | None:
    """The file dialog of a row (tests replace it here)."""
    if row.is_file:
        path, __ = QFileDialog.getOpenFileName(parent, row.label, str(start))
    else:
        path = QFileDialog.getExistingDirectory(parent, row.label, str(start))
    return Path(path) if path else None


class SourceField(ReadField):
    """One row: the path, checked in a worker when picked; a known one is shown as it is."""

    _expected = (FolderInputError,)

    def __init__(self, row: SourceRow, start: Path, parent: QWidget | None = None):
        super().__init__(start, True, row.label, "", parent)
        self.row = row
        self.edit.setPlaceholderText(_("Nenhuma pasta") if not row.is_file else _("Nenhum arquivo"))
        self.reading_text = _("Conferindo…")
        self.origin = ""  # FINGERPRINT | CHOSEN for a path known before the dialog

    def show_known(self, path: Path, origin: str) -> None:
        self._value, self._path, self.origin = path, path, origin
        self.edit.setText(str(path))
        self.clear_button.setEnabled(True)
        show_message(self.hint, ORIGINS.get(origin, ""), "hint")

    def set_path(self, path: Path) -> None:
        self.origin = ""
        show_message(self.hint, "")
        super().set_path(path)

    def clear(self) -> None:
        self.origin = ""
        show_message(self.hint, "")
        super().clear()

    @property
    def wrong(self) -> bool:
        """A path was picked and refused: "Plotar" waits until it is changed or cleared."""
        return self._path is not None and self._value is None and not self.reading

    def _choose(self, start: Path) -> Path | None:
        return choose_path(self, self.row, start)

    def _read(self, path: Path) -> Path:
        message = check_source(self.row.key, path)
        if message:
            raise FolderInputError(message)
        return path

    def _failure(self, exc: BaseException) -> str:
        return _("Não foi possível ler {name}: {error}").format(name=self._path, error=exc)


@dataclass(frozen=True)
class SourcesAnswer:
    sources: Sources  # what the figures read
    chosen: dict[str, Path]  # the user's paths (kept in ``.lain/``), over ``fingerprint.md``
    declined: frozenset[str]  # rows left empty: not asked for again


class WannierSourcesDialog(QDialog):
    def __init__(self, plan: SourcePlan, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(_("Pastas do Wannier90"))
        self.setModal(True)  # no WA_DeleteOnClose: the answer is read after ``exec``
        self.setMinimumWidth(scaled(620))
        self.plan = plan
        self.answer: SourcesAnswer | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(set_variant(QLabel(_("Pastas do Wannier90")), "dialogTitle"))
        text = QLabel(
            _(
                "Os gráficos de {name} leem estas pastas. As escolhidas aqui ficam guardadas no "
                "Lain (o fingerprint.md não é alterado); uma linha vazia não é perguntada de novo. "
                "Sem a pasta do thermo_pw, κ_L e ZT total não são gerados."
            ).format(name=plan.folder.name)
        )
        text.setWordWrap(True)
        layout.addWidget(set_variant(text, "dialogText"))
        known = plan.sources.mapping()
        self.fields: dict[str, SourceField] = {}
        for row in plan.rows:
            field = SourceField(row, plan.folder.parent, self)
            if row.key in known:
                field.show_known(known[row.key], plan.resolved.origins.get(row.key, ""))
            field.changed.connect(self._update)
            field.started.connect(self._update)
            layout.addWidget(set_variant(QLabel(row.label), "fieldLabel"))
            layout.addWidget(field)
            self.fields[row.key] = field
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton(_("Cancelar"))
        cancel.clicked.connect(self.reject)
        self.plot_button = set_variant(QPushButton(_("Plotar")), "primary")
        self.plot_button.setDefault(True)
        self.plot_button.clicked.connect(self._plot)
        buttons.addWidget(cancel)
        buttons.addWidget(self.plot_button)
        layout.addLayout(buttons)
        self._update()

    def _update(self) -> None:
        waiting = any(field.reading or field.wrong for field in self.fields.values())
        self.plot_button.setEnabled(not waiting)

    def _plot(self) -> None:
        self.answer = self._answer()
        self.accept()

    def _answer(self) -> SourcesAnswer:
        plan = self.plan
        known, origins = plan.sources.mapping(), plan.resolved.origins
        chosen: dict[str, Path] = {}
        declined: set[str] = set()
        used: dict[str, Path] = {}
        for key, field in self.fields.items():
            path = field.value()
            if path is None:
                declined.add(key)
                continue
            used[key] = path
            if field.origin != FINGERPRINT:  # picked now, or kept from before
                chosen[key] = path
        for key, path in known.items():  # a row not shown keeps what it had
            if key not in self.fields:
                used[key] = path
                if origins.get(key) == CHOSEN:
                    chosen[key] = path
        declined |= {k for k in plan.resolved.declined if k not in self.fields}
        return SourcesAnswer(
            Sources.from_mapping(used, plan.sources.warnings), chosen, frozenset(declined)
        )

    def done(self, result: int) -> None:
        for field in self.fields.values():
            field.shutdown()
        super().done(result)


def ask_wannier_sources(parent: QWidget, plan: SourcePlan) -> SourcesAnswer | None:
    """The sources the user confirmed with "Plotar"; None for "Cancelar"."""
    dialog = WannierSourcesDialog(plan, parent)
    dialog.exec()
    answer = dialog.answer
    dialog.deleteLater()
    return answer
