"""The dialog "Pastas do Wannier90" (spec 114 R3.2): the bands, PDOS and thermo_pw folders and the
bulk's SCF the figures of a Wannier90 run read, and on a surface "Usar aproximação 2D" (spec 149).

Each row shows the path in use and where it came from (``fingerprint.md`` or a choice kept in
``.lain/``), with "Escolher…" and "Limpar". A path picked here is checked in a worker
(``figure_sources.check_source``, as "Criar cálculo" checks the same folders, spec 112); a wrong one
shows why and blocks "Plotar" until it is changed or cleared. The bulk's SCF row only on a surface
(``SourcePlan.rows``). The 2D box recommends itself while off; with the thermo_pw of a layer (vacuum)
it is checked and cannot be changed.

Interface only: the caller keeps the answer (``FolderMemory.set_sources``) and never writes
``fingerprint.md``. Modal: read after ``exec()``, then ``deleteLater()``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtWidgets import (
    QCheckBox,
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
    is_layer_run,
)
from ...core.calculations.wannier90.kappa_layer import only_2d, recommend_2d
from ...core.project.project_data import PROJECT_DATA_DIR
from ...core.qe.wannier90.sources import Sources
from ...i18n import _
from ..theme.manager import ThemeManager
from ..theme.scale import scaled
from ..widgets.callout import Callout
from ..widgets.common import set_variant
from .calc_create.labels import message_label, show_message
from .calc_create.read_field import ReadField

NO_THERMO_PW = _(
    "Sem ela: κ_L, ZT total e ZT total × T não são gerados."
)  # the empty row (spec 141)
# The dialog reads no file to know whether the layer can be computed: its advice says what happens.
MAYBE_NO_2D = _("Se ela não puder ser calculada, a figura diz o motivo e usa o κ_L do bulk.")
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
        self.layers: set[Path] = set()  # the thermo_pw folders seen to be of a layer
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
        if self.row.key == "thermo_pw" and is_layer_run(path):
            self.layers.add(path)
        return path

    @property
    def layer_run(self) -> bool:
        """The folder in use is the thermo_pw of a layer."""
        return self.value() in self.layers

    def _failure(self, exc: BaseException) -> str:
        return _("Não foi possível ler {name}: {error}").format(name=self._path, error=exc)


@dataclass(frozen=True)
class SourcesAnswer:
    sources: Sources  # what the figures read
    chosen: dict[str, Path]  # the user's paths (kept in ``.lain/``), over ``fingerprint.md``
    declined: frozenset[str]  # rows left empty: not asked for again
    use_2d: bool | None = None  # "Usar aproximação 2D"; None: not asked (kept as it was)


class WannierSourcesDialog(QDialog):
    def __init__(self, plan: SourcePlan, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(_("Pastas do Wannier90"))
        self.setModal(True)  # no WA_DeleteOnClose: the answer is read after ``exec``
        self.setMinimumWidth(scaled(620))
        self.plan = plan
        self.answer: SourcesAnswer | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(set_variant(QLabel(_("Pastas do Wannier90")), "dialogTitle"))
        layout.addWidget(
            Callout(
                theme,
                "info",
                _(
                    "O Lain lê as pastas do fingerprint.md. O que você escolher aqui fica guardado "
                    "no projeto ({folder}/); o fingerprint.md não é alterado."
                ).format(folder=PROJECT_DATA_DIR),
            )
        )
        known = plan.sources.mapping()
        self.fields: dict[str, SourceField] = {}
        self.warnings: dict[str, QLabel] = {}  # key → the line under a row that needs a path
        self.box_2d: QCheckBox | None = None  # on a surface, under the thermo_pw row
        self._use_2d = bool(plan.use_2d)  # the user's choice, kept while a layer's run forces it
        for row in plan.rows:
            field = SourceField(row, plan.folder.parent, self)
            if row.key in known:
                if row.key == "thermo_pw" and plan.layer_run:
                    field.layers.add(known[row.key])
                field.show_known(known[row.key], plan.resolved.origins.get(row.key, ""))
            field.changed.connect(self._update)
            field.started.connect(self._update)
            layout.addWidget(set_variant(QLabel(row.label), "fieldLabel"))
            layout.addWidget(field)
            self.fields[row.key] = field
            if row.key == "thermo_pw":
                warning = message_label("warning")
                layout.addWidget(warning)
                self.warnings[row.key] = warning
                if plan.is_surface:
                    self._add_2d_box(layout)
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

    def _add_2d_box(self, layout: QVBoxLayout) -> None:
        self.box_2d = QCheckBox(_("Usar aproximação 2D"))
        self.box_2d.clicked.connect(self._on_2d)  # the user's click only
        self.advice_2d = message_label("warning")
        self.only_2d = message_label("hint")
        for widget in (self.box_2d, self.advice_2d, self.only_2d):
            layout.addWidget(widget)

    def _on_2d(self, checked: bool) -> None:
        self._use_2d = checked
        self._update()

    def _update_2d(self) -> None:
        if self.box_2d is None:
            return
        field = self.fields["thermo_pw"]
        locked = field.layer_run
        self.box_2d.setChecked(locked or self._use_2d)
        self.box_2d.setEnabled(not locked)
        show_message(self.only_2d, only_2d() if locked else "", "hint")
        advise = not locked and not self._use_2d and field.value() is not None
        show_message(self.advice_2d, f"{recommend_2d()} {MAYBE_NO_2D}" if advise else "")

    def _update(self) -> None:
        waiting = any(field.reading or field.wrong for field in self.fields.values())
        self.plot_button.setEnabled(not waiting)
        for key, warning in self.warnings.items():
            field = self.fields[key]
            empty = field.value() is None and not field.reading and not field.wrong
            show_message(warning, NO_THERMO_PW if empty else "")
        self._update_2d()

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
        use_2d = None
        thermo = self.fields.get("thermo_pw")
        if self.box_2d is not None and thermo is not None and thermo.value() is not None:
            use_2d = None if thermo.layer_run else self._use_2d
        return SourcesAnswer(
            Sources.from_mapping(used, plan.sources.warnings), chosen, frozenset(declined), use_2d
        )

    def done(self, result: int) -> None:
        for field in self.fields.values():
            field.shutdown()
        super().done(result)


def ask_wannier_sources(
    parent: QWidget, plan: SourcePlan, theme: ThemeManager
) -> SourcesAnswer | None:
    """The sources the user confirmed with "Plotar"; None for "Cancelar"."""
    dialog = WannierSourcesDialog(plan, theme, parent)
    dialog.exec()
    answer = dialog.answer
    dialog.deleteLater()
    return answer
