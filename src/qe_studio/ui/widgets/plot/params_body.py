"""Tuning widgets of one plot: built from the module's parameter schema for one session."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Any

from PyQt6.QtCore import QSettings, Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ....core.calculations.base import Dataset
from ....core.calculations.params import CommonParams, ParamField, ordered_sections
from ....core.plotting.changes import changed_fields, restore_fields
from ....core.plotting.session import PlotSession
from ....core.project.compounds import atoms_summary
from ....i18n import N_, _
from ...dialogs.atoms import ask_atoms
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ..common import set_variant
from ..no_wheel import NoWheelComboBox, NoWheelDoubleSpinBox, NoWheelSpinBox
from .field_marks import ChangeMarks, FieldLabel
from .files_section import fill_files_section, has_files
from .param_widgets import (
    OTHER_SECTION_ICON,
    SECTION_ICONS,
    ColorButton,
    Section,
    SeriesList,
    action_button,
    remembered_section,
)
from .value_list import ValueList

SECTIONS_KEY = "params/sections"  # QSettings: <kind>/<section id> → open (bool)
CLOSED_BY_DEFAULT = ("files",)
LABEL_COLUMN = 112  # px at the base font: a label and its ⓘ (the redesign's model)


class ParamsBody(QWidget):
    """Summary, files and one accordion section per group of fields, bound to one session.

    Built once per session and kept while its plot tab is open; ``refresh_values`` pushes the
    current parameter values into the widgets. A field left automatic (an empty title or color, an
    optional number at None) shows what the figure uses, ``module.automatic_values``, and follows it
    after every edit; the parameter stays automatic until the user changes the field (spec 121).
    A field that differs from the default has a dot, and its section a count and "Restaurar"
    (spec 132); a grid, whose edits are its settings, has none.
    """

    changed = pyqtSignal(str)  # parameter name
    remap_requested = pyqtSignal()
    sources_requested = pyqtSignal()  # the module's ``sources_label`` button (spec 114)
    action_requested = pyqtSignal(object, str)  # session, the name of a field of kind "action"

    def __init__(
        self,
        theme: ThemeManager,
        session: PlotSession[Dataset, CommonParams],
        settings: QSettings | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("paramsBody")
        self.theme, self.session, self.settings = theme, session, settings
        self.schema = session.module.param_schema(session.dataset)  # what this body was built from
        self._fields = {f.name: f for f in self.schema}
        self._gated: list[tuple[QWidget, ParamField]] = []  # with ``requires`` or ``disabled_by``
        self._setters: dict[str, Callable[[Any], object]] = {}
        self._series: SeriesList | None = None
        self._series_field: ParamField | None = None
        self._updating = False
        self._auto: dict[str, Any] = self._automatic()  # what the automatic fields show
        self._auto_widgets: dict[str, QWidget] = {}  # the fields that can show one

        self.marks = ChangeMarks()

        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self._summary())
        if has_files(session):
            files = self._section("files", N_("Arquivos"))
            fill_files_section(
                files, session, self.sources_requested.emit, self.remap_requested.emit
            )
            column.addWidget(files)
        for definition in ordered_sections(session.module):
            fields = [f for f in self.schema if f.section == definition.id]
            if not fields:
                continue
            section = self._section(definition.id, definition.title)
            if session.module.plot_file:
                self.marks.add_section(section, fields, self._restore)
            for field in fields:
                self._add_field(section, field)
            column.addWidget(section)
        column.addStretch(1)
        self._refresh_marks()

    # -- values ---------------------------------------------------------------------------------
    def refresh_values(self) -> None:
        """Push current parameter values into the widgets (after pan/zoom, reference change)."""
        self._auto = self._automatic()
        self._updating = True
        try:
            for name, setter in self._setters.items():
                setter(getattr(self.session.params, name))
            self._refresh_series()
            self._apply_gates()
            self.update_readout()
        finally:
            self._updating = False
        self._refresh_marks()

    def _refresh_marks(self) -> None:
        if self.session.module.plot_file:
            self.marks.refresh(changed_fields(self.session, self.schema, self._auto))

    def _restore(self, fields: list[ParamField]) -> None:
        """A section's "Restaurar": its fields back to the default, then an ordinary edit of each
        (the figure is drawn again and ``<kind>.plot`` written)."""
        names = restore_fields(self.session, fields, self._auto)
        self.refresh_values()
        for name in names:
            self._emit(name)

    def _automatic(self) -> dict[str, Any]:
        session = self.session
        return session.module.automatic_values(session.dataset, session.params, session.style)

    def _refresh_automatic(self) -> None:
        """After an edit: the fields still automatic show the figure's new value (the title follows
        the temperatures); the one being typed in is left alone."""
        auto = self._automatic()
        if auto == self._auto:
            return
        self._auto = auto
        params = self.session.params
        self._updating = True
        try:
            for name, widget in self._auto_widgets.items():
                if name in auto and not widget.hasFocus():
                    self._setters[name](getattr(params, name))
        finally:
            self._updating = False

    def set_param(self, name: str, value: Any) -> None:
        """Edit ``name`` as if the user had changed its widget."""
        self._set(name, value)

    def update_readout(self) -> None:
        info = self.session.info
        self.readout.setText(info.summary if info else "")
        notes = info.notes if info else ()
        self.notes.setText("\n".join(f"⚠ {note}" for note in notes))
        self.notes.setVisible(bool(notes))

    # -- construction ---------------------------------------------------------------------------
    def _summary(self) -> QWidget:
        """E_F / gap readout and detection or loading warnings, always visible on top."""
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(10, 8, 8, 8)
        layout.setSpacing(4)
        self.readout = set_variant(QLabel(), "readout")
        self.readout.setWordWrap(True)
        self.readout.setMinimumWidth(0)
        self.readout.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.readout)
        # What the last render noticed (e.g. two runs of a bands + DOS figure that disagree).
        self.notes = set_variant(QLabel(), "warning")
        self.notes.setWordWrap(True)
        self.notes.setMinimumWidth(0)
        self.notes.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.notes.hide()
        layout.addWidget(self.notes)
        for warning in self.session.dataset.warnings[:6]:
            label = set_variant(QLabel(f"⚠ {warning}"), "warning")
            label.setWordWrap(True)
            label.setMinimumWidth(0)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            layout.addWidget(label)
        return box

    def _section(self, section_id: str, title: str) -> Section:
        """An accordion section that remembers whether it is open, per kind of plot."""
        section = remembered_section(
            self.theme,
            self.settings,
            f"{SECTIONS_KEY}/{self.session.kind}",
            section_id,
            title,
            section_id not in CLOSED_BY_DEFAULT,
            SECTION_ICONS.get(section_id, OTHER_SECTION_ICON),
        )
        section.grid.setColumnMinimumWidth(0, scaled(LABEL_COLUMN))
        return section

    def _add_field(self, section: Section, field: ParamField) -> None:
        name = field.name
        if field.kind == "action":  # a button, not a parameter (spec 122)
            button = action_button(field)
            button.clicked.connect(lambda: self.action_requested.emit(self.session, name))
            section.add_full(button)
            return
        value = getattr(self.session.params, name)
        if field.kind == "float":
            widget = self._float_widget(field, value)
        elif field.kind == "int":
            spin = NoWheelSpinBox()
            spin.setRange(int(field.minimum or 0), int(field.maximum or 10**6))
            spin.setValue(int(value))
            spin.valueChanged.connect(lambda v: self._set(name, int(v)))
            self._setters[name] = lambda v, w=spin: w.setValue(int(v))
            widget = spin
        elif field.kind == "bool":
            check = QCheckBox()
            check.setChecked(bool(value))
            check.toggled.connect(lambda v: self._set(name, bool(v)))
            self._setters[name] = lambda v, w=check: w.setChecked(bool(v))
            widget = check
        elif field.kind == "color":
            widget = self._color_widget(name, value)
        elif field.kind == "choice":
            combo = NoWheelComboBox()
            choices = list(field.choices)
            if value not in [c[0] for c in choices]:
                choices.append((value, field.missing.format(value=value) or str(value)))
            for data, label in choices:
                combo.addItem(label, data)
            combo.setCurrentIndex(combo.findData(value))
            combo.currentIndexChanged.connect(lambda _i, c=combo: self._set(name, c.currentData()))
            self._setters[name] = lambda v, c=combo: c.setCurrentIndex(max(c.findData(v), 0))
            widget = combo
        elif field.kind == "series":
            self._series = SeriesList()
            self._series_field = field
            self._series.changed.connect(lambda: self._emit(name))
            # Its own label, where the changed dot goes (spec 132).
            heading = set_variant(QLabel(field.label), "fieldLabel")
            section.add_full(self._label_cell(field, heading))
            section.add_full(self._series)
            self._refresh_series()
            self._gate(self._series, field)  # off along a direction (spec 124)
            return
        elif field.kind == "atoms":
            section.add_full(self._atoms_widget(field))
            return
        elif field.kind == "values":  # its label above and the whole width (spec 133)
            heading = set_variant(QLabel(field.label), "fieldLabel")
            section.add_full(self._label_cell(field, heading))
            values = self._values_widget(field, value)
            section.add_full(values)
            self._gate(values, field)
            return
        elif field.kind == "labels":
            edit = set_variant(QLineEdit(str(value)), "mono")
            detected = ", ".join(self.session.module.default_labels(self.session.dataset))
            edit.setPlaceholderText(detected or _("ex.: G, X, W, L, G"))
            edit.editingFinished.connect(lambda e=edit: self._set(name, e.text()))
            self._setters[name] = lambda v, e=edit: e.setText(str(v))
            widget = edit
        else:  # text
            widget = self._text_widget(name, value)
        cell = partial(self._label_cell, field)
        section.add_row(field.label, widget, field.tooltip, cell=cell)
        self._gate(widget, field)

    def _label_cell(self, field: ParamField, text: QLabel) -> FieldLabel:
        label = self.marks.labels[field.name] = FieldLabel(self.theme, text, field.tooltip)
        return label

    def _gate(self, widget: QWidget, field: ParamField) -> None:
        if field.requires or field.disabled_by or field.locked:
            self._gated.append((widget, field))
            self._apply_gates()

    def _apply_gates(self) -> None:
        """Disable the fields whose ``requires`` parameter is off, and say what to turn on, those
        whose ``disabled_by`` parameter is on, with their ``disabled_hint``, and the ``locked`` ones,
        with why."""
        params = self.session.params
        for widget, field in self._gated:
            on = not field.requires or bool(getattr(params, field.requires))
            needed = self._fields.get(field.requires)
            hint = ""
            if not on and needed is not None:
                hint = _("Ligue “{name}” para usar este campo.").format(name=needed.label)
            if on and field.disabled_by and getattr(params, field.disabled_by):
                on, hint = False, field.disabled_hint
            if field.locked:
                on, hint = False, field.locked
            widget.setEnabled(on)
            widget.setToolTip("\n".join(part for part in (hint, field.tooltip) if part))

    def _atoms_widget(self, field: ParamField) -> QWidget:
        """The "Átomos…" button and how many atoms are shown; the window and the choices are the
        module's (``atoms_of``), disabled when the atoms could not be read."""
        name, session = field.name, self.session
        choices = session.module.atoms_of(session.dataset)
        total = len(choices.sites) if choices else 0
        button = QPushButton(_("Átomos…"))
        button.setAccessibleName(field.label)
        summary = set_variant(QLabel(), "readout")

        def show(value: list[int] | None) -> None:
            summary.setText(atoms_summary(value, total) if total else "")

        def pick() -> None:
            if choices is None:
                return
            answer = ask_atoms(self, choices, getattr(session.params, name))
            if answer is not None:
                self._set(name, answer.atoms)
                show(answer.atoms)

        if choices is None or not choices.available:
            button.setEnabled(False)
            button.setToolTip(_("Não foi possível ler os átomos da saída do SCF"))
        else:
            button.setToolTip(_("Escolher os átomos cujos orbitais são plotados"))
            button.clicked.connect(pick)
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(button)
        row.addWidget(summary, 1)

        show(getattr(session.params, name))
        self._setters[name] = show
        return widget

    def _values_widget(self, field: ParamField, value: str) -> ValueList:
        name = field.name
        widget = ValueList(self.theme, field, value, str(getattr(self.session.defaults, name)))
        widget.setToolTip(field.tooltip)
        widget.setAccessibleName(field.label)
        widget.edited.connect(lambda text: self._set(name, text))
        self._setters[name] = widget.set_text
        return widget

    def _text_widget(self, name: str, value: str) -> QLineEdit:
        """A text; left empty it shows the automatic one as text to edit (the title, spec 121)."""
        edit = QLineEdit()

        def show(v: str) -> None:
            edit.setText(str(v) or str(self._auto.get(name, "")))

        def finished() -> None:
            text = edit.text()
            automatic = str(self._auto.get(name, ""))
            # The automatic text untouched (or nothing) keeps the parameter automatic.
            self._set(name, "" if text.strip() in ("", automatic.strip()) else text)
            if not text.strip():
                show(getattr(self.session.params, name))

        show(value)
        edit.editingFinished.connect(finished)
        self._setters[name] = show
        self._auto_widgets[name] = edit
        return edit

    def _color_widget(self, name: str, value: str) -> QWidget:
        swatch = ColorButton(value or str(self._auto.get(name, "")))
        edit = set_variant(QLineEdit(), "mono")
        edit.setMaximumWidth(scaled(84))  # "#rrggbb" in the mono font

        def picked(color: str) -> None:
            edit.setText(color)
            self._set(name, color)

        def show(color: str) -> None:
            shown = color or str(self._auto.get(name, ""))  # "" = the figure's own (the text's)
            swatch.set_color(shown)
            edit.setText(shown)

        show(value)
        swatch.color_changed.connect(picked)
        edit.editingFinished.connect(lambda: self._color_typed(name, edit, swatch))
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(swatch)
        row.addWidget(edit, 1)
        self._setters[name] = show
        self._auto_widgets[name] = edit
        return widget

    def _float_widget(self, field: ParamField, value: float | None) -> QWidget:
        name = field.name
        spin = NoWheelDoubleSpinBox()
        spin.setDecimals(field.decimals)
        spin.setRange(
            field.minimum if field.minimum is not None else -1e9,
            field.maximum if field.maximum is not None else 1e9,
        )
        spin.setSingleStep(field.step)
        spin.setKeyboardTracking(False)
        spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        if field.suffix:
            spin.setSuffix(f" {field.suffix}")
        if not field.optional:
            spin.setValue(float(value or 0.0))
            spin.valueChanged.connect(lambda v: self._set(name, float(v)))
            self._setters[name] = lambda v, w=spin: w.setValue(float(v))
            return spin
        auto = QCheckBox("auto")
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(spin, 1)
        row.addWidget(auto)

        def show(v: float | None) -> None:
            auto.setChecked(v is None)
            spin.setEnabled(v is not None)
            # Automatic: the value the figure uses, where unchecking "auto" starts (spec 121).
            shown = v if v is not None else self._auto.get(name)
            if shown is not None:
                spin.setValue(float(shown))

        show(value)
        spin.valueChanged.connect(lambda v: self._set(name, float(v)))
        auto.toggled.connect(
            lambda on: (spin.setEnabled(not on), self._set(name, None if on else spin.value()))
        )
        self._setters[name] = show
        self._auto_widgets[name] = spin
        return widget

    def _refresh_series(self) -> None:
        field = self._series_field
        if self._series is None or field is None:
            return
        session = self.session
        colors = session.module.series_colors(session.dataset, session.params, session.style)
        self._series.set_series(
            colors, getattr(session.params, field.name), getattr(session.params, field.colors)
        )

    # -- edits ----------------------------------------------------------------------------------
    def _set(self, name: str, value: Any) -> None:
        if self._updating:
            return
        params = self.session.params
        old = getattr(params, name)
        if old == value:
            return
        setattr(params, name, value)
        self.session.param_changed(name, old)
        if self._fields[name].refreshes:
            self.refresh_values()
        else:
            self._refresh_automatic()
            if any(name in (field.requires, field.disabled_by) for _widget, field in self._gated):
                self._apply_gates()
        self._emit(name)

    def _emit(self, name: str) -> None:
        if not self._updating:
            self.changed.emit(name)
            self._refresh_marks()  # after the receivers: a stored value is the new default

    def _color_typed(self, name: str, edit: QLineEdit, swatch: ColorButton) -> None:
        color = QColor(edit.text().strip())
        automatic = QColor(str(self._auto.get(name, "")))
        untouched = color.isValid() and automatic.isValid() and color.name() == automatic.name()
        if untouched and not getattr(self.session.params, name):
            return  # the automatic color as it was shown: still automatic
        if color.isValid():
            swatch.set_color(color.name())
            self._set(name, color.name())
        else:
            edit.setText(swatch.color)
