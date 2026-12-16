"""What a ``table`` form field shows (spec 142): a read-only table the plan fills.

The field is ``auto`` and never typed: the plan puts a ``FieldTable`` in ``CalcPlan.auto`` under the
field's id, and the window draws its rows (none: an empty table under its heads).
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["FieldTable"]


@dataclass(frozen=True)
class FieldTable:
    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...] = ()
