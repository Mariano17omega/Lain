"""Panel layout of the main window (spec 1 R3, spec 3): which panels show, their widths, and the
window state kept in QSettings (``window/geometry``, ``layout/*``, ``files/*``).

Knows nothing of plots or sync: the workflow asks for a panel through the main window.
"""

from __future__ import annotations

from PyQt6.QtCore import QObject, QSettings
from PyQt6.QtWidgets import QMainWindow, QSplitter, QStackedWidget, QWidget

from ..widgets.files.file_grid import FilePanel
from ..widgets.files.fs_model import SORT_DATE, SORT_NAME, SORT_SIZE
from ..widgets.shell.bars import ActivityBar
from ..widgets.shell.top_bar import TopBar

PANELS: tuple[str, ...] = ("tree", "grid", "workspace")  # splitter order
DEFAULT_PANEL_WIDTHS = {"tree": 280, "grid": 320, "workspace": 840}
PARAMS_PAGE = 1  # the plot parameters in the left panel (0: the explorer tree)


def fit_widths(
    weights: dict[str, int], minimums: dict[str, int], available: int, keep: str | None = None
) -> dict[str, int]:
    """Split ``available`` px among panels in proportion to ``weights``, none below its minimum.

    ``keep`` (a panel shown again) gets its weight as width, reduced until the others fit.
    """
    rest = dict(weights)
    sizes: dict[str, int] = {}
    if keep is not None:
        room = available - sum(minimums[name] for name in rest if name != keep)
        sizes[keep] = max(min(rest.pop(keep), room), minimums[keep])
        available -= sizes[keep]
    while True:
        total = sum(rest.values()) or 1
        pinned = [name for name, w in rest.items() if available * w / total < minimums[name]]
        if not pinned:
            break
        for name in pinned:
            sizes[name] = minimums[name]
            available -= minimums[name]
            del rest[name]
    names = list(rest)
    total = sum(rest.values()) or 1
    for name in names[:-1]:
        sizes[name] = round(available * rest[name] / total)
    if names:  # the last one takes the rounding remainder, so the sum is exact
        sizes[names[-1]] = available - sum(sizes[name] for name in names[:-1])
    return sizes


def fill_last(widths: dict[str, int], minimums: dict[str, int], available: int) -> dict[str, int]:
    """Every panel of ``widths`` but the last keeps its width and the last one takes the rest of
    ``available`` (spec 129 R6). When the rest is below the last one's minimum, the others shrink
    in proportion (``fit_widths``) and it gets its minimum."""
    names = list(widths)
    last, others = names[-1], names[:-1]
    rest = available - sum(widths[name] for name in others)
    if rest >= minimums[last] or not others:
        return {**{name: widths[name] for name in others}, last: max(rest, minimums[last])}
    shrunk = fit_widths(
        {name: widths[name] for name in others}, minimums, available - minimums[last]
    )
    return {**shrunk, last: minimums[last]}


