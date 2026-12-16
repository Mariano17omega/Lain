"""The figures of a calculation with several, in the order its one tab walks them (spec 134): by group,
and which cannot open here, with the reason."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..calculations.base import CalculationModule


@dataclass(frozen=True)
class FigureList:
    groups: tuple[tuple[str, tuple[str, ...]], ...]  # (name, kinds); one group may have no name
    unavailable: Mapping[str, str] = field(default_factory=dict)  # kind → why it cannot open

    @classmethod
    def of(
        cls, module: CalculationModule[Any, Any], unavailable: Mapping[str, str] | None = None
    ) -> FigureList:
        groups = module.figure_groups or (("", module.figures),)
        return cls(groups, dict(unavailable or {}))

    def order(self) -> tuple[str, ...]:
        return tuple(kind for _name, kinds in self.groups for kind in kinds)

    def available(self) -> tuple[str, ...]:
        return tuple(kind for kind in self.order() if kind not in self.unavailable)

    def group_of(self, kind: str) -> str:
        return next((name for name, kinds in self.groups if kind in kinds), "")

    def group_reason(self, kinds: Sequence[str]) -> str:
        """Why a whole group cannot open: the reason its figures share, "" when one of them can."""
        reasons = {self.unavailable.get(kind, "") for kind in kinds}
        return reasons.pop() if len(reasons) == 1 else ""

    def step(self, kind: str, delta: int) -> str:
        """The next (``delta`` 1) or previous (-1) figure that can open, going around the ends.
        ``kind`` itself may be one that cannot (its sources were just taken away)."""
        order = self.order()
        start = order.index(kind)
        for offset in range(1, len(order) + 1):
            found = order[(start + delta * offset) % len(order)]
            if found not in self.unavailable:
                return found
        return kind

    def first(self) -> str | None:
        return next(iter(self.available()), None)

    def last(self) -> str | None:
        return next(reversed(self.available()), None)

    def opening(self, kinds: Sequence[str], remembered: str | None) -> str | None:
        """The figure a new tab shows of ``kinds`` (those being generated): the one last seen in the
        folder, else the first in the order of the groups."""
        if remembered in kinds:
            return remembered
        return next((kind for kind in self.order() if kind in kinds), None)
