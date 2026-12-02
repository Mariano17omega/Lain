"""The summary as a Markdown file beside the output (spec 110 R3), in the interface language.

Generic: it takes any ``OutputSummary``. Rows become lists (their children nested); a row marked
``matrix`` becomes a table whose lines are its children.
"""

from __future__ import annotations

from pathlib import Path

from ....i18n import _
from ...files.unique_names import write_new
from . import summarize
from .model import OutputSummary, SummaryRow


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _table(row: SummaryRow) -> list[str]:
    cells = [(child.label, child.value.split()) for child in row.children]
    width = max((len(values) for _label, values in cells), default=0)
    header = ["i \\ j", *(str(column) for column in range(1, width + 1))]
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join([label, *values]) + " |" for label, values in cells]
    return [f"**{row.label}**", "", *lines]


def _items(row: SummaryRow, depth: int) -> list[str]:
    lines = [f"{'  ' * depth}- {_one_line(row.label)}: {_one_line(row.value)}"]
    for child in row.children:
        lines += _items(child, depth + 1)
    return lines


def _section(rows: tuple[SummaryRow, ...]) -> list[str]:
    """The lists and tables of a section, a blank line between a table and what is around it."""
    blocks: list[list[str]] = []
    listing: list[str] = []
    for row in rows:
        if row.matrix:
            blocks += [listing, _table(row)]
            listing = []
        else:
            listing += _items(row, 0)
    blocks.append(listing)
    return "\n\n".join("\n".join(block) for block in blocks if block).split("\n")


def summary_markdown(summary: OutputSummary, name: str) -> str:
    """``name``: of the output, for the title."""
    lines = ["# " + _("Resumo de {name}").format(name=name)]
    for section in summary.sections:
        lines += ["", f"## {section.title}", "", *_section(section.rows)]
    return "\n".join(lines) + "\n"


def save_summary(path: Path) -> Path:
    """Worker: the summary of the output ``path`` in ``<stem>_resumo.md`` beside it, never over a
    file (``_2``, ``_3``…). Raises ``OSError`` when the output cannot be read or the file written."""
    path = Path(path)
    text = summary_markdown(summarize(path), path.name)
    return write_new(path.with_name(f"{path.stem}_resumo.md"), text, first=2)
