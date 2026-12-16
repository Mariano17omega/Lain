# Grids

The **Grids** button (activity bar; *Plots ▸ Grids…* menu) combines figures into one, N × M (up to 6 × 6), as in a
paper. The window is the preview of the grid itself.

## Putting it together

1. Choose **Linhas** (rows) and **Colunas** (columns) with − and +. Shrinking over a filled cell asks first.
2. Click a cell and then a figure on the right. The selection moves to the next empty cell.
3. With a filled cell selected, **Título** replaces the figure's title (empty: its own) and **Tirar da célula** empties
   it.
4. **Gerar** saves the grid and opens it in a tab.

On the right, **Figuras (por contêiner)** holds the figures already generated (with a
[thumbnail](index.md#the-graficos-tab)) of every folder of the project, open or not. The **Abertas** (open) group lists by
name the open plots that have no thumbnail: bands with DOS, copies from the cluster, previews of one output and folders
outside the project. A cell of an open plot uses the adjustments its tab has at that moment; the others, those of the
folder's `.plot`.

In the **Gráficos** tab, select several thumbnails and use **Montar grade**: it opens a new grid holding them, in the
tab's order, ⌈√n⌉ columns wide.

## Letters and saved grids

- **Letras (a), (b)…** puts a letter in the corner of each panel, in reading order. It starts on in a new grid; a grid
  saved before this option opens with it off.
- **Grades salvas** lists the project's grids (in `.lain/`); a click opens one, asking first when there are unsaved
  changes. **Salvar** asks before replacing another one of the same name, and **Excluir** deletes the one in **Nome**.

In the grid's tab, `cell_width`/`cell_height` set the size of each cell, and it exports like any plot (PNG/SVG/PDF).
The individual plots can be hidden with **Workspace** in the top bar's selector.

Code: `core/calculations/grid/`, `core/plotting/grid.py`, `grid_draft.py`, `grid_figures.py`, `grid_session.py`,
`core/project/grid_store.py`, `ui/plot/grids_controller.py`, `ui/dialogs/grid_dialog.py`.
