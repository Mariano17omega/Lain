"""Esc leaves the cluster mode (spec 129 R4).

An event filter on the main window: a key a child does not use goes up to its parents, so the
window sees only the Esc that nothing under the focus took (the filter bar, the viewer's search, a
cell being edited take theirs first). Even then the mode stays on while a menu, a popup or a dialog
is open, or the focus is in a text field.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)

if TYPE_CHECKING:
    from .remote_controller import RemoteController

TEXT_FIELDS = (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox)


def typing_in(widget: QWidget | None) -> bool:
    """Whether ``widget`` takes text: Esc there belongs to it."""
    if isinstance(widget, QComboBox):
        return widget.isEditable()
    return isinstance(widget, TEXT_FIELDS)


class RemoteEscape(QObject):
    def __init__(self, remote: RemoteController, parent: QObject | None = None):
        super().__init__(parent)
        self.remote = remote

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        if (
            isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Escape
            and event.modifiers() == Qt.KeyboardModifier.NoModifier
            and self.remote.active
            and QApplication.activePopupWidget() is None
            and QApplication.activeModalWidget() is None
            and not typing_in(QApplication.focusWidget())
        ):
            self.remote.leave()
            return True
        return False