class LayoutController(QObject):
    def __init__(
        self,
        window: QMainWindow,
        splitter: QSplitter,
        panels: dict[str, QWidget],
        top_bar: TopBar,
        activity: ActivityBar,
        settings: QSettings,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.window, self.splitter, self.panels = window, splitter, panels
        self.top_bar, self.activity, self.settings = top_bar, activity, settings
        left = panels["tree"]
        assert isinstance(left, QStackedWidget)
        self.left = left
        # What "tree" shows: the explorer, or the cluster's tree in the cluster mode (spec 65).
        self.tree_page: QWidget | None = left.widget(0)
        # The other pages of the left panel, by mode: "params", "history" (spec 119) …
        self._pages: dict[str, QWidget] = {}
        params = left.widget(PARAMS_PAGE)
        if params is not None:
            self._pages["params"] = params
        files = panels["grid"]
        assert isinstance(files, FilePanel)
        self.files = files
        for name in PANELS:
            splitter.addWidget(panels[name])
        # Working width of each panel, kept while it is hidden (spec 1 R3). Sizes set by
        # _apply_panel_layout; while the splitter still shows them, the working widths stand.
        self.panel_widths: dict[str, int] = dict(DEFAULT_PANEL_WIDTHS)
        self._applied_sizes: list[int] | None = None
        splitter.splitterMoved.connect(self._on_splitter_moved)
        top_bar.panel_toggled.connect(self.set_panel_visible)
        activity.explorer_requested.connect(self.toggle_tree)

    # -- panels ---------------------------------------------------------------------------------
    def show_tree(self) -> None:
        self.set_left_mode("tree")

    def toggle_tree(self) -> None:
        """The sidebar "Árvore": hides the tree when it is in view, else shows it (spec 62 R1)."""
        self.toggle_left("tree")

    def toggle_left(self, mode: str) -> None:
        """A sidebar button of a page ("Árvore", "Histórico"): hides the left panel when that page
        is in view, else shows it there."""
        if self.left_shown(mode):
            self.set_panel_visible("tree", False)
        else:
            self.set_left_mode(mode)

    def add_left_page(self, mode: str, page: QWidget) -> None:
        """A page of the left panel, shown by ``set_left_mode(mode)`` (spec 119: "history")."""
        if self.left.indexOf(page) < 0:
            self.left.addWidget(page)
        self._pages[mode] = page

    def left_shown(self, mode: str) -> bool:
        """Is the page of ``mode`` in view in the left panel?"""
        return not self.panels["tree"].isHidden() and self.left_mode() == mode

    def left_mode(self) -> str:
        """The mode of the page the left panel is on ("" for none of them)."""
        current = self.left.currentWidget()
        if current is not None and current is self.tree_page:
            return "tree"
        return next((mode for mode, page in self._pages.items() if page is current), "")

    def _page(self, mode: str) -> QWidget | None:
        return self.tree_page if mode == "tree" else self._pages.get(mode)

    def _on_tree_page(self) -> bool:
        return self.left.currentWidget() is self.tree_page

    def set_tree_page(self, page: QWidget) -> None:
        """The page ``tree`` stands for (spec 65: the cluster's tree, or the explorer again). The
        left panel switches to it when it was on the tree page, not on the plot parameters."""
        if self.left.indexOf(page) < 0:
            self.left.addWidget(page)
        on_tree = self._on_tree_page()
        self.tree_page = page
        if on_tree:
            self.left.setCurrentWidget(page)

    def set_left_mode(self, mode: str) -> None:
        """``tree`` (the tree page), ``params`` (plot parameters) or another page added with
        ``add_left_page`` in the left panel, shown."""
        page = self._page(mode)
        if page is not None:
            self.left.setCurrentWidget(page)
        self.set_panel_visible("tree", True)

    def set_panel_visible(self, panel: str, visible: bool) -> None:
        widget = self.panels[panel]
        if widget.isHidden() == visible:
            self._sync_panel_widths()
            widget.setVisible(visible)
            self._apply_panel_layout()
        self.top_bar.set_toggle(panel, visible)
        if panel == "tree":
            self.sync_left_buttons()

    def sync_left_buttons(self) -> None:
        """A sidebar button of a page is on only while its page is in view (also after a click
        that showed nothing: "Ajustes" without a plot)."""
        buttons = self.activity.page_buttons()
        for button in buttons:
            button.blockSignals(True)
        shown = not self.panels["tree"].isHidden()
        self.activity.set_left_mode(self.left_mode() if shown else "")
        for button in buttons:
            button.blockSignals(False)

    def _on_splitter_moved(self, _pos: int, _index: int) -> None:
        self._sync_panel_widths()

    def _shown(self) -> list[str]:
        return [name for name in PANELS if not self.panels[name].isHidden()]

    def _sync_panel_widths(self) -> None:
        """Take sizes the user changed (dragged divider, resized window) as working widths.

        While the splitter still shows the sizes set by ``_apply_panel_layout`` the working
        widths stand, so hiding and showing a panel back restores the layout exactly. The last
        column shown only fills the rest (spec 129 R6): its size is never a working width.
        """
        if not self.splitter.isVisible():
            return  # not laid out yet
        sizes = self.splitter.sizes()
        if self._applied_sizes is None:
            # First look after the window was shown: that layout came from the working widths.
            self._applied_sizes = sizes
            return
        if sizes == self._applied_sizes:
            return
        shown = self._shown()
        last = shown[-1] if shown else None
        for name, size in zip(PANELS, sizes, strict=True):
            if size > 0 and name != last:  # hidden panels report 0
                self.panel_widths[name] = size

    def _apply_panel_layout(self) -> None:
        """Resize the panels after one was shown or hidden (spec 1 R3, spec 129 R6).

        Every column shown keeps its working width and the last one takes the rest of the
        window, and the window's resizes too: with the Workspace hidden the Grade reaches the
        right edge, and showing it again gives the widths back.
        """
        shown = self._shown()
        for index, name in enumerate(PANELS):
            self.splitter.setStretchFactor(index, int(bool(shown) and name == shown[-1]))
        self.splitter.refresh()  # handle visibility now, not on the next LayoutRequest
        widths = {name: self.panel_widths[name] for name in shown}
        visible = self.splitter.isVisible()
        if visible and shown:
            handles = self.splitter.handleWidth() * (len(shown) - 1)
            available = self.splitter.contentsRect().width() - handles
            minimums = {name: self.panels[name].minimumWidth() for name in shown}
            widths = fill_last(widths, minimums, available)
        # Before the first show the working widths go in as is; the first layout scales them.
        self.splitter.setSizes([widths.get(name, 0) for name in PANELS])
        self._applied_sizes = self.splitter.sizes() if visible else None

    # -- state ----------------------------------------------------------------------------------
    def restore(self) -> None:
        settings = self.settings
        geometry = settings.value("window/geometry")
        if geometry is not None:
            self.window.restoreGeometry(geometry)
        # Keys before spec 3: window/splitter (raw sizes, 0 for hidden panels), window/grid_visible.
        for key in ("layout/panel_widths", "window/splitter"):
            widths = [int(w) for w in settings.value(key, [], type=list)]
            if len(widths) == len(PANELS) and min(widths) > 0:
                self.panel_widths = dict(zip(PANELS, widths, strict=True))
                break
        grid_visible = settings.value("window/grid_visible", True, type=bool)
        settings.remove("window/splitter")
        settings.remove("window/grid_visible")
        self.set_panel_visible("tree", settings.value("layout/tree_visible", True, type=bool))
        self.set_panel_visible(
            "grid", settings.value("layout/grid_visible", grid_visible, type=bool)
        )
        # Tabs are not restored, so the workspace would open empty (spec 1 R1).
        self.set_panel_visible("workspace", False)
        self.files.set_grid_mode(settings.value("files/grid_mode", True, type=bool))
        sort = settings.value("files/sort", SORT_NAME, type=int)
        self.files.set_sort(sort if sort in (SORT_NAME, SORT_SIZE, SORT_DATE) else SORT_NAME)

    def save(self) -> None:
        settings = self.settings
        settings.setValue("window/geometry", self.window.saveGeometry())
        self._sync_panel_widths()
        settings.setValue("layout/panel_widths", [self.panel_widths[n] for n in PANELS])
        settings.setValue("layout/tree_visible", not self.left.isHidden())
        settings.setValue("layout/grid_visible", not self.files.isHidden())
        settings.setValue("files/grid_mode", self.files.grid_mode)
        settings.setValue("files/sort", self.files.sort_column)
