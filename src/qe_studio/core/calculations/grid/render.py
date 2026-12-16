"""The grid figure: one ``SubFigure`` per position, each cell drawn by its own plot's module."""

from __future__ import annotations

import copy

import matplotlib
from matplotlib.figure import Figure, FigureBase, SubFigure
from matplotlib.transforms import ScaledTranslation

from ....i18n import _, ngettext
from ... import cancel
from ...plotting.cell_layout import fit_cell
from ...plotting.grid import panel_letter
from ...plotting.style import PlotStyle
from ..params import RenderInfo
from .data import GridCellData, GridDataset
from .params import GridParams

UNAVAILABLE = _("Plot indisponível: {}")
PAD = 0.6  # in font sizes, like ``draw.finish``'s ``tight_layout``


def cell_figures(figure: FigureBase, rows: int, cols: int) -> list[SubFigure]:
    """A ``SubFigure`` for every position, added in row-major order: ``position_of`` relies on it."""
    grid = figure.add_gridspec(rows, cols, left=0, right=1, bottom=0, top=1, wspace=0, hspace=0)
    return [figure.add_subfigure(grid[row, col]) for row in range(rows) for col in range(cols)]


def position_of(figure: Figure, cell: FigureBase, cols: int) -> tuple[int, int] | None:
    """The (row, col) of a cell ``SubFigure`` of a grid figure drawn by ``render_grid``."""
    for index, sub in enumerate(figure.subfigs):
        if sub is cell:
            return divmod(index, cols)
    return None


def render_grid(
    figure: FigureBase, dataset: GridDataset, params: GridParams, style: PlotStyle
) -> RenderInfo:
    spec = dataset.spec
    figure.clear()
    figure.set_facecolor(style.figure_bg)
    cells = cell_figures(figure, spec.rows, spec.cols)
    for cell in cells:  # empty positions show the grid's background, without axes
        cell.set_facecolor(style.figure_bg)
    drawn, notes = 0, []
    for index, data in enumerate(dataset.cells):  # in reading order (``build_grid_session``)
        cell = cells[data.cell.row * spec.cols + data.cell.col]
        letter = f"({panel_letter(index)})" if spec.letters else ""
        if data.session is None:
            message = UNAVAILABLE.format(data.error)
            cell.text(0.5, 0.5, message, ha="center", va="center", wrap=True, color=style.muted)
            notes.append(
                _("Célula ({row}, {col}): {error}").format(
                    row=data.cell.row + 1, col=data.cell.col + 1, error=data.error
                )
            )
            if letter:
                _draw_letter(cell, letter, params.font_size, style)
        else:
            _draw_cell(cell, data, params, letter)
            drawn += 1
    plots = ngettext("{drawn} gráfico", "{drawn} gráficos", drawn).format(drawn=drawn)
    summary = f"Grid {spec.rows}×{spec.cols} · {plots}"
    return RenderInfo((0.0, 1.0), (0.0, 1.0), summary, tuple(notes))


def _draw_letter(cell: SubFigure, letter: str, font_size: float, style: PlotStyle) -> None:
    """``(a)`` in the top left corner of the cell, a fixed distance in points from its edges."""
    inches = PAD * font_size / 72
    root = cell.get_figure(root=True)
    corner = cell.transSubfigure + ScaledTranslation(inches, -inches, root.dpi_scale_trans)
    cell.text(
        0,
        1,
        letter,
        transform=corner,
        ha="left",
        va="top",
        fontsize=font_size * 1.1,
        fontweight="bold",
        color=style.text,
    )


def _draw_cell(cell: SubFigure, data: GridCellData, params: GridParams, letter: str) -> None:
    """The plot as its session draws it; a title of the cell takes the place of the plot's own."""
    session = data.session
    assert session is not None
    cancel.check()  # a grid takes seconds: a superseded render stops between cells
    title = data.cell.title.strip() if params.show_titles else ""
    own = None
    if title:
        own = copy.copy(session.params)  # shallow: only the title differs
        own.title = ""
    style = session.style
    session.render(cell, style, own)
    font = (own or session.params).font_size
    with matplotlib.rc_context(style.rc(font)):  # mathtext is measured with the cell's fonts
        if title:
            cell.suptitle(title, fontsize=params.font_size * 1.1, color=style.text)
        if letter:  # before ``fit_cell``, which then keeps the axes below it, as below a title
            _draw_letter(cell, letter, params.font_size, style)
        fit_cell(cell, PAD * font)
