"""The direction of the transport figures (spec 124 R2, R3): the box "Outra direção" and the vector n.

n is Cartesian, in the axes of the ``.win`` (the BoltzWann tensors'), one field per axis of the plane
block (a slab with ``boltz_2d_dir = z``: n_x and n_y). With the box off, or n zero, the figures show
the diagonals (the latter with a note). Each figure keeps its own direction in its ``.plot``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ....i18n import _
from ..params import ParamField
from .params import WannierParams

__all__ = ["Direction", "chosen_direction", "direction_fields", "start_direction"]

AXES = "xyz"
LIMIT = 1e3  # the largest |component| a field takes


def direction_fields(axes: str) -> list[ParamField]:
    """The box and one field n_<axis> per axis of the block, off without the box."""
    box = ParamField(
        "direction",
        _("Outra direção"),
        "transport",
        "bool",
        tooltip=_(
            "Cada tensor ao longo de n, nᵀT n, com n normalizado. Os eixos são os cartesianos do "
            ".win, os mesmos dos tensores do BoltzWann."
        ),
    )
    return [
        box,
        *(
            ParamField(
                f"n_{axis}",
                f"n_{axis}",
                "transport",
                "float",
                minimum=-LIMIT,
                maximum=LIMIT,
                step=1.0,
                decimals=3,
                requires="direction",
            )
            for axis in axes
        ),
    ]


def start_direction(params: WannierParams, axes: str) -> None:
    """n = 1 on the block's first axis and 0 on the others."""
    for axis in AXES:
        setattr(params, f"n_{axis}", 1.0 if axis == axes[0] else 0.0)


def _number(value: float) -> str:
    return f"{value + 0.0:g}"  # + 0.0: no "-0"


@dataclass(frozen=True)
class Direction:
    vector: tuple[float, float, float]  # as typed, 0 off the block (the slab's normal)
    block: tuple[float, ...]  # the components on the block's axes

    @property
    def text(self) -> str:
        """``(1, 0, 1)``: the title's and the notes'."""
        return "(" + ", ".join(_number(v) for v in self.vector) + ")"

    @property
    def csv(self) -> str:
        """``n(1 0 1)``: the CSV column's component."""
        return "n(" + " ".join(_number(v) for v in self.vector) + ")"


def chosen_direction(params: WannierParams, axes: str) -> tuple[Direction | None, list[str]]:
    """The direction to draw along, or None for the diagonals: the box off, or n zero (with a note)."""
    if not params.direction:
        return None, []
    vector = tuple(float(getattr(params, f"n_{a}")) if a in axes else 0.0 for a in AXES)
    found = Direction((vector[0], vector[1], vector[2]), tuple(vector[AXES.index(a)] for a in axes))
    if not np.any(found.block) or not np.isfinite(found.block).all():
        return None, [_("Direção n = {n}: usadas as diagonais").format(n=found.text)]
    return found, []
