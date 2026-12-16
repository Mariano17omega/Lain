"""Markdown to LaTeX (spec 146): the user's ``notes.md`` and Lain's ready-made texts.

The parser is ``markdown-it`` (CommonMark and tables, HTML as text, as the viewer shows it); this
module writes its tokens for the preamble of ``tex.py``. Two rules are the document's own: a line of
the source stays a line (a note has one thing per line more often than paragraphs), and a title is
bold text, never a section, because the sections are the folders.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from urllib.parse import quote

from markdown_it import MarkdownIt
from mdit_py_plugins.dollarmath import dollarmath_plugin

from ...viewer.markdown_links import link_action
from .formulas import checked_formula
from .text import latex_path, latex_text

if TYPE_CHECKING:
    from markdown_it.token import Token

LIST_DEPTH = 4  # LaTeX's limit for one kind of list; six in all, with the quotes
TOTAL_DEPTH = 6
NARROW_TABLE = 72  # characters of a row that fits on a line without wrapping its cells
WIDEST_CELL = 40  # what a column's longest cell counts at most, when the width is shared
BREAK = "\\\\{}\n"  # the braces: a ``[`` or ``*`` that follows would be read as an argument
_URL_SAFE = ":/?&=@+,;!*()-._~$'"
_HEADINGS = {"h1": r"\notetitle", "h2": r"\notesubtitle"}


@dataclass
class Rendered:
    tex: str = ""
    refused: list[str] = field(default_factory=list)  # formulas that came out as text
    missing_images: list[str] = field(default_factory=list)


ImageSource = Callable[[str], str | None]  # a picture's address → its path in the document
TextHook = Callable[[str], str]


def _parser() -> MarkdownIt:
    parser = MarkdownIt("commonmark", {"html": False}).enable("table")
    # ``$5 and $6`` is money: no space inside the signs, no digit right after them.
    return parser.use(dollarmath_plugin, allow_space=False, allow_digits=False, double_inline=True)


def user_markdown(source: str, image: ImageSource, formulas: bool = True) -> Rendered:
    """A note of the user. ``image`` copies a picture and says where, or None to leave it out;
    ``formulas`` False writes every formula as text (``formulas.py``)."""
    check = checked_formula if formulas else lambda _source: None
    return _Writer(check, image, latex_text, keep_lines=True).write(_parser().parse(source))


def own_markdown(source: str, text: TextHook = latex_text) -> str:
    """One of Lain's texts: its formulas are LaTeX already. ``text`` writes the plain text (the
    methods put their citations there)."""
    writer = _Writer(lambda formula: formula.strip(), lambda _source: None, text, keep_lines=False)
    return writer.write(_parser().parse(source)).tex


class _Writer:
    def __init__(
        self,
        formula: Callable[[str], str | None],
        image: ImageSource,
        text: TextHook,
        keep_lines: bool,
    ) -> None:
        self.formula, self.image, self.text = formula, image, text
        self.keep_lines = keep_lines  # a line of the source is a line of the document
        self.result = Rendered()
        self.lists: list[str] = []  # the environments open, "" for one past LaTeX's limit

    def write(self, tokens: Sequence[Token]) -> Rendered:
        self.result.tex = self._blocks(tokens).strip() + "\n"
        return self.result

    # -- blocks ----------------------------------------------------------------------------------
    def _blocks(self, tokens: Sequence[Token]) -> str:
        found: list[str] = []
        position = 0
        while position < len(tokens):
            token = tokens[position]
            if token.type == "table_open":
                end = _closing(tokens, position)
                found.append(self._table(tokens[position:end]))
                position = end
            elif token.type == "heading_open":
                macro = _HEADINGS.get(token.tag, r"\notesmalltitle")
                title = self._inline(tokens[position + 1].children or [], lines=False)
                found.append(f"{macro}{{{title}}}\n\n")
                position += 2
            else:
                found.append(self._block(token))
            position += 1
        return "".join(found)

    def _block(self, token: Token) -> str:
        match token.type:
            case "inline":
                return self._inline(token.children or [])
            case "paragraph_close":
                return "\n" if token.hidden else "\n\n"
            case "bullet_list_open":
                return self._open("itemize")
            case "ordered_list_open":
                return self._open("enumerate", int(token.attrGet("start") or 1))
            case "blockquote_open":
                return self._open("quote")
            case "bullet_list_close" | "ordered_list_close" | "blockquote_close":
                return self._close()
            case "list_item_open":
                return r"\item{} "
            case "fence" | "code_block":
                return self._code(token.content)
            case "math_block" | "math_block_label":
                return self._formula(token.content, display=True) + "\n\n"
            case "hr":
                return "\\noterule\n\n"
        return ""  # what opens and closes without a mark of its own

    def _open(self, name: str, start: int = 1) -> str:
        inside = [one for one in self.lists if one]
        flat = len(inside) >= TOTAL_DEPTH or inside.count(name) >= LIST_DEPTH
        self.lists.append("" if flat else name)
        if flat:  # its items continue the list around it
            return "\n"
        begin = f"\\begin{{{name}}}\n"
        if name == "enumerate" and start != 1:
            counter = "enum" + ("i", "ii", "iii", "iv")[inside.count(name)]
            begin += f"\\setcounter{{{counter}}}{{{start - 1}}}\n"
        return begin

    def _close(self) -> str:
        name = self.lists.pop()
        return f"\\end{{{name}}}\n\n" if name else ""

    def _code(self, content: str) -> str:
        lines = [_code_line(line) for line in content.rstrip("\n").expandtabs(4).split("\n")]
        return "\\begin{notecode}\n" + BREAK.join(lines) + "\n\\end{notecode}\n\n"

    def _table(self, tokens: Sequence[Token]) -> str:
        rows: list[list[str]] = []
        widths: list[int] = []
        sides: list[str] = []
        for token, content in zip(tokens, (*tokens[1:], None), strict=True):
            if token.type == "tr_open":
                rows.append([])
            elif token.type in ("th_open", "td_open") and content is not None:
                cell = self._inline(content.children or [], lines=False)
                header = token.type == "th_open"
                rows[-1].append(f"\\textbf{{{cell}}}" if header and cell else cell)
                column = len(rows[-1]) - 1
                if header:
                    style = str(token.attrGet("style") or "")
                    sides.append("c" if "center" in style else "r" if "right" in style else "l")
                    widths.append(0)
                longest = len(content.content)
                widths[column] = max(widths[column], min(longest, WIDEST_CELL), 1)
        if not rows:
            return ""
        lines = [" & ".join(row) + r" \tabularnewline" for row in rows]
        body = [r"\hline", lines[0], r"\hline", r"\endhead", *lines[1:], r"\hline"]
        columns = _columns(widths, sides)
        return "\n".join([rf"\begin{{longtable}}{{{columns}}}", *body, r"\end{longtable}", "", ""])

    # -- text ------------------------------------------------------------------------------------
    def _inline(self, tokens: Sequence[Token], lines: bool = True) -> str:
        """``lines`` False: in a title or a cell, where a picture or a line break has no place."""
        found: list[str] = []
        linked: list[bool] = []
        ended = True  # the line has nothing yet: a break here would be an error of LaTeX
        for token in tokens:
            ends = False
            match token.type:
                case "text" | "html_inline":
                    found.append(self.text(token.content))
                    ends = ended and not token.content.strip()
                case "softbreak" | "hardbreak":
                    breaks = lines and not ended
                    breaks = breaks and (self.keep_lines or token.type == "hardbreak")
                    found.append(BREAK if breaks else "\n")
                    ends = ended or breaks
                case "code_inline":
                    found.append(f"\\texttt{{{latex_path(token.content)}}}")
                case "strong_open":
                    found.append(r"\textbf{")
                case "em_open":
                    found.append(r"\emph{")
                case "strong_close" | "em_close":
                    found.append("}")
                case "link_open":
                    action = link_action(str(token.attrGet("href") or ""))
                    linked.append(action.kind == "open")
                    if linked[-1]:
                        found.append(f"\\href{{{_url(action.target)}}}{{")
                case "link_close":
                    if linked.pop():
                        found.append("}")
                case "image":
                    picture = self._picture(token, lines)
                    found.append(picture)
                    ends = picture.startswith(r"\noteimage")
                case "math_inline":
                    found.append(self._formula(token.content, display=False))
                case "math_inline_double":
                    found.append(self._formula(token.content, display=lines))
                    ends = lines
            ended = ends
        return "".join(found)

    def _formula(self, source: str, display: bool) -> str:
        tex = self.formula(source)
        if tex is None:
            plain = " ".join(source.split())
            self.result.refused.append(plain)
            sign = "$$" if display else "$"
            return f"\\texttt{{{latex_path(sign + plain + sign)}}}"
        return f"\\[\n{tex}\n\\]" if display else f"${tex}$"

    def _picture(self, token: Token, lines: bool) -> str:
        source, caption = str(token.attrGet("src") or ""), token.content
        path = self.image(source) if lines else None
        if path is None:
            self.result.missing_images.append(source)
            return self.text(f"[{caption}: {source}]" if caption else f"[{source}]")
        return f"\\noteimage{{{path}}}{{{self.text(caption)}}}"


def _closing(tokens: Sequence[Token], position: int) -> int:
    """The index of the token that closes the one at ``position``."""
    depth = 0
    for index in range(position, len(tokens)):
        depth += tokens[index].nesting
        if depth == 0:
            return index
    return len(tokens) - 1


def _code_line(line: str) -> str:
    """The empty box keeps the spaces a line starts with; a long line may break at any space."""
    return r"\mbox{}" + latex_text(line).replace(" ", r"\ ")


def _columns(widths: Sequence[int], sides: Sequence[str]) -> str:
    if sum(widths) + 2 * len(widths) <= NARROW_TABLE:
        return "".join(sides)
    total = sum(widths)
    align = {"l": r"\raggedright", "c": r"\centering", "r": r"\raggedleft"}
    return "".join(
        rf">{{{align[side]}\arraybackslash}}"
        rf"p{{\dimexpr{width / total:.3f}\linewidth-2\tabcolsep\relax}}"
        for width, side in zip(widths, sides, strict=True)
    )


def _url(address: str) -> str:
    """``address`` for ``\\href``: what TeX would read as its own sign is percent-encoded, and the
    percent signs are escaped."""
    coded = re.sub(r"%(?![0-9A-Fa-f]{2})", "%25", address)
    return quote(coded, safe=_URL_SAFE + "%#").replace("%", r"\%").replace("#", r"\#")
