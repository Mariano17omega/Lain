"""The fixed bars of the tuning panel (spec 132): "Gerar Plot" with its key above the scroll, and
"Restaurar padrões" and "Exportar" below it."""

from __future__ import annotations

from PyQt6.QtCore import QKeyCombination, Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from ....i18n import _
from ...theme.manager import ThemeManager
from ..common import set_variant

ICON_PX = 14


class GenerateButton(QPushButton):
    """ "Gerar Plot" and its key. A button has one text, so the icon, the text and the key are labels
    inside it; the clicks go through them."""

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme = theme
        set_variant(self, "primary")
        self.setObjectName("generatePlotButton")
        self.setAccessibleName(_("Gerar Plot"))
        self.icon_label = QLabel()
        self.text_label = QLabel(_("Gerar Plot"))
        combination = QKeyCombination(Qt.KeyboardModifier.ControlModifier, Qt.Key.Key_G)
        native = QKeySequence.SequenceFormat.NativeText
        self.key = QLabel(QKeySequence(combination).toString(native))
        self.key.setObjectName("kbd")
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 0, 8, 0)
        row.setSpacing(6)
        row.addStretch(1)
        for label in (self.icon_label, self.text_label, self.key):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            row.addWidget(label, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)
        theme.theme_changed.connect(self._refresh_icon)
        self._refresh_icon()

    def _refresh_icon(self, *_args) -> None:
        self.icon_label.setPixmap(self.theme.pixmap("bolt", "primary_fg", ICON_PX))


class PanelFooter(QWidget):
    """Always in sight below the sections. A grid has no ``.plot``: "Exportar" only."""

    restore_requested = pyqtSignal()
    export_requested = pyqtSignal()

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme = theme
        self.setObjectName("paramsFooter")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.restore_button = set_variant(QPushButton(_("Restaurar padrões")), "ghost")
        self.export_button = QPushButton(_("Exportar"))
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 10, 10, 10)
        row.setSpacing(8)
        row.addWidget(self.restore_button)
        row.addStretch(1)
        row.addWidget(self.export_button)
        for button in (self.restore_button, self.export_button):
            button.setProperty("compact", True)
        self.restore_button.clicked.connect(lambda: self.restore_requested.emit())
        self.export_button.clicked.connect(lambda: self.export_requested.emit())
        theme.theme_changed.connect(self._refresh_icons)
        self._refresh_icons()

    def show_for(self, kind: str, plot_file: bool) -> None:
        """For the plot of ``kind``; ``plot_file``: it has a ``.plot`` that restoring removes."""
        self.restore_button.setVisible(plot_file)
        self.restore_button.setToolTip(
            _("Voltar todos os ajustes ao padrão e apagar {name}.plot").format(name=kind)
        )
        self.show()

    def _refresh_icons(self, *_args) -> None:
        for button, name in (
            (self.restore_button, "restart_alt"),
            (self.export_button, "download"),
        ):
            button.setIcon(self.theme.icon(name, "text_secondary", size=ICON_PX))
