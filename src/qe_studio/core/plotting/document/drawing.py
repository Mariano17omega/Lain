"""One figure of the document (spec 146 R2): loaded again from its data, with its own settings, and
saved as a vector PDF. For workers.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import matplotlib

from ...calculations.base import SniffFn, Stores
from ...calculations.figure_text import MethodBlock
from ...config import AppConfig
from ...detection import FolderTarget
from ...project.folder_memory import FolderMemory
from ..export import render_figure
from ..mpl_lock import MPL_LOCK
from ..plot_file import read_plot_file
from ..session import PlotSession, build_session, load_plot
from .images import ImageFolder
from .outline import FigureKey

CM_PER_INCH = 2.54


@dataclass(frozen=True)
class Services:
    """What a figure is loaded with: the window's own."""

    config: AppConfig
    sniff: SniffFn
    memory: FolderMemory
    stores: Stores
    open_plots: Mapping[FigureKey, PlotSession] = field(default_factory=dict)  # copies


@dataclass(frozen=True)
class Picture:
    image: str  # its path in ``main.tex``
    size: tuple[float, float]  # cm
    name: str
    formula: str
    description: str  # Markdown
    method: tuple[MethodBlock, ...]


def draw_figure(key: FigureKey, services: Services, images: ImageFolder) -> Picture:
    """``key`` drawn from the data on disk now, with the settings of its open tab if there is one,
    else the saved ones. Raises ``LoadError`` (a message for the user) or any error of the parsing."""
    target = FolderTarget(key.folder, key.kind, services.sniff, services.memory)
    result, dataset = load_plot(target, services.sniff)
    session, _warnings = build_session(
        result,
        dataset,
        services.config,
        read_plot_file(result.folder, result.kind),
        services.memory,
        services.open_plots.get(key),
        services.stores,
    )
    module, params, style = session.module, session.params, session.style
    image = images.new(key.folder, module.export_stem(params), ".pdf")
    with MPL_LOCK:
        figure = render_figure(module, dataset, params, style, params.export_dpi)
        with matplotlib.rc_context(style.rc(params.font_size)):
            figure.savefig(images.work / image, format="pdf", facecolor=figure.get_facecolor())
    width, height = params.figure_size
    return Picture(
        image,
        (width * CM_PER_INCH, height * CM_PER_INCH),
        module.display_name,
        module.formula(dataset) or "",
        module.explanation,
        module.method(dataset, params),
    )
