"""A field of "Criar cálculo" that picks a file or a folder and reads it in a worker (spec 40, spec 112).

The path shows in a read-only line, with "Escolher…" and, for an optional field, "Limpar". What was
picked is read in a worker (``core/tasks.py``), so nothing touches the disk on the GUI thread: while it
reads, the line under the field says so; a path that cannot be used leaves the field empty with the
reason in red. ``changed`` fires when a reading ends and when the field is cleared, ``started`` when a
path was picked (the field holds nothing until its reading ends). The window ends the reading with
``shutdown``, never from ``destroyed``.

A subclass says how to pick (``_choose``), how to read (``_read``, in the worker), which errors carry a
sentence for the user (``_expected``) and what to say about any other failure (``_failure``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ....core.tasks import TaskGroup
from ....i18n import _
from ...widgets.common import set_variant
from .labels import NO_FILE, READING, message_label, show_message


class ReadField(QWidget):
    changed = pyqtSignal()  # a reading ended or the field was cleared
    started = pyqtSignal()  # a path was picked: the field holds nothing until its reading ends

    reading_text: str = READING  # the line under the field while it reads
    empty_text: str = NO_FILE  # the placeholder of the path line
    _expected: tuple[type[BaseException], ...] = ()  # errors whose message is for the user

    def __init__(
        self,
        start: Path,
        optional: bool = True,
        label: str = "",
        hint: str = "",
        parent: QWidget | None = None,
    ):
        """``start``: where the dialog opens first; ``hint``: a line under the field."""
        super().__init__(parent)
        self.start = start
        self._value: Any = None
        self._path: Path | None = None
        self._tasks = TaskGroup()
        self.edit = set_variant(QLineEdit(), "mono")
        self.edit.setReadOnly(True)
        self.edit.setPlaceholderText(self.empty_text)
        self.edit.setAccessibleName(label)
        self.choose_button = QPushButton(_("Escolher…"))
        self.choose_button.clicked.connect(self._pick)
        self.clear_button = QPushButton(_("Limpar"))
        self.clear_button.clicked.connect(self.clear)
        self.clear_button.setVisible(optional)
        self.clear_button.setEnabled(False)
        for button in (self.choose_button, self.clear_button):
            button.setAutoDefault(False)
        self.message = message_label("error")
        self.hint = message_label()
        show_message(self.hint, hint)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.edit, 1)
        row.addWidget(self.choose_button)
        row.addWidget(self.clear_button)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        column.addLayout(row)
        column.addWidget(self.message)
        column.addWidget(self.hint)

    # -- what a subclass says ---------------------------------------------------------------------
    def _choose(self, start: Path) -> Path | None:
        raise NotImplementedError

    def _read(self, path: Path) -> Any:
        """Runs in a worker."""
        raise NotImplementedError

    def _failure(self, exc: BaseException) -> str:
        """The sentence for a failure that is not one of ``_expected`` (it is logged too)."""
        raise NotImplementedError

    # -- the field --------------------------------------------------------------------------------
    def value(self) -> Any:
        return self._value

    @property
    def path(self) -> Path | None:
        return self._path

    @property
    def reading(self) -> bool:
        return self._tasks.active("read") is not None

    def _pick(self) -> None:
        start = self._path.parent if self._path is not None else self.start
        path = self._choose(start)
        if path is not None:
            self.set_path(path)

    def set_path(self, path: Path) -> None:
        """Read ``path`` in a worker; the field holds nothing until it ends."""
        self._value, self._path = None, path
        self.edit.setText(str(path))
        self.clear_button.setEnabled(True)
        show_message(self.message, self.reading_text, "hint")
        self._tasks.submit(
            "read", self._read, path, on_done=self._on_read, on_error=self._on_failed
        )
        self.started.emit()

    def _on_read(self, _key: str, value: Any) -> None:
        self._value = value
        show_message(self.message, "")
        self.changed.emit()

    def _on_failed(self, _key: str, exc: BaseException) -> None:
        text = str(exc) if isinstance(exc, self._expected) else self._failure(exc)
        self._value = None
        show_message(self.message, text, "error")
        self.changed.emit()

    def clear(self) -> None:
        self._tasks.cancel_all()
        self._value, self._path = None, None
        self.edit.clear()
        self.clear_button.setEnabled(False)
        show_message(self.message, "")
        self.changed.emit()

    def shutdown(self) -> None:
        """The window is done: a path still being read is dropped."""
        self._tasks.shutdown(0)
