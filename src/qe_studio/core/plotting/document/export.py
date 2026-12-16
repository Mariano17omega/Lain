"""The export of a project (spec 146 R2–R8), whole, in one worker task: the figures drawn one at a
time, the notes read, ``main.tex`` written, the PDF made, and only then the destination touched.
Everything before that is in a temporary folder, so a cancellation or a failure leaves nothing.
"""

from __future__ import annotations

import logging
import re
import tempfile
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from ....i18n import _
from ... import cancel
from ...calculations.base import LoadError
from ...files.paths import real_path
from ...viewer.textfile import read_slice
from .drawing import Picture, Services, draw_figure
from .images import ImageFolder
from .latex import LatexError, compile_pdf, find_latex
from .markdown import own_markdown, user_markdown
from .methods import MethodWriter
from .outline import NOTES_NAME, FigureKey, FolderNode, sections
from .selection import Selection, TextKind
from .target import publish
from .tex import Document, Span
from .text import latex_path, latex_text

log = logging.getLogger(__name__)

NOTE_LIMIT = 1024 * 1024  # bytes: a bigger ``notes.md`` is not a note
NAMED = 3  # how many refused formulas and pictures of a note the notice names
# How a note is written: as it is; its formulas as text; its pictures left out too.
WHOLE, NO_FORMULAS, TEXT_ONLY = range(3)

Report = Callable[[str, int, int], None]  # the step, how many are done, of how many (0: unknown)


@dataclass(frozen=True)
class Request:
    """What was chosen in the window."""

    tree: FolderNode  # the project
    figures: frozenset[FigureKey]
    notes: frozenset[Path]
    descriptions: frozenset[FigureKey]
    methods: frozenset[FigureKey]
    folder: Path  # where it goes: ``<destination>/<project>``
    replace: bool = False  # the files of ``folder``, if it exists
    when: date = field(default_factory=date.today)

    @classmethod
    def of(cls, chosen: Selection, folder: Path, replace: bool = False) -> Request:
        return cls(
            chosen.tree,
            frozenset(chosen.figures),
            frozenset(chosen.notes),
            frozenset(chosen.texts(TextKind.DESCRIPTION)),
            frozenset(chosen.texts(TextKind.METHOD)),
            folder,
            replace,
        )


@dataclass(frozen=True)
class Problem:
    where: str
    reason: str


@dataclass(frozen=True)
class Outcome:
    folder: Path | None  # None: no figure could be drawn, nothing was created
    pdf: Path | None = None
    old_pdf: bool = False  # the PDF there is from the previous export
    left_out: tuple[Problem, ...] = ()  # figures and notes
    as_text: tuple[Problem, ...] = ()  # formulas and pictures of the notes
    no_latex: bool = False
    latex_error: LatexError | None = None


def export_project(request: Request, services: Services, report: Report) -> Outcome:
    """Worker. Raises ``OSError`` when the destination cannot be written, ``Cancelled`` when the task
    is cancelled; neither leaves anything there."""
    begun = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="lain-") as folder:
        job = _Job(request, Path(folder))
        job.draw(services, report)
        if request.figures and not job.pictures:
            return Outcome(None, left_out=tuple(job.left_out))
        job.read_notes()
        latex = find_latex()
        report(_("Gerando o PDF…") if latex else _("Escrevendo o main.tex…"), 0, 0)
        error = job.build(latex)
        target, pdf = job.publish(latex is not None and error is None)
    outcome = Outcome(
        target,
        pdf if pdf.is_file() else None,
        old_pdf=pdf.is_file() and (latex is None or error is not None),
        left_out=tuple(job.left_out),
        as_text=tuple(job.as_text),
        no_latex=latex is None,
        latex_error=error,
    )
    log.info(
        "export: project %s to %s: %d figures, %d notes, %d left out, PDF %s, in %.1f s",
        request.tree.name,
        target,
        len(job.pictures),
        len(job.notes),
        len(job.left_out),
        "no" if outcome.pdf is None or outcome.old_pdf else "yes",
        time.monotonic() - begun,
    )
    return outcome


