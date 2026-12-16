"""Step 1 of "Criar cálculo" (spec 26 R3, spec 28 R5.3): the type (a card each, ``type_cards``:
spec 139), the SCF input, the folder name (optional: the folder is then the type's prefix alone),
"Numerar" (spec 51: the place's next number in front of the name, for every type) and where it goes.
A type that runs several SCFs (``multi_scf``, spec 79) gets a list (``scf_list.ScfList``) in place of
the one SCF field.

The SCF is checked (its head, ``looks_like_input``) and read in a worker (``read_other_scf``), so
nothing reads the disk on the GUI thread; the file is never written. The name and the place are
checked with ``stat`` only.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ....core.calc_create.naming import inherited_suffix
from ....core.calc_create.preview import SITE_PLACEHOLDER, location_warnings, target_text
from ....core.calc_create.scf_info import ScfInfo, ScfInputError, read_other_scf
from ....core.calc_create.types import CalcType
from ....core.calc_create.writer import validate_parent, validate_parts, validate_suffix
from ....core.tasks import TaskGroup
from ....i18n import _
from ...shell.busy import BusyTracker
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ...widgets.common import set_variant
from ...widgets.switch import Switch
from .labels import NO_FILE, READING, message_label, show_message
from .scf_list import INPUT_FILTER, ScfList
from .type_cards import TypeCards

log = logging.getLogger(__name__)

CHOOSE_TYPE = _("Escolha o tipo de cálculo")
CHOOSE_SCF = _("Escolha o input de SCF")
SCF_VALID = _("✓ SCF válido")
REBUILD_NOTE = _("Esta mudança refaz a próxima etapa: os campos voltam aos padrões")
REBUILD_EDITS_NOTE = _("{note} e as edições dos arquivos se perdem").format(
    note=REBUILD_NOTE
)  # spec 39 R2.5
NUMBER_TIP = _(
    "Põe um número antes do nome da pasta, seguindo as pastas que já existem aqui "
    "(0_Relax, 1_Bands…)"
)
SITE_TAG_TIP = _(
    "Põe no fim do nome da pasta o átomo do sítio escolhido na aba Sítio "
    "(O11, ou O43-O46 no bidentado)"
)
INHERIT_TIP = _("Repete no nome da pasta o que vem depois do tipo no nome da pasta do SCF")
FINGERPRINT_TIP = _(
    "Grava na pasta nova um fingerprint.md com o tipo de cálculo e de onde vieram os SCFs"
)


def choose_scf(parent: QWidget, start: Path) -> Path | None:
    path, _filter = QFileDialog.getOpenFileName(
        parent, _("Escolher input de SCF"), str(start), INPUT_FILTER
    )
    return Path(path) if path else None


def choose_folder(parent: QWidget, start: Path) -> Path | None:
    path = QFileDialog.getExistingDirectory(parent, _("Onde criar a pasta"), str(start))
    return Path(path) if path else None


class SetupPage(QWidget):
    changed = pyqtSignal()  # anything "Continuar" depends on
    scf_ready = pyqtSignal(object)  # ScfInfo, or None when it could not be used

    def __init__(
        self,
        theme: ThemeManager,
        root: Path,
        start: Path,
        busy: BusyTracker | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.root, self.start, self.busy = root, start, busy
        self._scf: ScfInfo | None = None
        self._scf_path: Path | None = None
        self._scf_problem = ""
        self._inheritable = ""  # the suffix of the SCF's folder (spec 77)
        self._reading = False
        self._location = start
        self._prefix: tuple[CalcType, str] | None = (
            None  # the folder's, as step 2 left it (spec 147)
        )
        # What keeps "Continuar" off as of the last ``_update``: the window reads this instead of
        # asking the disk again for every keystroke (``problems()`` is the live answer).
        self.last_problems: list[str] = []
        self._tasks = TaskGroup()
        # Ended by ``shutdown`` (the window's ``done``), never from our own ``destroyed``: PyQt may
        # call a plain callable on it after freeing it, which crashed the test run.
        self._busy_key = f"calc:scf:{id(self)}"

        self.type_cards = TypeCards(theme)
        self.type_cards.setAccessibleName(_("Tipo de cálculo"))
        self.type_cards.changed.connect(self._update)
        self.scf_edit = set_variant(QLineEdit(), "mono")
        self.scf_edit.setReadOnly(True)
        self.scf_edit.setPlaceholderText(NO_FILE)
        self.scf_edit.setAccessibleName(CalcType.scf_label)
        self.scf_label = set_variant(QLabel(), "fieldLabel")  # the type's name for it (spec 40)
        self.scf_button = QPushButton(_("Escolher…"))
        self.scf_button.clicked.connect(self._pick_scf)
        self.scf_message = message_label("error")
        self.scf_box = self._with_button(self.scf_edit, self.scf_button)
        self.scf_list = ScfList(start, CalcType.scf_label, busy)
        self.scf_list.changed.connect(self._update)
        self.scf_list.setMaximumHeight(scaled(112))  # a few rows: the page has the cards too
        self.scfs_label = set_variant(QLabel(), "fieldLabel")
        self.suffix_edit = QLineEdit()
        self.suffix_edit.setAccessibleName(_("Nome da pasta"))
        self.suffix_edit.setPlaceholderText(_("opcional, ex.: Al, Fe_teste"))
        self.suffix_edit.textChanged.connect(self._update)
        self.suffix_message = message_label("error")
        self.number_check = Switch(theme, _("Numerar"))
        self.number_check.setObjectName("numberCheck")
        self.number_check.setAccessibleName(_("Numerar"))
        self.number_check.setToolTip(NUMBER_TIP)
        self.number_check.toggled.connect(self._update)
        self.site_check = Switch(theme, _("Sítio no nome"))
        self.site_check.setObjectName("siteTagCheck")
        self.site_check.setToolTip(SITE_TAG_TIP)
        self.site_check.toggled.connect(self._update)
        self.inherit_check = Switch(theme)
        self.inherit_check.setObjectName("inheritCheck")
        self.inherit_check.setToolTip(INHERIT_TIP)
        self.inherit_check.toggled.connect(self._update)
        self.fingerprint_check = Switch(theme, _("Gerar fingerprint.md"))  # spec 80
        self.fingerprint_check.setObjectName("fingerprintCheck")
        self.fingerprint_check.setToolTip(FINGERPRINT_TIP)
        self.fingerprint_check.toggled.connect(self._update)
        self.location_edit = set_variant(QLineEdit(str(start)), "mono")
        self.location_edit.setReadOnly(True)
        self.location_edit.setAccessibleName(_("Local"))
        self.location_button = QPushButton(_("Escolher…"))
        self.location_button.clicked.connect(self._pick_location)
        self.location_message = message_label("warning")
        self.reason = message_label()  # why "Continuar" is disabled (spec 39 R1.1)
        self.name_preview = set_variant(message_label(), "mono")
        self.rebuild_note = message_label("warning")
        for button in (self.scf_button, self.location_button):
            button.setAutoDefault(False)

        self._lay_out()
        self._update()

    def _lay_out(self) -> None:
        """The cards, then two columns of fields with their label above (spec 139 R2, R3), in a
        page that scrolls. The list of a ``multi_scf`` type takes the whole width, above them."""
        title = set_variant(QLabel(_("Tipo de cálculo").upper()), "calcSection")
        self.scf_cell = self._cell(self.scf_label, self.scf_box, self.scf_message)
        self.scfs_cell = self._cell(self.scfs_label, self.scf_list)
        name = self._cell(
            self._label(_("Nome da pasta")),
            self.suffix_edit,
            self.suffix_message,
            self.name_preview,
        )
        options = self._cell(
            self._label(_("Opções")),
            self.number_check,
            self.site_check,
            self.inherit_check,
            self.fingerprint_check,
        )
        place = self._cell(
            self._label(_("Local")),
            self._with_button(self.location_edit, self.location_button),
            self.location_message,
        )
        columns = QHBoxLayout()
        columns.setSpacing(16)
        for cells in ((self.scf_cell, options), (name, place)):
            side = QVBoxLayout()
            side.setSpacing(12)
            for cell in cells:
                side.addWidget(cell)
            side.addStretch(1)
            columns.addLayout(side, 1)
        body = QWidget()
        body.setObjectName("calcSetupBody")
        page = QVBoxLayout(body)
        page.setContentsMargins(0, 0, 8, 0)
        page.addWidget(title)
        page.addWidget(self.type_cards)
        page.addSpacing(10)
        page.addWidget(self.scfs_cell)
        page.addLayout(columns)
        page.addSpacing(8)
        page.addWidget(self.reason)
        page.addWidget(self.rebuild_note)
        page.addStretch(1)
        self.scroller = QScrollArea()
        self.scroller.setObjectName("calcSetupScroll")
        self.scroller.setFrameShape(QFrame.Shape.NoFrame)
        self.scroller.setWidgetResizable(True)
        self.scroller.setWidget(body)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.scroller)

    @staticmethod
    def _label(text: str) -> QLabel:
        return set_variant(QLabel(text), "fieldLabel")

    @staticmethod
    def _cell(*widgets: QWidget) -> QWidget:
        cell = QWidget()
        column = QVBoxLayout(cell)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(5)
        for widget in widgets:
            column.addWidget(widget)
        return cell

    @staticmethod
    def _with_button(edit: QLineEdit, button: QPushButton) -> QWidget:
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(edit, 1)
        row.addWidget(button)
        return box

    # -- what was chosen -----------------------------------------------------------------------
    @property
    def calc_type(self) -> CalcType | None:
        return self.type_cards.calc_type

    def set_type(self, type_id: str) -> None:
        self.type_cards.set_type(type_id)

    @property
    def multi(self) -> bool:
        """The type takes a list of SCFs (spec 79)."""
        calc_type = self.calc_type
        return calc_type is not None and calc_type.multi_scf

    @property
    def scf(self) -> ScfInfo | None:
        """The SCF (the list's first, for a ``multi_scf`` type): the script's job name, the cores."""
        if self.multi:
            scfs = self.scf_list.scfs
            return scfs[0] if scfs and not self.scf_list.problem() else None
        return self._scf

    @property
    def scfs(self) -> tuple[ScfInfo, ...]:
        """The list's SCFs for a ``multi_scf`` type, in its order; () for any other type."""
        return self.scf_list.scfs if self.multi and not self.scf_list.problem() else ()

    @property
    def suffix(self) -> str:
        return self.suffix_edit.text().strip()

    @property
    def numbered(self) -> bool:
        return self.number_check.isChecked()

    @property
    def site_tag(self) -> bool:
        """ "Sítio no nome" is on and the type has a site to name (spec 77)."""
        calc_type = self.calc_type
        return self.site_check.isChecked() and calc_type is not None and calc_type.site_tag

    @property
    def inherited(self) -> str:
        """The suffix of the SCF's folder when "Herdar sufixo" is on (it has one), else ""."""
        return self._inheritable if self.inherit_check.isChecked() else ""

    @property
    def fingerprint(self) -> bool:
        """ "Gerar fingerprint.md" is on (spec 80)."""
        return self.fingerprint_check.isChecked()

    @property
    def location(self) -> Path:
        return self._location

    def problems(self) -> list[str]:
        """What keeps "Continuar" disabled, in the order of the rows ([] = nothing)."""
        return self._problems(
            validate_suffix(self.suffix) + validate_parts(self.inherited),
            validate_parent(self._location),
        )

    def _problems(self, named: list[str], place: list[str]) -> list[str]:
        problems = []
        if self.calc_type is None:
            problems.append(CHOOSE_TYPE)
        if self.multi:
            listed = self.scf_list.problem()
            problems += [listed] if listed else []
        elif self._scf is None:
            problems.append(self._scf_problem or (READING if self._reading else CHOOSE_SCF))
        refused = self._refused()
        if refused:
            problems.append(refused)
        return problems + named + place

    def _refused(self) -> str:
        """Why the type refuses the SCF read ("" = it does not: spec 42 R1, a bulk's SCF for a
        molecule on a surface)."""
        calc_type, scf = self.calc_type, self.scf
        if calc_type is None or scf is None:
            return ""
        return calc_type.check_scf(scf) or ""

    def location_warnings(self) -> tuple[str, ...]:
        return location_warnings(self._location, self.root)

    # -- the SCF -------------------------------------------------------------------------------
    def _pick_scf(self) -> None:
        start = self._scf_path.parent if self._scf_path is not None else self.start
        path = choose_scf(self, start)
        if path is not None:
            self.set_scf(path)

    def set_scf(self, path: Path) -> None:
        """Use ``path`` as the SCF: a worker checks that it looks like an input and reads it, and
        ``scf_ready`` says how it went (the file that is no input answers there too)."""
        self._scf, self._scf_path, self._scf_problem = None, path, ""
        self.scf_edit.setText(str(path))
        self._tasks.cancel_all()
        self._reading = True
        show_message(self.scf_message, READING, "hint")
        if self.busy is not None:
            self.busy.begin(self._busy_key, READING)
        self._tasks.submit(
            "scf", read_other_scf, path, on_done=self._on_read, on_error=self._on_failed
        )
        self._update()

    def _on_read(self, _key: str, info: ScfInfo) -> None:
        self._scf = info
        self._end_reading()
        self.scf_ready.emit(info)

    def _on_failed(self, _key: str, exc: BaseException) -> None:
        if isinstance(exc, ScfInputError):
            self._scf_problem = str(exc)
        else:
            log.error("file: reading the SCF for a new calculation failed", exc_info=exc)
            self._scf_problem = _("Não foi possível ler o SCF: {error}").format(error=exc)
        self._end_reading()
        self.scf_ready.emit(None)

    def _end_reading(self) -> None:
        self._reading = False
        if self.busy is not None:
            self.busy.end(self._busy_key)
        show_message(self.scf_message, self._scf_problem, "error")
        self._update()

    # -- the place -----------------------------------------------------------------------------
    def _pick_location(self) -> None:
        path = choose_folder(self, self._location)
        if path is not None:
            self.set_location(path)

    def set_location(self, path: Path) -> None:
        self._location = path
        self.location_edit.setText(str(path))
        self._update()

    def set_prefix(self, calc_type: CalcType, prefix: str) -> None:
        """The prefix step 2 gives the folder of ``calc_type`` now ("": the type's), for the name shown
        here when the user comes back."""
        self._prefix = (calc_type, prefix)
        self._update()

    def show_rebuild_note(self, shown: bool, lose_edits: bool = False) -> None:
        note = REBUILD_EDITS_NOTE if lose_edits else REBUILD_NOTE
        show_message(self.rebuild_note, note if shown else "")

    def show_reason(self, text: str) -> None:
        """The line that says why "Continuar" does not go on (empty: it does): on the page, not
        only in the button's tooltip, which a disabled button rarely shows."""
        show_message(self.reason, text)

    def _update(self, *_args) -> None:
        suffix = self.suffix
        self._show_boxes()
        named = validate_suffix(suffix)
        show_message(self.suffix_message, named[0] if named else "")
        named += validate_parts(self.inherited)
        place = validate_parent(self._location)
        show_message(
            self.location_message,
            "\n".join(place or list(self.location_warnings())),
            "error" if place else "warning",
        )
        calc_type = self.calc_type
        scf_label = calc_type.scf_label if calc_type is not None else CalcType.scf_label
        self._show_scf_rows(scf_label)
        preview = ""
        if calc_type is not None and not named and not place:
            preview = target_text(
                self._location,
                calc_type,
                suffix,
                self.numbered,
                self.inherited,
                SITE_PLACEHOLDER if self.site_tag else "",
                self.root,
                self._prefix[1] if self._prefix and self._prefix[0] is calc_type else "",
            )
        show_message(self.name_preview, preview)
        if not self._reading and not self.multi:  # the type's refusal is the SCF's message too
            self._show_scf_state()
        problems = self._problems(named, place)
        self.last_problems = problems
        self.show_reason(problems[0] if problems else "")
        self.changed.emit()

    def _show_scf_state(self) -> None:
        """Under the SCF field: why it cannot be used, or that it can (spec 139 R3)."""
        problem = self._scf_problem or self._refused()
        if problem:
            show_message(self.scf_message, problem, "error")
        else:
            show_message(self.scf_message, SCF_VALID if self._scf is not None else "", "success")

    def _show_scf_rows(self, scf_label: str) -> None:
        """The one SCF field, or the list for a ``multi_scf`` type (spec 79 R1.1)."""
        multi = self.multi
        for label in (self.scf_label, self.scfs_label):
            label.setText(f"{scf_label} *")
        self.scf_edit.setAccessibleName(scf_label)
        self.scf_list.list.setAccessibleName(scf_label)
        for widget in (self.scf_cell, self.scf_label, self.scf_box):
            widget.setVisible(not multi)
        for widget in (self.scfs_cell, self.scfs_label, self.scf_list):
            widget.setVisible(multi)
        if multi:
            self.scf_message.hide()

    def _show_boxes(self) -> None:
        """ "Sítio no nome" for a type with a site, "Herdar sufixo" for an SCF in a folder that has
        one (spec 77 R2.1); the sufixo is in the box's text."""
        calc_type = self.calc_type
        self.site_check.setVisible(calc_type is not None and calc_type.site_tag)
        scf = self.scf
        self._inheritable = inherited_suffix(scf.path) if scf is not None else ""
        self.inherit_check.setVisible(bool(self._inheritable))
        if self._inheritable:
            self.inherit_check.setText(
                _("Herdar sufixo do SCF ({suffix})").format(suffix=self._inheritable)
            )

    def shutdown(self) -> None:
        """The window is done: a SCF still being read is dropped, and so is its spinner."""
        self._tasks.shutdown(0)
        self.scf_list.shutdown()
        self._reading = False
        if self.busy is not None:
            self.busy.end(self._busy_key)
