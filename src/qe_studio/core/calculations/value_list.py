"""The edits of a field of kind ``"values"`` (spec 133): numbers kept as one text, a chip each.

The text stays the one the modules parse and ``<kind>.plot`` stores. Its values are kept in the order
they came in, which is the order of the curves.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from .params import ValuesParser

SEPARATORS = r"[,;\s]+"  # what the modules' parsers split on
JOINER = ", "


def tokens(text: str) -> list[str]:
    """The pieces of ``text``, the invalid ones too (the figure warns about them)."""
    return [token for token in re.split(SEPARATORS, text.strip()) if token]


def number(token: str) -> float | str:
    """The value of a piece, so that "300" and "300.0" are the same; the piece when it is none."""
    try:
        return float(token)
    except ValueError:
        return token


def numbers(text: str) -> list[float | str]:
    return [number(token) for token in tokens(text)]


def clean(typed: str) -> str:
    """What was typed, where a comma is a decimal point."""
    return typed.strip().replace(",", ".")


def kept(
    typed: str, parse: ValuesParser, snap: Callable[[float], float] | None = None
) -> str | None:
    """The value ``typed`` as the list keeps it: ``None`` when it is not one value ``parse`` takes.
    ``snap`` turns it into the one used (the nearest of a grid), so the list shows what is used; a
    result ``parse`` refuses leaves the value as it was typed."""
    token = clean(typed)
    values, ignored = parse(token)
    if len(values) != 1 or ignored or tokens(token) != [token]:
        return None
    if snap is None:
        return token
    snapped = f"{snap(values[0]):g}"
    values, ignored = parse(snapped)
    return snapped if len(values) == 1 and not ignored else token


def was_snapped(typed: str, token: str) -> bool:
    """Whether ``token``, what ``kept`` made of ``typed``, is another value than the one typed."""
    return number(token) != number(clean(typed))


def joined(text: str, token: str) -> str:
    """``text`` with the value ``token`` at the end, ``text`` itself when it is already there."""
    if number(token) in numbers(text):
        return text
    return JOINER.join([*tokens(text), token])


def added(
    text: str, typed: str, parse: ValuesParser, snap: Callable[[float], float] | None = None
) -> str | None:
    """``text`` with the value ``typed`` (``kept``): ``None`` when ``typed`` is not one value
    ``parse`` takes, ``text`` itself when the value is already there."""
    token = kept(typed, parse, snap)
    return None if token is None else joined(text, token)


def removed(text: str, index: int) -> str:
    """``text`` without its ``index``-th piece."""
    pieces = tokens(text)
    del pieces[index]
    return JOINER.join(pieces)
