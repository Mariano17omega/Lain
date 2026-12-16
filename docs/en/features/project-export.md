# Export a project

**Tools › Export project…** gathers the plots of a [project](projects.md) in a LaTeX document and a PDF, with chapters and
sections that follow the folders.

1. Choose the project and check the folders, the figures and the notes. The **Status** column is the one of the
   [Gráficos tab](../plots/index.md#the-graficos-tab). The figures already generated and the stale ones start checked; one that
   was not generated yet can be checked too.
2. In **Save to**, choose a folder outside the simulations. Lain remembers it the next time.
3. **Export** draws one figure at a time and creates the PDF. **Cancel** stops everything and leaves nothing in the
   destination.

The chosen folder gets one with the project's name:

```text
ilita/
├── Imagens/      # one PDF image per figure, and the pictures of the notes
├── main.tex      # the document, to edit
└── ilita.pdf
```

If it is already there, Lain asks: **Replace** changes `main.tex`, the images and the PDF and keeps the other files;
**Create ilita_2** leaves the old one as it is. Nothing is written in the folders of the simulations.

## What the document has

A folder of the first level is a chapter, the ones inside it are sections, and so on, in natural order. Only folders with
something checked appear. Each has its note and then its figures, drawn with the current data and the saved settings (or
those of the open tab). The caption has the name of the figure, the chemical formula and the folder.

| Option | What it includes |
|---|---|
| **Include notes** | the `notes.md` file of each folder |
| **Include descriptions** | what the figure shows, what to expect and how to read it |
| **Include methods and equations** | where the data come from, what is computed and the numbered equations, with the references at the end |

The description and the method start checked only in the first figure of each type, and the **Description** and **Method**
columns change that figure by figure. The texts are ready-made, the same for every calculation, and quote no values: check
that they hold for yours. The method follows what was drawn. The surface correction, the chosen direction or the 2D layer,
for example, appear only if the figure used them. An equation that serves several figures is written once, and the others
point to it.

## Notes (`notes.md`)

Write a file named `notes.md`, in Markdown, in any folder of the project: one per folder at most, and always optional. Lain
only reads it. A folder that has only a note is also in the document.

- Each line of the note stays a line.
- Headings, bold, italics, lists, tables, code and links work. The headings of a note are not in the table of contents.
- LaTeX formulas go between `$…$`, or between `$$…$$` on a line of their own.
- `![caption](photo.png)` includes a PNG, JPG or PDF picture that is inside the project.

A formula with an error, or with a command that is not mathematics, comes out as text, and the final notice says in which
note. The same goes for a picture that was not found. HTML comes out as text.

## The PDF needs LaTeX

Lain looks for `pdflatex` on the `PATH` and in the usual folder of TinyTeX or TeX Live
([how to install it](../installation.md#latex-optional)). Without it, the window says so beforehand, and only `main.tex`
and the images are created.

If LaTeX stops at an error, the window shows the error and its line, and the whole log is in `main.log`. A figure that
could not be drawn is left out, and the final list says why.

!!! note "Editing and compiling again"
    The folder stands on its own: it can be copied or sent to Overleaf. To compile after editing, run `pdflatex main.tex` two
    or three times, until the table of contents and the references are right.
