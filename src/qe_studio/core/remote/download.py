"""A "Baixar" of one file of the cluster (spec 65 R5.2): the pull of its folder, narrowed to it by
rsync filter rules (the controller's ``extra_args``, given to the dry run and to the transfer). The
push of some files of a folder (spec 117) is narrowed the same way."""

from __future__ import annotations

import re
from collections.abc import Iterable

WILDCARDS = frozenset("*?[")
_SPECIAL = re.compile(r"([\[*?\\])")


def only_file_rules(name: str) -> list[str]:
    """The rules that keep only the file ``name`` of the pulled folder (``only_files_rules``)."""
    return only_files_rules([name])


def only_files_rules(names: Iterable[str]) -> list[str]:
    """The rules that keep only the files ``names`` of the folder: an include per file, anchored at
    its top (``/``: a namesake in a subfolder stays out), then everything else excluded. rsync reads
    a pattern with ``*``, ``?`` or ``[`` as a wildcard one, where ``\\`` escapes the next character;
    any other pattern is compared as it is, backslashes and all, so it is not escaped."""
    return [*(f"--include=/{_pattern(name)}" for name in names), "--exclude=*"]


def _pattern(name: str) -> str:
    return _SPECIAL.sub(r"\\\1", name) if WILDCARDS & set(name) else name
