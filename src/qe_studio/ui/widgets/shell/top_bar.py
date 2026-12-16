"""The top bar (PRD §2.1, spec 129 R2, R4): history, the path, "Plotar SCF", the cluster mode's
badge, the jobs of the cluster and the "Árvore | Grade | Workspace" selector."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QToolButton, QWidget

from ....i18n import _
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ..common import IconButton, set_variant
from ..files.breadcrumb import Breadcrumb
from ..segmented import SegmentedControl

PANEL_TOGGLES = (  # key, icon, text: the columns the selector shows and hides
    ("tree", "account_tree", _("Árvore")),
    ("grid", "grid_view", _("Grade")),
    ("workspace", "monitoring", _("Workspace")),
)
TOGGLE_ICON_PX = 14
NATIVE = QKeySequence.SequenceFormat.NativeText


class ClusterModeBadge(QWidget):
    """ "MODO CLUSTER · host" in the error colours and the button that leaves the mode (spec 129
    R4); hidden while the mode is off."""

    exit_requested = pyqtSignal()

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme = theme
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.badge = QFrame()
        self.badge.setObjectName("clusterModeBadge")
        inside = QHBoxLayout(self.badge)
        inside.setContentsMargins(6, 0, 8, 0)
        inside.setSpacing(4)
        self.icon = QLabel()
        self.label = QLabel()
        self.label.setObjectName("clusterModeText")
        inside.addWidget(self.icon)
        inside.addWidget(self.label)
        # The text and the key are labels inside the button (a button has one text): "Sair do
        # modo cluster [Esc]"; the clicks go through them to the button.
        self.exit_button = set_variant(QPushButton(), "ghost")
        self.exit_button.setObjectName("clusterModeExit")
        self.exit_button.setProperty("compact", True)
        self.exit_button.setToolTip(_("Voltar aos arquivos locais (Esc)"))
        self.exit_button.setAccessibleName(_("Sair do modo cluster"))
        self.exit_text = QLabel(_("Sair do modo cluster"))
        self.key = QLabel(QKeySequence(Qt.Key.Key_Escape).toString(NATIVE))
        self.key.setObjectName("kbd")
        inner = QHBoxLayout(self.exit_button)
        inner.setContentsMargins(10, 0, 6, 0)
        inner.setSpacing(6)
        for label in (self.exit_text, self.key):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            inner.addWidget(label)
        self._inner = inner
        layout.addWidget(self.badge)
        layout.addWidget(self.exit_button)
        self.exit_button.clicked.connect(self.exit_requested)
        theme.theme_changed.connect(self._refresh_icon)
        self._refresh_icon()
        self.hide()

    def _refresh_icon(self, *_args) -> None:
        self.icon.setPixmap(self.theme.pixmap("cloud_done", "badge_error_fg", 14))

    def set_host(self, host: str) -> None:
        text = _("MODO CLUSTER · {host}").format(host=host) if host else _("MODO CLUSTER")
        self.label.setText(text)
        self.exit_button.setMinimumWidth(self._inner.sizeHint().width())


class TopBar(QWidget):
    plot_file_requested = pyqtSignal()
    panel_toggled = pyqtSignal(str, bool)  # "tree" | "grid" | "workspace"
    remote_exit_requested = pyqtSignal()  # "Sair do modo cluster" (spec 129 R4)

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme = theme
        self.setObjectName("topBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(scaled(36))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(8)
        self._layout = layout

        # History buttons and the clickable path (spec 16 R1, R2); disabled until there is somewhere
        # to go back or forward to.
        self.back_button = IconButton(theme, "arrow_back", _("Voltar (Alt+←)"))
        self.forward_button = IconButton(theme, "arrow_forward", _("Avançar (Alt+→)"))
        for button in (self.back_button, self.forward_button):
            button.setEnabled(False)
        self.breadcrumb = Breadcrumb()
        # Only while an output one module can plot on its own is open (the window decides).
        self.plot_file = QPushButton(_("Plotar SCF"))
        self.plot_file.setObjectName("plotFileButton")
        self.plot_file.setToolTip(_("Plotar a convergência do SCF do arquivo aberto"))
        self.plot_file.clicked.connect(self.plot_file_requested)
        self.plot_file.hide()
        self.cluster_badge = ClusterModeBadge(theme)
        self.cluster_badge.exit_requested.connect(self.remote_exit_requested)
        self.separator = QWidget()
        self.separator.setObjectName("topSeparator")
        self.separator.setFixedHeight(18)
        self.separator.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        layout.addWidget(self.back_button)
        layout.addWidget(self.forward_button)
        layout.addWidget(self.breadcrumb, 1)
        layout.addWidget(self.plot_file)
        layout.addWidget(self.cluster_badge)
        layout.addWidget(self.separator)
        self._history = (False, False)  # what the history allows, kept while locked
        self._remote = False  # the cluster mode is on: history and path are off (spec 65)
        # "Árvore | Grade | Workspace": each one shows or hides its column, several at a time.
        self.panels = SegmentedControl(exclusive=False)
        self.panels.setObjectName("panelToggles")
        self.panels.setToolTip(_("Mostrar/ocultar painéis"))
        self.toggles: dict[str, QToolButton] = {}
        for key, _icon, text in PANEL_TOGGLES:
            button = self.panels.add(
                key, text, _("Mostrar/ocultar {name}").format(name=text.lower())
            )
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setChecked(True)
            self.toggles[key] = button
        self.panels.toggled.connect(self.panel_toggled)
        layout.addWidget(self.panels)
        theme.theme_changed.connect(self._refresh_icons)
        theme.scale_changed.connect(self._on_scale_changed)
        self._refresh_icons()

    def _on_scale_changed(self, _scale: float) -> None:
        self.setFixedHeight(scaled(36))
        self.breadcrumb.updateGeometry()
        self.breadcrumb.relayout()

    def set_root(self, root: Path) -> None:
        """The project the breadcrumb starts from."""
        self.breadcrumb.set_root(root)

    def set_path(self, folder: Path) -> None:
        self.breadcrumb.set_path(folder)

    def set_plot_file(self, visible: bool, label: str = "", tip: str = "") -> None:
        """The button of the open output: named by the module that plots it (spec 35 R4)."""
        if visible and label:
            self.plot_file.setText(label)
            self.plot_file.setToolTip(tip)
        self.plot_file.setVisible(visible)

    def add_status(self, widget: QWidget) -> None:
        """A widget left of the separator, right of the cluster mode's badge (the jobs of the
        cluster, spec 64)."""
        self._layout.insertWidget(self._layout.indexOf(self.separator), widget)

    def set_toggle(self, panel: str, on: bool) -> None:
        """The selector's option of ``panel``, without telling anyone (the layout already knows)."""
        self.panels.blockSignals(True)
        try:
            self.toggles[panel].setChecked(on)
        finally:
            self.panels.blockSignals(False)

    def set_history(self, can_back: bool, can_forward: bool) -> None:
        self._history = (can_back, can_forward)
        self.back_button.setEnabled(can_back and not self._remote)
        self.forward_button.setEnabled(can_forward and not self._remote)

    def set_remote(self, remote: bool, host: str = "") -> None:
        """The cluster mode (spec 65): the history and the clickable path, both local, are off
        while it is on, whatever the local navigation does meanwhile; the badge says it is on
        (spec 129 R4)."""
        self._remote = remote
        self.breadcrumb.setEnabled(not remote)
        self.set_history(*self._history)
        if remote:
            self.cluster_badge.set_host(host)
        self.cluster_badge.setVisible(remote)

    def _refresh_icons(self, *_args) -> None:
        self.plot_file.setIcon(self.theme.icon("monitoring", "text_secondary", size=14))
        size = QSize(TOGGLE_ICON_PX, TOGGLE_ICON_PX)
        for key, icon, _text in PANEL_TOGGLES:
            button = self.toggles[key]
            button.setIconSize(size)
            button.setIcon(self.theme.icon(icon, "text_muted", "text", TOGGLE_ICON_PX))
