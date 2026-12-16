"""``main.tex`` (spec 146 R2–R4): a ``report`` that plain ``pdflatex`` compiles with the packages of
TinyTeX's basic installation, without ``babel`` (which has no Portuguese there): the names LaTeX
writes by itself ("Capítulo", "Figura") are set here, in the language of the interface.

``Document`` is filled in order and remembers which lines came from which note, so that an error of
LaTeX can be traced to the note that caused it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import NamedTuple

from ....i18n import _, current_language
from .outline import LAST_LEVEL
from .text import declarations, latex_path, latex_text

IMAGES_DIR = "Imagens"  # a name on disk: the same in both languages
COMMANDS = ("chapter", "section", "subsection", "subsubsection", "paragraph", "subparagraph")
# The page of the preamble (A4, 2.5 cm margins), in cm, and about what a title and a caption take.
TEXT_WIDTH, TEXT_HEIGHT = 16.0, 24.7
TALLEST = 0.75 * TEXT_HEIGHT  # ``\\fitted``
CHAPTER_HEIGHT, TITLE_HEIGHT, CAPTION_HEIGHT = 5.0, 1.3, 2.4

_PREAMBLE = r"""\documentclass[11pt,a4paper]{report}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{lmodern}
\usepackage{textcomp}
\usepackage{amsmath,amssymb}
\usepackage{array,longtable}
\usepackage{graphicx}
\usepackage{float}
\usepackage[margin=2.5cm]{geometry}
\usepackage[unicode,hidelinks]{hyperref}
"""
_LAYOUT = r"""
% Every folder level is numbered and listed; the last two have their title on a line of its own.
\setcounter{secnumdepth}{5}
\setcounter{tocdepth}{5}
\makeatletter
\renewcommand\paragraph{\@startsection{paragraph}{4}{\z@}%
  {-3.25ex \@plus -1ex \@minus -.2ex}{1.5ex \@plus .2ex}{\normalfont\normalsize\bfseries}}
\renewcommand\subparagraph{\@startsection{subparagraph}{5}{\z@}%
  {-3.25ex \@plus -1ex \@minus -.2ex}{1.5ex \@plus .2ex}{\normalfont\normalsize\bfseries\itshape}}
