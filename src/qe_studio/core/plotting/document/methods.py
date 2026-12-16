"""The method of each figure in the document (spec 146 R8): its blocks (``calculations/figure_text.py``)
as LaTeX, with numbered equations and the articles they cite.

What several figures share is written once, with the first of them; the others name it and point to
that figure and to its equations. A figure made exactly as another one says only that.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from ....i18n import _
from ...calculations.figure_text import REFERENCES, MethodBlock
from .markdown import own_markdown
from .text import latex_text

_PARAGRAPH = re.compile(r"\n\s*\n")
_PLACED = re.compile(r"\[\[([\w-]+)\]\]")
_ONLY_PLACED = re.compile(r"(?:\s*\[\[[\w-]+\]\]\s*)+")
_MARK = re.compile(r"\[\[(?P<equation>[\w-]+)\]\]|\s*\[(?P<cited>@\w+(?:;\s*@\w+)*)\]")


class MethodWriter:
    def __init__(self) -> None:
        self._written: dict[MethodBlock, str] = {}  # → the label of the figure that has it
        self._whole: dict[tuple[MethodBlock, ...], str] = {}
        self.cited: list[str] = []  # in the order of the text

    def write(self, blocks: Sequence[MethodBlock], label: str) -> str:
        """The LaTeX of ``blocks`` for the figure ``label``."""
        whole = tuple(blocks)
        if not whole:
            return ""
        if (same := self._whole.setdefault(whole, label)) != label:
            return _the_same(whole, same)
        known: dict[str, list[MethodBlock]] = {}
        for block in whole:
            if block in self._written:
                known.setdefault(self._written[block], []).append(block)
        parts = [self._recalled(figure, found) for figure, found in known.items()]
        for block in whole:
            if block not in self._written:
                self._written[block] = label
                parts.append(self._block(block))
        return "\n".join(parts)

    def references(self) -> str:
        """The last chapter: the articles cited; empty without any."""
        if not self.cited:
            return ""
        entries = [f"\\bibitem{{{key}}} {own_markdown(REFERENCES[key])}" for key in self.cited]
        return (
            "\\clearpage\\phantomsection\\addcontentsline{toc}{chapter}{\\bibname}\n"
            "\\begin{thebibliography}{99}\n" + "".join(entries) + "\\end{thebibliography}\n"
        )

    def _recalled(self, figure: str, blocks: Sequence[MethodBlock]) -> str:
        items = "; ".join(self._named(block) for block in blocks)
        return (
            _("Como na Figura {figure}: {items}.").format(figure=_ref(figure), items=items) + "\n"
        )

    def _named(self, block: MethodBlock) -> str:
        title = own_markdown(block.title).strip()
        numbers = _numbers([name for name, __ in block.equations])
        return f"{title} ({numbers})" if numbers else title

    def _block(self, block: MethodBlock) -> str:
        equations = dict(block.equations)
        found: list[str] = []
        for paragraph in _PARAGRAPH.split(block.text.strip()):
            if _ONLY_PLACED.fullmatch(paragraph):  # no blank line before it: it ends its sentence
                names = _PLACED.findall(paragraph)
                found.append(_display([(name, equations[name]) for name in names]) + "\n\n")
            else:
                found.append(own_markdown(paragraph, self._text))
        return "".join(found).strip() + "\n"

    def _text(self, text: str) -> str:
        """Plain text with its marks: the number of an equation, a citation."""
        found, position = [], 0
        for mark in _MARK.finditer(text):
            found.append(latex_text(text[position : mark.start()]))
            position = mark.end()
            if mark["equation"]:
                found.append(f"\\eqref{{eq:{mark['equation']}}}")
                continue
            keys = [key.strip().removeprefix("@") for key in mark["cited"].split(";")]
            self.cited += [key for key in keys if key not in self.cited]
            found.append(f"~\\cite{{{','.join(keys)}}}")
        return "".join([*found, latex_text(text[position:])])


def _the_same(blocks: Sequence[MethodBlock], figure: str) -> str:
    numbers = _numbers([name for block in blocks for name, __ in block.equations])
    text = _("O método é o mesmo da Figura {figure}").format(figure=_ref(figure))
    return f"{text} ({numbers}).\n" if numbers else f"{text}.\n"


def _ref(label: str) -> str:
    return f"\\ref{{{label}}}"


def _numbers(names: Sequence[str]) -> str:
    """ "equação 2.1", "equações 2.1, 2.2 e 2.3"."""
    if not names:
        return ""
    if len(names) == 1:
        return _("equação {number}").format(number=_ref(f"eq:{names[0]}"))
    refs = [_ref(f"eq:{name}") for name in names]
    return _("equações {first} e {last}").format(first=", ".join(refs[:-1]), last=refs[-1])


def _display(equations: Sequence[tuple[str, str]]) -> str:
    environment = "equation" if len(equations) == 1 else "gather"
    lines = [f"{tex} \\label{{eq:{name}}}" for name, tex in equations]
    body = " \\\\\n".join(lines)
    return f"\\begin{{{environment}}}\n{body}\n\\end{{{environment}}}"
