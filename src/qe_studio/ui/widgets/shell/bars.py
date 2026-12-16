"""Activity bar (PRD §2.1, mockups); the top bar is ``top_bar.py``. The window has no status bar
(spec 130): its messages are toasts, and what runs is ``busy_toast.py``."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QPainter, QPen
from PyQt6.QtWidgets import QFrame, QVBoxLayout, QWidget

from ....i18n import _
from ...theme.manager import ThemeManager
from ...theme.scale import scaled
from ..common import IconButton

THEME_ICONS = {"dark": "dark_mode", "light": "light_mode", "system": "contrast"}  # by theme mode
LED_TOKENS = {
    "online": "success",
    "offline": "error",
    "syncing": "warning",
    "unknown": "text_dim",
    "disabled": "text_dim",
}
LED_TIPS = {
    "online": _("Cluster acessível"),
    "offline": _("Cluster inacessível"),
    "syncing": _("Sincronizando…"),
    "unknown": _("Verificando conexão…"),
    "disabled": _("Cluster não configurado (config.yaml)"),
}
REMOTE_TIP = _("Ver os arquivos do cluster (clique de novo para voltar aos locais)")
ACTIVITY_WIDTH = 64  # the bar, with its 1 px border; an item's button fills the rest (spec 128)
ACTIVITY_ITEM_HEIGHT = 48


def activity_item_size() -> QSize:
    return QSize(scaled(ACTIVITY_WIDTH) - 1, scaled(ACTIVITY_ITEM_HEIGHT))


def activity_separator() -> QFrame:
    """The stroke between two groups of the bar (spec 129 R1)."""
    line = QFrame()
    line.setObjectName("activitySeparator")
    line.setFixedSize(32, 1)
    return line


class ActivityButton(IconButton):
    """Icon over a 10 px label, a stroke at the bar's edge while on; optional status dot (Rsync)."""

    def __init__(self, theme: ThemeManager, icon: str, text: str, tooltip: str, checkable=False):
        super().__init__(theme, icon, tooltip, "activity", "text_muted", "accent_text", 20)
        self.setText(text)
        self.setAccessibleName("")  # it has a visible label: that is its name
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setCheckable(checkable)
        self.setFixedSize(activity_item_size())
        self.dot_state: str | None = None

    def set_dot(self, state: str | None) -> None:
        self.dot_state = state
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.dot_state is None and not self.isChecked():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.isChecked():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self.theme.color("accent"))
            painter.drawRoundedRect(QRectF(0, 8, 3, self.height() - 16), 1.5, 1.5)
        if self.dot_state is not None:
            painter.setPen(QPen(self.theme.color("chrome"), 1.5))
            painter.setBrush(self.theme.color(LED_TOKENS.get(self.dot_state, "text_dim")))
            painter.drawEllipse(self.width() // 2 + 9, 5, 7, 7)
        painter.end()


def _plots_tip() -> str:
    return _("Gráficos do projeto, por pasta (Ctrl+Shift+G)")


class ActivityBar(QWidget):
    """The buttons in groups, a stroke between them (spec 129 R1): see / make / cluster, then
    "Início" (spec 131) and the theme at the bottom."""

    explorer_requested = pyqtSignal()
    params_requested = pyqtSignal()  # "Ajustes": the plot's adjustments in the left panel
    generate_requested = pyqtSignal()
    grids_requested = pyqtSignal()
    plots_requested = pyqtSignal()  # "Gráficos": its tab in the files column (spec 135)
    sync_requested = pyqtSignal()
    remote_toggled = pyqtSignal(bool)  # "Cluster": the cluster mode on or off (spec 65)
    create_requested = pyqtSignal()  # "Criar cálculo" (spec 26)
    history_requested = pyqtSignal()  # "Histórico": its page in the left panel (spec 119)
    welcome_requested = pyqtSignal()  # "Início": the "Primeiros passos" window (spec 131)
    theme_requested = pyqtSignal()

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme = theme
        self.setObjectName("activityBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(scaled(ACTIVITY_WIDTH))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setSpacing(2)
        self.tree = ActivityButton(
            theme, "account_tree", _("Árvore"), _("Mostrar/ocultar a árvore de pastas"), True
        )
        self.params = ActivityButton(
            theme, "tune", _("Ajustes"), _("Ajustes do gráfico aberto (Ctrl+4)"), True
        )
        self.plots = ActivityButton(theme, "bubble_chart", _("Gráficos"), _plots_tip(), True)
        # No shortcut: Ctrl+G is "Gerar Plot" (``plot.generate``), which always plots and saves.
        self.generate = ActivityButton(
            theme,
            "bolt",
            _("Plotar"),
            _(
                "Plotar a pasta selecionada (com uma pasta de bandas e uma de PDOS selecionadas na "
                "grade: Bandas com DOS); com a geração automática desligada (ui.auto_generate_plot) "
                "só abre os ajustes"
            ),
        )
        self.new_calc = ActivityButton(
            theme, "add_circle", _("Criar"), _("Criar cálculo (scripts e inputs)")
        )
        # A grid of figures in one figure (spec 23, 136).
        self.grids = ActivityButton(
            theme,
            "dashboard",
            _("Grids"),
            _("Unir figuras numa grade N×M (uma só figura)"),
        )
        self.rsync = ActivityButton(theme, "sync", _("Rsync"), _("Sincronizar com o cluster"))
        self._sync_scope = self.rsync.toolTip()  # what it would pull (spec 17 R1)
        self._cluster_tip = ""  # the reachability sentence and ``usuario@host`` (spec 129 R2)
        self.remote = ActivityButton(theme, "cloud_done", _("Cluster"), REMOTE_TIP, True)
        # "Histórico" (spec 119) is made the first time a cluster is configured (``set_cluster``):
        # without one the bar is the same as before.
        self.history: ActivityButton | None = None
        self.welcome_button = ActivityButton(
            theme, "home", _("Início"), _("Primeiros passos"), True
        )
        self.theme_button = ActivityButton(
            theme, "dark_mode", _("Tema"), _("Alternar tema (Ctrl+T)")
        )
        groups = (
            (self.tree, self.params, self.plots),
            (self.generate, self.new_calc, self.grids),
            (self.rsync, self.remote),
        )
        for number, group in enumerate(groups):
            if number:
                layout.addSpacing(4)
                layout.addWidget(activity_separator(), 0, Qt.AlignmentFlag.AlignHCenter)
                layout.addSpacing(4)
            for button in group:
                layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)
        self._column = layout
        layout.addWidget(self.welcome_button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.theme_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.tree.setChecked(True)

        self.tree.clicked.connect(self.explorer_requested)
        self.params.clicked.connect(self.params_requested)
        self.generate.clicked.connect(self.generate_requested)
        self.grids.clicked.connect(self.grids_requested)
        self.plots.clicked.connect(self.plots_requested)
        self.rsync.clicked.connect(self.sync_requested)
        self.remote.clicked.connect(self.remote_toggled)  # a click only: setChecked says nothing
        self.new_calc.clicked.connect(self.create_requested)
        self.welcome_button.clicked.connect(self.welcome_requested)
        self.theme_button.clicked.connect(self.theme_requested)
        theme.theme_changed.connect(self._sync_theme_button)
        theme.mode_changed.connect(self._sync_theme_button)
        theme.scale_changed.connect(self._on_scale_changed)
        self._sync_theme_button()

    def _on_scale_changed(self, _scale: float) -> None:
        self.setFixedWidth(scaled(ACTIVITY_WIDTH))
        for button in self.findChildren(ActivityButton):
            button.setFixedSize(activity_item_size())

    def set_plots_enabled(self, enabled: bool, reason: str = "") -> None:
        """Off in the cluster mode, with the ``reason`` in its tooltip."""
        self.plots.setEnabled(enabled)
        self.plots.setToolTip(_plots_tip() if enabled else reason)

    def page_buttons(self) -> list[ActivityButton]:
        """The buttons that are on while their page of the left panel is in view."""
        buttons = [self.tree, self.params, self.history]
        return [button for button in buttons if button is not None]

    def set_left_mode(self, mode: str) -> None:
        """The page of the left panel in view ("" when the panel is hidden)."""
        self.tree.setChecked(mode == "tree")
        self.params.setChecked(mode == "params")
        if self.history is not None:
            self.history.setChecked(mode == "history")

    def set_cluster(self, label: str, state: str) -> None:
        """The reachability dot of "Rsync" (none when the cluster is not configured), its sentence
        and ``usuario@host`` in the tooltip (spec 129 R2); "Histórico" only with a cluster (spec 119
        R1.1)."""
        self.rsync.set_dot(None if state == "disabled" else state)
        # Without a cluster the scope says why already ("Sincronização desligada: …").
        tip = LED_TIPS.get(state, state)
        self._cluster_tip = "" if state == "disabled" else "\n".join(t for t in (tip, label) if t)
        self._refresh_rsync_tip()
        if state != "disabled":
            self._history_button().setVisible(True)
        elif self.history is not None:
            self.history.setVisible(False)

    def _history_button(self) -> ActivityButton:
        if self.history is None:
            self.history = ActivityButton(
                self.theme,
                "history",
                _("Histórico"),
                _("Histórico das simulações submetidas pelo Lain"),
                True,
            )
            index = self._column.indexOf(self.remote) + 1
            self._column.insertWidget(index, self.history, 0, Qt.AlignmentFlag.AlignLeft)
            self.history.clicked.connect(self.history_requested)
        return self.history

    def set_sync_tooltip(self, text: str) -> None:
        """What "Rsync" would pull from the current folder (spec 17 R1)."""
        self._sync_scope = text
        self._refresh_rsync_tip()

    def _refresh_rsync_tip(self) -> None:
        parts = [part for part in (self._sync_scope, self._cluster_tip) if part]
        self.rsync.setToolTip("\n".join(parts))

    def _sync_theme_button(self, *_args) -> None:
        """Icon and tooltip say the current mode (spec 19 R1.3), not the one a click would pick."""
        self.theme_button.set_icon_name(THEME_ICONS[self.theme.mode])
        self.theme_button.setToolTip(_("Tema: {theme} · Ctrl+T").format(theme=self.theme.label()))