% Room in the table of contents for the numbers of the deep levels (1.2.3.4.5.6).
\renewcommand*\l@section{\@dottedtocline{1}{1.5em}{2.6em}}
\renewcommand*\l@subsection{\@dottedtocline{2}{4.1em}{3.4em}}
\renewcommand*\l@subsubsection{\@dottedtocline{3}{7.5em}{4.2em}}
\renewcommand*\l@paragraph{\@dottedtocline{4}{9.5em}{5.0em}}
\renewcommand*\l@subparagraph{\@dottedtocline{5}{11.5em}{5.8em}}
% A picture keeps its size, and shrinks only past the text's width or 75 % of its height.
\newsavebox\lainbox
\newcommand\fitted[1]{%
  \sbox\lainbox{\includegraphics{#1}}%
  \ifdim\wd\lainbox>\linewidth\sbox\lainbox{\resizebox{\linewidth}{!}{\usebox\lainbox}}\fi
  \ifdim\ht\lainbox>.75\textheight
    \sbox\lainbox{\resizebox{!}{.75\textheight}{\usebox\lainbox}}\fi
  \usebox\lainbox}
% Page room for a title and the figure under it, or a new page (as the needspace package does).
\newcommand\roomfor[1]{\par\begingroup\setlength\dimen@{#1}%
  \vskip\z@\@plus\dimen@\penalty-100\vskip\z@\@plus-\dimen@
  \vskip\dimen@\penalty9999\vskip-\dimen@\vskip\z@skip\endgroup}
\makeatother
\setlength{\parindent}{0pt}
\setlength{\parskip}{6pt plus 2pt minus 1pt}
\setlength{\emergencystretch}{3em}
\raggedbottom
% A figure stays where it is written, in the section of its folder (float's H).
\newcommand\plotfigure[3]{\begin{figure}[H]\centering\fitted{#1}\caption{#2}\label{#3}\end{figure}}
% What comes after a figure: what it shows, how it was made.
\newcommand\figureheading[1]{\par\medskip{\bfseries #1\par}\nopagebreak}
% The titles, the rule, the code and the pictures of a note (notes.md).
\newcommand\notetitle[1]{\par\medskip{\large\bfseries #1\par}\nopagebreak}
\newcommand\notesubtitle[1]{\par\medskip{\bfseries #1\par}\nopagebreak}
\newcommand\notesmalltitle[1]{\par\medskip{\bfseries\itshape #1\par}\nopagebreak}
\newcommand\noterule{\par\noindent\rule{\linewidth}{0.4pt}\par}
\newenvironment{notecode}{\par\medskip\begingroup\small\ttfamily\raggedright}%
  {\par\endgroup\medskip}
\newcommand\noteimage[2]{\par{\centering\fitted{#1}\par}{\centering\small\itshape #2\par}}
"""
# Without babel there are no Portuguese hyphenation patterns: better none than the English ones.
_NO_HYPHENS = r"""\hyphenpenalty=10000
\exhyphenpenalty=10000
"""


class Span(NamedTuple):
    """The lines of ``main.tex`` (from 1, both included) that came from ``source``."""

    first: int
    last: int
    source: str


@dataclass
class Document:
    title: str
    when: date
    _body: list[str] = field(default_factory=list)
    _marked: list[tuple[int, int, str]] = field(default_factory=list)  # (first, last) in the body
    _titles: list[int] = field(default_factory=list)  # the levels since the last content

    @property
    def _lines(self) -> int:
        return sum(piece.count("\n") for piece in self._body)

    def add(self, tex: str, source: str = "") -> None:
        """``tex`` on lines of its own; ``source`` names the note it came from."""
        self._titles.clear()
        first = self._lines
        self._body.append(tex.rstrip("\n") + "\n\n")
        if source:
            self._marked.append((first + 1, self._lines, source))

    def heading(self, level: int, title: str) -> None:
        command = COMMANDS[min(level, LAST_LEVEL)]
        self._body.append(f"\\{command}{{{latex_path(title)}}}\n\n")
        self._titles.append(level)

    def figure(self, image: str, caption: str, label: str, size: tuple[float, float]) -> None:
        """``caption`` is LaTeX; ``size`` is the picture's, in cm. The titles right above it stay on
        its page, unless all of them together do not fit on one."""
        width, height = size
        height = min(height * min(1.0, TEXT_WIDTH / width), TALLEST) + CAPTION_HEIGHT
        titles = list(self._titles)
        below = titles[1:] if titles[:1] == [0] else titles  # a chapter starts a page by itself
        height += TITLE_HEIGHT * len(below)
        whole = height + (CHAPTER_HEIGHT if len(below) < len(titles) else 0.0)
        lead = ""
        if titles and whole > TEXT_HEIGHT:
            lead = "\\penalty100\n"
        elif titles and len(below) == len(titles):
            self._body.insert(-len(titles), f"\\roomfor{{{height:.1f}cm}}\n")
        self.add(f"{lead}\\plotfigure{{{image}}}{{{caption}}}{{{label}}}")

    def below_figure(self, title: str, tex: str) -> None:
        """A text about the figure above ("Descrição", "Método")."""
        self.add(f"\\figureheading{{{latex_text(title)}}}\n{tex}")

    def source(self) -> tuple[str, list[Span]]:
        """The whole file, and where each note is in it."""
        title = latex_path(self.title)
        body = "".join(self._body)
        front = _front(title, self.when)
        names = _names()
        known = declarations(front + names + body)
        head = "\n".join(
            [
                _PREAMBLE + ("\n".join(known) + "\n" if known else "") + _LAYOUT + names,
                "\\hypersetup{pdftitle={" + latex_text(self.title) + "}}",
                "\\begin{document}",
                front,
            ]
        )
        offset = head.count("\n")
        spans = [Span(first + offset, last + offset, name) for first, last, name in self._marked]
        return head + body + "\\end{document}\n", spans


def _names() -> str:
    names = {
        "chaptername": _("Capítulo"),
        "contentsname": _("Sumário"),
        "figurename": _("Figura"),
        "tablename": _("Tabela"),
        "bibname": _("Referências"),
    }
    lines = [f"\\renewcommand\\{name}{{{latex_text(text)}}}\n" for name, text in names.items()]
    return "".join(lines) + ("" if current_language() == "en" else _NO_HYPHENS)


def _front(title: str, when: date) -> str:
    return (
        "\\begin{titlepage}\n\\centering\n\\vspace*{\\stretch{2}}\n"
        f"{{\\Huge\\bfseries {title}\\par}}\n\\vspace{{2em}}\n"
        f"{{\\large {latex_text(long_date(when))}\\par}}\n\\vspace*{{\\stretch{{3}}}}\n"
        "\\end{titlepage}\n\\tableofcontents\n\n"
    )


def long_date(when: date) -> str:
    """ "12 de dezembro de 2026", in the language of the interface."""
    months = (
        _("janeiro"),
        _("fevereiro"),
        _("março"),
        _("abril"),
        _("maio"),
        _("junho"),
        _("julho"),
        _("agosto"),
        _("setembro"),
        _("outubro"),
        _("novembro"),
        _("dezembro"),
    )
    month = months[when.month - 1]
    return _("{day} de {month} de {year}").format(day=when.day, month=month, year=when.year)