class _Job:
    def __init__(self, request: Request, work: Path):
        self.request, self.work = request, work
        self.project = request.tree.folder
        self.images = ImageFolder(work, self.project)
        self.pictures: dict[FigureKey, Picture] = {}
        self.notes: dict[Path, str] = {}
        self.left_out: list[Problem] = []
        self.as_text: list[Problem] = []

    # -- what goes in ----------------------------------------------------------------------------
    def draw(self, services: Services, report: Report) -> None:
        items = [item for node in self.request.tree.walk() for item in node.figures]
        items = [item for item in items if item.key in self.request.figures]
        for number, item in enumerate(items, start=1):
            cancel.check()
            text = _("Desenhando {n} de {total}…").format(n=number, total=len(items))
            report(text, number - 1, len(items))
            try:
                self.pictures[item.key] = draw_figure(item.key, services, self.images)
            except cancel.Cancelled:
                raise
            except Exception as exc:  # one bad figure must not stop the others
                where = f"{item.name} ({self._path(item.key.folder)})"
                self.left_out.append(Problem(where, _reason(exc)))
        cancel.check()

    def read_notes(self) -> None:
        for node in self.request.tree.walk():
            if not node.has_note or node.folder not in self.request.notes:
                continue
            cancel.check()
            try:
                self.notes[node.folder] = _read_note(node.folder / NOTES_NAME, self.project)
            except (OSError, ValueError) as exc:
                reason = exc.strerror or str(exc) if isinstance(exc, OSError) else str(exc)
                self.left_out.append(Problem(self._note_name(node.folder), reason))

    # -- main.tex and the PDF --------------------------------------------------------------------
    def build(self, latex: Path | None) -> LatexError | None:
        """``main.tex`` and, with ``latex``, the PDF. A note never stops it (R7): the one where LaTeX
        stopped is written again with less of its own, and when that does not help, or the error is
        not in one of them, all of them are. If it still fails, the notes are not to blame and
        stay as they are."""
        plain: dict[Path, int] = {}
        spans = self._write(plain)
        if latex is None:
            return None
        error = compile_pdf(latex, self.work)
        while error is not None and error.ran and (more := self._plainer(error, spans, plain)):
            log.info("export: LaTeX stopped (%s); notes written again with less", error.text)
            plain = more
            spans = self._write(plain)
            error = compile_pdf(latex, self.work)
        if error is not None and plain:
            self._write({})
            error = compile_pdf(latex, self.work)
        if error is not None:
            log.warning("export: LaTeX failed at line %s: %s", error.line, error.text)
        return error

    def _plainer(
        self, error: LatexError, spans: Iterable[Span], plain: dict[Path, int]
    ) -> dict[Path, int] | None:
        """How to write the notes next, or None when there is nothing left to take out."""
        at = next((s for s in spans if error.line and s.first <= error.line <= s.last), None)
        if at is not None and (level := plain.get(Path(at.source), WHOLE)) < TEXT_ONLY:
            return {**plain, Path(at.source): level + 1}
        everything = dict.fromkeys(self.notes, TEXT_ONLY)
        return everything if everything != plain and everything else None

    def _write(self, plain: dict[Path, int]) -> list[Span]:
        self.as_text.clear()
        document = Document(self.request.tree.name, self.request.when)
        methods = MethodWriter()
        found = sections(self.request.tree, self.pictures.__contains__, self.notes.__contains__)
        for section in found:
            document.heading(section.level, section.title)
            if section.note:
                level = plain.get(section.folder, WHOLE)
                document.add(self._note(section.folder, level), str(section.folder))
            for key in section.figures:
                self._figure(document, methods, key)
        if references := methods.references():
            document.add(references)
        tex, spans = document.source()
        (self.work / "main.tex").write_text(tex, encoding="utf-8", newline="\n")
        return spans

    def _note(self, folder: Path, level: int) -> str:
        def picture(address: str) -> str | None:
            return self.images.copy(folder, address) if level < TEXT_ONLY else None

        rendered = user_markdown(self.notes[folder], picture, formulas=level < NO_FORMULAS)
        items = [f"${formula}$" for formula in rendered.refused] + rendered.missing_images
        if items:
            names = "; ".join(items[:NAMED]) + (" …" if len(items) > NAMED else "")
            reason = _("saiu como texto: {items}").format(items=names)
            self.as_text.append(Problem(self._note_name(folder), reason))
        return rendered.tex

    def _figure(self, document: Document, methods: MethodWriter, key: FigureKey) -> None:
        picture = self.pictures[key]
        label = "fig:" + Path(picture.image).stem
        document.figure(picture.image, self._caption(key, picture), label, picture.size)
        if key in self.request.descriptions and picture.description:
            document.below_figure(_("Descrição"), own_markdown(picture.description))
        if key in self.request.methods and (text := methods.write(picture.method, label)):
            document.below_figure(_("Método"), text)

    def _caption(self, key: FigureKey, picture: Picture) -> str:
        # ``κ_e``, ``ZT_e``: Lain's own names, where the underscore is an index.
        name = re.sub(r"\\_(\w)", r"\\textsubscript{\1}", latex_text(picture.name))
        path = latex_path(self._path(key.folder))
        if not picture.formula:
            return f"{name} ({path})"
        formula = latex_text(picture.formula)
        return _("{name} de {formula} ({path})").format(name=name, formula=formula, path=path)

    def _path(self, folder: Path) -> str:
        """``folder`` from the project; the project's own folder by its name."""
        return (
            folder.relative_to(self.project).as_posix() if folder != self.project else folder.name
        )

    def _note_name(self, folder: Path) -> str:
        return (folder / NOTES_NAME).relative_to(self.project).as_posix()

    # -- the destination -------------------------------------------------------------------------
    def publish(self, with_pdf: bool) -> tuple[Path, Path]:
        """Where it went, and where its PDF is or would be. The PDF goes first: if a viewer holds the
        old one, nothing has changed yet."""
        pdf = f"{self.project.name}.pdf"
        files: dict[str, Path] = {pdf: self.work / "main.pdf"} if with_pdf else {}
        files.update(self.images.files())
        files["main.tex"] = self.work / "main.tex"
        if not with_pdf and (log_file := self.work / "main.log").is_file():
            files["main.log"] = log_file
        folder = publish(files, self.request.folder, self.request.replace)
        return folder, folder / pdf


def _read_note(path: Path, project: Path) -> str:
    """Raises ``ValueError`` (a message for the user) or ``OSError``."""
    if not real_path(path).is_relative_to(real_path(project)):
        raise ValueError(_("é um link para fora do projeto"))
    if path.stat().st_size > NOTE_LIMIT:
        raise ValueError(_("passa de 1 MB"))
    return read_slice(path).text.removeprefix("\ufeff")


def _reason(error: Exception) -> str:
    if isinstance(error, LoadError):
        return str(error)
    log.warning("export: a figure of the project failed", exc_info=error)
    return f"{type(error).__name__}: {error}"
