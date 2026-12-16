"""The "Figuras (por contêiner)" column of the "Grids" window (spec 136 R5): the open plots that have
no thumbnail, by name, then the generated figures of each folder as thumbnails.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import partial
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ....core.plotting.gallery import FolderFigures
from ....core.plotting.grid import PlotRef
from ....i18n import _
from ...theme.manager import ThemeManager
from ..common import clear_layout, set_variant
from .thumb import ThumbGrid, Thumbnail, ThumbShape

OpenPlot = tuple[str, PlotRef]  # its name and what a cell keeps of it


class GridPicker(QScrollArea):
    figure_picked = pyqtSignal(object, object)  # PlotRef, the PNG of its thumbnail or None

    def __init__(self, theme: ThemeManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.theme = theme
        self.thumbs: dict[tuple[Path, str], Thumbnail] = {}
        self.open_buttons: list[QPushButton] = []
        self._open: list[OpenPlot] = []
        self._folders: list[FolderFigures] | None = None  # None: still being read
        self._root = Path()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("gridPicker")
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 4, 0)
        column.setSpacing(4)
        self.list = QVBoxLayout()
        self.list.setSpacing(4)
        column.addLayout(self.list)
        self.notice = set_variant(QLabel(), "galleryMuted")
        self.notice.setWordWrap(True)
        column.addWidget(self.notice)
        column.addStretch(1)
        self.setWidget(content)
        self._rebuild()

    def set_open_plots(self, plots: Sequence[OpenPlot]) -> None:
        if list(plots) != self._open:
            self._open = list(plots)
            self._rebuild()

    def set_folders(self, folders: Sequence[FolderFigures], root: Path) -> None:
        """The project's figures; nothing is rebuilt (and the scroll stays) when none changed."""
        if self._folders is None or _shown(folders) != _shown(self._folders) or root != self._root:
            self._folders, self._root = list(folders), root
            self._rebuild()

    def _rebuild(self) -> None:
        clear_layout(self.list)
        self.thumbs, self.open_buttons = {}, []
        if self._open:
            self._add_title(_("Abertas"), _("Gráficos abertos sem miniatura"))
            for name, ref in self._open:
                self._add_open(name, ref)
        for data in self._folders or []:
            self._add_folder(data)
        notice = ""
        if self._folders is None:
            notice = _("Procurando gráficos…")
        elif not self._folders:
            notice = _("Nenhuma figura gerada no projeto. Abra um gráfico para gerá-lo.")
        self.notice.setText(notice)
        self.notice.setVisible(bool(notice))

    def _add_title(self, text: str, tip: str) -> None:
        label = set_variant(QLabel(text), "gridGroup")
        label.setToolTip(tip)
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.list.addWidget(label)

    def _add_open(self, name: str, ref: PlotRef) -> None:
        button = set_variant(QPushButton(name), "gridOpenPlot")
        button.setAutoDefault(False)
        button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        button.setToolTip("\n".join([name, *(str(path) for path in ref.paths)]))
        button.clicked.connect(partial(self._pick_open, ref))
        self.open_buttons.append(button)
        self.list.addWidget(button)

    def _add_folder(self, data: FolderFigures) -> None:
        folder = data.folder
        name = folder.name if folder == self._root else _relative(folder, self._root)
        self._add_title(name, str(folder))
        thumbs = []
        for entry in data.figures():
            thumb = Thumbnail(self.theme, entry, ThumbShape.CELL, pickable=False)
            thumb.setToolTip(f"{name} · {entry.name}")
            thumb.clicked.connect(partial(self._pick, folder))
            self.thumbs[(folder, entry.kind)] = thumb
            thumbs.append(thumb)
        self.list.addWidget(ThumbGrid(thumbs))

    def _pick(self, folder: Path, kind: str) -> None:
        thumb = self.thumbs[(folder, kind)]
        self.figure_picked.emit(PlotRef(folder, kind), thumb.entry.thumb.png)

    def _pick_open(self, ref: PlotRef, _checked: bool = False) -> None:
        self.figure_picked.emit(ref, None)


def _relative(folder: Path, root: Path) -> str:
    return folder.relative_to(root).as_posix() if folder.is_relative_to(root) else str(folder)


def _shown(folders: Sequence[FolderFigures]) -> list:
    return [(d.folder, [(e.kind, e.thumb) for e in d.figures()]) for d in folders]
