""" "Os arquivos mudaram depois deste gráfico." floating at the top of a figure (spec 135 R2)."""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtWidgets import QWidget

from ....i18n import _
from ...theme.manager import ThemeManager
from ..callout import Callout

TOP = 12


class StaleNotice(Callout):
    """A warning with "Regenerar" (``action``), centred over the widget it is a child of."""

    def __init__(self, theme: ThemeManager, over: QWidget):
        super().__init__(
            theme,
            "warn",
            _("Os arquivos mudaram depois deste gráfico."),
            _("Regenerar"),
            over,
        )
        self.setObjectName("staleNotice")
        over.installEventFilter(self)
        self.hide()

    def show_over(self) -> None:
        self._place()
        self.show()
        self.raise_()

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        if event is not None and event.type() == QEvent.Type.Resize and not self.isHidden():
            self._place()
        return False

    def _place(self) -> None:
        over = self.parentWidget()
        assert over is not None
        self.label.setWordWrap(False)
        hint = self.sizeHint()
        width = min(hint.width(), over.width() - 16)
        self.label.setWordWrap(width < hint.width())
        height = self.heightForWidth(width) if width < hint.width() else hint.height()
        self.setGeometry((over.width() - width) // 2, TOP, width, max(height, hint.height()))
