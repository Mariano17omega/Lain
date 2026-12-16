"""The "Gráficos" tab of the files column (spec 135): it scans the open project in a worker (when the
tab is shown, after a refresh, on another project), keeps the containers up to date with the
thumbnails, and answers their clicks. What is open, collapsed and the view are remembered.

It also builds what goes with the thumbnails: their maker, the stale warnings on open figures, the
strips of the folder tabs and the export of a selection.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QEvent, QObject, QSize, Qt, QThreadPool, QTimer, pyqtSignal

from ...core.plotting.gallery import (
    FolderFigures,
    container_of,
    exported_only,
    is_part_of,
    project_folders,
    scan_folder,
    scope_folders,
)
from ...core.plotting.names import PLOTS_DIR
from ...core.plotting.session import PlotSession
from ...core.plotting.thumbs import Thumb
from ...core.tasks import TaskGroup
from ...i18n import _
from ..widgets.common import IconButton
from ..widgets.plot.gallery import GalleryPanel
from ..widgets.plot.gallery_card import GalleryCard
from ..widgets.plot.plot_view import PlotView
from ..widgets.segmented import SegmentedControl
from .figure_open import open_figure, open_folder
from .figure_strips import FigureStrips
from .gallery_notice import empty_notice, scope_line
from .gallery_selection import GallerySelection
from .selection_export import SelectionExport
from .stale_figures import StaleFigures
from .thumb_reader import ThumbReader
from .thumbnails import ThumbnailMaker

if TYPE_CHECKING:
    from ..main_window import MainWindow

log = logging.getLogger(__name__)
TAB = "plots"
OPEN_KEY = "gallery/open"  # QSettings: the folders whose container is open
CLOSED_KEY = "gallery/closed_groups"  # "<folder>|<index of the group>"
LIST_KEY = "gallery/list"
SHOW_MS = 40  # folders arrive one by one: the list is laid out once per burst
MODE_ICON_PX = 14
ACTION_IDS = ("plot.gallery", "view.plots")


def _local_only() -> str:
    return _("Os gráficos são dos arquivos locais: saia do modo cluster.")


class GalleryController(QObject):
    compose_requested = pyqtSignal(object)  # list[PlotRef]: "Montar grade" (spec 136 R5)
    changed = pyqtSignal()  # the figures or a thumbnail changed (the palette lists them, spec 140)

    def __init__(self, window: MainWindow):
        super().__init__(window)
        self.window = window
        self.workflow = window.plot_workflow
        self.settings = window.settings
        theme = window.theme
        self.thumbnails = ThumbnailMaker(self.workflow, self)
        self.stale = StaleFigures(self.workflow, self)
        self.strips = FigureStrips(self.workflow, self.settings, self)
        self.exports = SelectionExport(self.workflow, lambda: window.config, self)
        self.panel = GalleryPanel(theme)
        self.folders: dict[Path, FolderFigures] = {}
        self._parts: dict[Path, Path] = {}  # a folder with no container → the one it is part of
        self._scope: Path | None = None  # the folder open in "Arquivos" (spec 143)
        self.selection = GallerySelection(
            lambda: self.folders,
            lambda: self.window.project.view_root,
            self.exports,
            self._mark,
            self.compose_requested.emit,
        )
        self.opened = self._stored(OPEN_KEY)
        self.closed = self._stored(CLOSED_KEY)
        self.as_list = self.settings.value(LIST_KEY, False, type=bool)

        self._pool = QThreadPool()  # no Qt parent: see core/tasks.py, "private pools"
        self._pool.setMaxThreadCount(1)  # one folder at a time, a folder before its subfolders
        self._scans = TaskGroup(self._pool)
        self.reader = ThumbReader(self.workflow, self.folders.get, self)
        self._cancelled = threading.Event()
        self._seen: set[Path] = set()  # the folders of the scan that runs
        self._dirty = True  # to be scanned when the tab is shown
        self._reveal: Path | None = None  # open and scroll to it once it arrives
        self._active: tuple[Path, str] | None = None  # the figure of the current tab
        self._show_timer = QTimer(self)
        self._show_timer.setSingleShot(True)
        self._show_timer.setInterval(SHOW_MS)
        self._show_timer.timeout.connect(self._show)

        self.collapse = IconButton(theme, "unfold_less", _("Recolher tudo"), size=MODE_ICON_PX)
        self.modes = self._build_modes()
        window.files.add_tab(
            TAB, "bubble_chart", _("Gráficos"), self.panel, (self.collapse, self.modes)
        )

    @classmethod
    def for_window(cls, window: MainWindow) -> GalleryController:
        controller = cls(window)
        controller._connect()
        return controller

    def _build_modes(self) -> SegmentedControl:
        modes = SegmentedControl()
        for key, text, icon in (
            ("grid", _("Miniaturas"), "grid_view"),
            ("list", _("Lista"), "view_list"),
        ):
            button = modes.add(key, "", text)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            button.setIconSize(QSize(MODE_ICON_PX, MODE_ICON_PX))
            button.setIcon(self.window.theme.icon(icon, "text_muted", "text", MODE_ICON_PX))
            button.setAccessibleName(text)
        modes.set_checked("list" if self.as_list else "grid")
        return modes

    def _connect(self) -> None:
        window = self.window
        window.files.tab_changed.connect(self._on_tab_changed)
        window.files.refreshed.connect(self._on_refreshed)
        window.files.installEventFilter(self)  # the column shown or hidden
        window.project.project_changed.connect(self._on_project)
        window.explorer.folder_selected.connect(self._on_folder_selected)
        window.remote.mode_changed.connect(self._on_cluster_mode)
        window.activity.plots_requested.connect(self._from_activity_bar)
        window.theme.theme_changed.connect(self._on_theme_changed)
        window.workspace.current_changed.connect(self._on_current_tab)
        self.workflow.figure_drawn.connect(self._on_figure_drawn)
        self.workflow.plot_ready.connect(self._on_plot_ready)
        self.workflow.export_finished.connect(self._on_exported)
        self.workflow.figure_set.sources_changed.connect(self.scan_one)
        self.thumbnails.made.connect(self._on_made)
        self.reader.read.connect(self._on_thumb)
        self.exports.prepared.connect(self.thumbnails.request)
        self.collapse.clicked.connect(self.collapse_all)
        self.modes.toggled.connect(self._on_mode)
        self.panel.selection.compose_requested.connect(self.selection.compose)
        self.panel.selection.export_requested.connect(self.selection.export)
        self.panel.selection.clear_requested.connect(self.selection.clear)

    # -- the tab ----------------------------------------------------------------------------------
    @property
    def shown(self) -> bool:
        """Is the tab in view?"""
        return self.window.files.shows_tab(TAB) and not self.window.files.isHidden()

    @property
    def scanning(self) -> bool:
        return self._pending() or self._show_timer.isActive()

    def show_tab(self) -> None:
        if self.window.remote.active:
            return
        self.window.panel_layout.set_panel_visible("grid", True)
        self.window.files.show_tab(TAB)

    def show_folder(self) -> None:
        """ "Ver gráficos da pasta" / "Ir para os gráficos" (R6): the tab, with the container of
        the selected folder open and in view."""
        if self.window.remote.active:
            return
        self._reveal = self._container(self.window.current_folder())
        self.show_tab()
        self._apply_reveal()

    def _from_activity_bar(self) -> None:
        self.show_folder()
        self._sync_button()

    def _on_tab_changed(self) -> None:
        self._sync_button()
        if self.shown:
            if self._dirty:
                self.scan()
            else:  # the dates may have changed since the last look
                self.reader.request_all(self.folders.values())
            self.stale.check_all()

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        if event is not None and event.type() in (
            QEvent.Type.ShowToParent,
            QEvent.Type.HideToParent,
        ):
            QTimer.singleShot(0, self._on_tab_changed)
        return False

    def _sync_button(self) -> None:
        self.window.activity.plots.setChecked(self.shown)

    def _on_cluster_mode(self) -> None:
        """The gallery is of local files: its ways in are off in the cluster mode."""
        local = not self.window.remote.active
        tip = "" if local else _local_only()
        for action_id in ACTION_IDS:
            self.window._actions[action_id].setEnabled(local)
        card = self.window.workspace.empty.cards["plot.gallery"]
        card.setEnabled(local)
        card.setToolTip(tip)
        self.window.activity.set_plots_enabled(local, tip)
        self._sync_button()

    # -- scanning ---------------------------------------------------------------------------------
    def scan(self) -> None:
        """Read the open project again; the containers in view stay until their folder is done."""
        self.cancel_scan()
        self._dirty = False
        self._cancelled = threading.Event()
        root = self.window.project.view_root
        for folder in [f for f in self.folders if not f.is_relative_to(root)]:
            del self.folders[folder]
        self._scans.submit(  # before the first _show(): its notice reads what is pending
            "list",
            project_folders,
            root,
            list(self.window.config.ui.hidden_dirs),
            self._cancelled.is_set,
            on_done=self._on_listed,
            on_error=self._on_scan_failed,
        )
        self._show()

    def ensure_scanned(self) -> None:
        """The palette needs the figures before the tab was ever shown."""
        if self._dirty and not self.window.remote.active:
            self.scan()

    def scan_one(self, folder: Path) -> None:
        """One folder again (its other folders were just chosen)."""
        if folder in self.folders:
            self._seen.add(folder)
            self._submit(folder)

    def _pending(self) -> bool:
        """Is a listing or a folder scan still to report? The group is the one count: a task
        submitted again for its key cancels the first and only the second calls back, and the group
        drops a task before its callback runs."""
        return len(self._scans) > 0

    def cancel_scan(self) -> None:
        self._cancelled.set()
        self._scans.cancel_all()
        self._seen = set()

    def _submit(self, folder: Path) -> None:
        sniff = self.workflow.service.sniff_cache.sniff
        self._scans.submit(
            str(folder),
            scan_folder,
            folder,
            sniff,
            self.workflow.memory,
            on_done=self._on_scanned,
            on_error=self._on_scan_failed,
        )

    def _on_listed(self, _key: str, folders: list[Path]) -> None:
        self._seen = set(folders)
        for folder in folders:
            self._submit(folder)
        self._finish_scan()

    def _on_scanned(self, key: str, data: FolderFigures | None) -> None:
        folder = Path(key)
        parent = self.folders.get(folder.parent)
        if data is None or (parent is not None and is_part_of(data, parent)):
            self.folders.pop(folder, None)
            if data is None:
                self._parts.pop(folder, None)
            else:
                self._parts[folder] = folder.parent
        else:
            self._parts.pop(folder, None)
            self.folders[folder] = data
            if not self._show_timer.isActive():
                self._show_timer.start()
        self._finish_scan()

    def _on_scan_failed(self, key: str, error: Exception) -> None:
        log.warning("folder: cannot read the figures of %s: %s", key, error)
        self._finish_scan()

    def _finish_scan(self) -> None:
        if self._pending():
            return
        for folder in [f for f in self.folders if f not in self._seen]:
            del self.folders[folder]
        self._parts = {c: p for c, p in self._parts.items() if c in self._seen}
        self._show_timer.stop()
        self._show()
        self._reveal = None

    def _show(self) -> None:
        root = self.window.project.view_root
        scope = self.scope
        scoped = scope_folders(self.folders, self._parts, scope)
        visible = [d for f in scoped if (d := exported_only(self.folders[f])) is not None]
        for card in self.panel.show_folders(visible, root):
            self._wire(card)
        self.selection.keep_in({(d.folder, e.kind) for d in visible for e in d.figures()})
        self._mark()
        self.panel.set_notice(
            "" if visible else empty_notice(searching=self._pending(), scope=scope, root=root)
        )
        self.panel.set_scope_line(scope_line(scope, root), str(scope))
        self._apply_reveal()
        self.changed.emit()

    def _on_refreshed(self) -> None:
        self._dirty = True
        if self.shown:
            self.scan()
        self.stale.check_all()
        self.strips.rescan()

    def _on_project(self, _project: object) -> None:
        self._dirty = True
        self.selection.picked.clear()
        if self.shown:
            self.scan()

    def _on_exported(self, paths: list[Path]) -> None:
        """A figure saved into ``plots/`` comes into the tab."""
        if not self._dirty:  # else the next scan reads it
            for folder in {p.parent.parent for p in paths if p.parent.name == PLOTS_DIR}:
                self.scan_one(folder)

    # -- thumbnails -------------------------------------------------------------------------------
    def _on_made(self, folder: Path, kind: str) -> None:
        self.reader.request(folder, kind)
        if folder not in self.folders and not self._pending():
            self._dirty = True  # a folder that appeared since the last scan

    def _on_thumb(self, folder: Path, kind: str, thumb: Thumb) -> None:
        if data := self.folders.get(folder):
            self.folders[folder] = data.with_thumb(kind, thumb)
        if card := self.panel.cards.get(folder):
            card.set_thumb(kind, thumb)
        self.strips.set_thumb(folder, kind, thumb)
        self.changed.emit()

    # -- the containers ---------------------------------------------------------------------------
    def _wire(self, card: GalleryCard) -> None:
        card.set_list(self.as_list)
        prefix = f"{card.folder}|"
        card.set_closed({int(k[len(prefix) :]) for k in self.closed if k.startswith(prefix)})
        card.set_open(str(card.folder) in self.opened)
        card.toggled.connect(self._on_card_toggled)
        card.open_requested.connect(self._open_folder)
        card.figure_requested.connect(self.open_figure)
        card.pick_toggled.connect(self.selection.toggle)
        card.group_toggled.connect(self._on_group_toggled)

    def open_container(self, folder: Path) -> None:
        self.opened.add(str(folder))
        self.settings.setValue(OPEN_KEY, sorted(self.opened))
        if card := self.panel.cards.get(folder):
            card.set_open(True)
            self._mark()

    def collapse_all(self) -> None:
        self.opened.clear()
        self.settings.setValue(OPEN_KEY, [])
        for card in self.panel.cards.values():
            card.set_open(False)

    def _on_card_toggled(self, folder: Path, open_: bool) -> None:
        self.opened ^= set() if (str(folder) in self.opened) == open_ else {str(folder)}
        self.settings.setValue(OPEN_KEY, sorted(self.opened))
        self._mark()

    def _on_group_toggled(self, folder: Path, index: int, open_: bool) -> None:
        key = f"{folder}|{index}"
        if open_:
            self.closed.discard(key)
        else:
            self.closed.add(key)
        self.settings.setValue(CLOSED_KEY, sorted(self.closed))
        self._mark()

    def _on_mode(self, key: str, on: bool) -> None:
        if on:
            self.as_list = key == "list"
            self.settings.setValue(LIST_KEY, self.as_list)
            for card in self.panel.cards.values():
                card.set_list(self.as_list)
            self._mark()

    def _on_theme_changed(self, _name: str) -> None:
        for key, icon in (("grid", "grid_view"), ("list", "view_list")):
            pixmap = self.window.theme.icon(icon, "text_muted", "text", MODE_ICON_PX)
            self.modes.buttons[key].setIcon(pixmap)

    def open_figure(self, folder: Path, kind: str) -> None:
        if data := self.folders.get(folder):
            open_figure(self.workflow, data, kind)

    def _open_folder(self, folder: Path) -> None:
        if card := self.panel.cards.get(folder):  # its data: the exported figures only
            open_folder(self.workflow, card.data)

    @property
    def scope(self) -> Path:
        """The folder open in "Arquivos": the top of what the tab shows (spec 143)."""
        root = self.window.project.view_root
        scope = self._scope
        return scope if scope is not None and scope.is_relative_to(root) else root

    def _container(self, folder: Path) -> Path:
        return container_of(folder, self.folders, self._parts) or folder

    def _apply_reveal(self) -> None:
        folder = self._reveal
        if folder is None or folder not in self.panel.cards:
            return
        self._reveal = None
        self.open_container(folder)
        self.panel.reveal(folder)

    def _on_folder_selected(self, folder: Path) -> None:
        """Another folder in "Arquivos": its containers, the first one open, no new scan (spec 143)."""
        self._scope = folder
        self._reveal = self._container(folder)
        if not self._dirty:
            self._show()
            if not self._pending():
                self._reveal = None

    # -- the active tab ---------------------------------------------------------------------------
    def _on_current_tab(self, widget: object) -> None:
        self._active = None
        if isinstance(widget, PlotView) and not widget.session.composite:
            self._active = (widget.session.folder, widget.session.kind)
        self._mark()

    def _on_figure_drawn(self, session: PlotSession) -> None:
        view = self.workflow.current_plot()
        if view is not None and view.session is session:
            self._on_current_tab(view)

    def _on_plot_ready(self, session: PlotSession) -> None:
        if not session.composite:
            self.open_container(session.folder)  # the folder opened opens its container
        self._on_current_tab(self.window.workspace.current())

    def _mark(self) -> None:
        """The container and figure of the current tab, and the selected figures."""
        picked = self.selection.picked
        picking = bool(picked)
        for folder, card in self.panel.cards.items():
            active = self._active is not None and self._active[0] == folder
            card.set_current(active, self._active[1] if self._active and active else "")
            card.set_picked({k for f, k in picked if f == folder}, picking)
        self.panel.selection.setVisible(picking)

    # -- closing ----------------------------------------------------------------------------------
    def cancel(self) -> None:
        """Window close: no scan, thumbnail, check or load of its own goes on."""
        self._show_timer.stop()
        self.cancel_scan()
        self.reader.cancel()
        self.stale.cancel()
        self.strips.cancel()
        self.exports.cancel()
        self.thumbnails.cancel()

    def shutdown(self, msecs: int) -> bool:
        self.cancel()
        scans = self._scans.shutdown(msecs)
        return self.thumbnails.shutdown(msecs) and scans

    def _stored(self, key: str) -> set[str]:
        value = self.settings.value(key, [])
        if isinstance(value, str):  # a list of one comes back as its string
            return {value} if value else set()
        return {str(item) for item in value or []}
