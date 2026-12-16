"""The blocks ``InputEditor`` works on: where each namelist and card of an input is, by line index
(0-based), and the two questions its scan asks of a line. Split from ``input_edit`` (spec 144).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .input_lexer import CardHeader, Entry, Kind, LexState, LineScan, Mode

__all__ = ["CardSpan", "NamelistSpan", "continues_values", "has_code"]


@dataclass
class NamelistSpan:
    name: str  # lowercase
    written: str  # as written, without the ``&``
    open_line: int  # line indices are 0-based
    end_line: int  # the closer's line, or the last line with code when unclosed
    close_col: int | None = None  # column of the ``/`` or ``&end``; None when unclosed
    entries: list[Entry] = field(default_factory=list)  # ``Entry.line`` is a line index here
    # Line of an entry → the lines of bare values after its trailing comma (``celldm = 1.0,\n 2.0``).
    continued: dict[int, list[int]] = field(default_factory=dict)


@dataclass
class CardSpan:
    header: CardHeader
    line: int
    last: int  # last body line (the header's own when the card has no body)
    body: list[str] = field(default_factory=list)  # rows without their comments
    rows: list[str] = field(default_factory=list)  # the same rows as written
    row_lines: list[int] = field(default_factory=list)  # the line of each row


def has_code(scan: LineScan) -> bool:
    """Does the line hold more than blanks, commas and a comment?"""
    return bool(
        scan.entries
        or scan.issues
        or scan.opens
        or scan.closed
        or any(token.kind is not Kind.COMMENT for token in scan.tokens)
    )


def continues_values(scan: LineScan, before: LexState) -> bool:
    """Is the line only more values of the entry before it (``before``: the state it started in)?"""
    return (
        before.mode is Mode.NAMELIST
        and before.comma
        and not scan.entries
        and scan.opens is None
        and any(token.kind not in (Kind.COMMENT, Kind.NAMELIST) for token in scan.tokens)
    )
