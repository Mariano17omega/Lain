"""Which tuning fields differ from the figure's default, and how to put them back (spec 132 R3).

The default is ``PlotSession.defaults``: the figure without its ``<kind>.plot``. Values are compared
as the panel shows them, so one typed back by hand is not a change.
"""

from __future__ import annotations

import copy
from collections.abc import Iterable, Mapping
from typing import Any

from ..calculations.params import ParamField
from ..calculations.value_list import numbers
from .session import PlotSession

# A button, and what is kept in a user store (the atoms of a compound), never differ.
NEVER_CHANGED = ("action", "atoms")


def changed_fields(
    session: PlotSession, fields: Iterable[ParamField], automatic: Mapping[str, Any]
) -> set[str]:
    """The names of ``fields`` whose value differs from the default; ``automatic`` is what the
    figure uses for the fields left automatic (``module.automatic_values``)."""
    return {f.name for f in fields if _differs(session, f, automatic)}


def restore_fields(
    session: PlotSession, fields: Iterable[ParamField], automatic: Mapping[str, Any]
) -> list[str]:
    """Put the changed ``fields`` back to their defaults and return their names.

    The values are set as they are, without ``session.param_changed``: an energy reference would
    shift the restored window again, and a plot style would rewrite other sections.
    """
    changed = [f for f in fields if _differs(session, f, automatic)]
    for field in changed:
        for name in (field.name, field.colors):
            if name:
                setattr(session.params, name, copy.deepcopy(getattr(session.defaults, name)))
    return [f.name for f in changed]


def _differs(session: PlotSession, field: ParamField, automatic: Mapping[str, Any]) -> bool:
    if field.kind in NEVER_CHANGED:
        return False
    if field.kind == "series":
        return _series_differ(session, field)
    value, default = getattr(session.params, field.name), getattr(session.defaults, field.name)
    if value == default:
        return False
    if field.kind == "float":
        if value is None or default is None:
            return True
        return round(float(value), field.decimals) != round(float(default), field.decimals)
    if field.kind == "values":  # the chips: an empty text shows the default's
        return numbers(str(value) or str(default)) != numbers(str(default))
    if field.kind in ("color", "text"):
        auto = str(automatic.get(field.name, ""))
        shown, usual = str(value) or auto, str(default) or auto
        if field.kind == "color":
            return shown.lower() != usual.lower()
        return shown != usual
    return True


def _series_differ(session: PlotSession, field: ParamField) -> bool:
    """The series the list shows: which are hidden, and their colors."""
    params, defaults = session.params, session.defaults
    usual = copy.copy(params)
    setattr(usual, field.colors, getattr(defaults, field.colors))
    colors = session.module.series_colors(session.dataset, params, session.style)
    usual_colors = session.module.series_colors(session.dataset, usual, session.style)
    shown = set(colors)
    if shown & set(getattr(params, field.name)) != shown & set(getattr(defaults, field.name)):
        return True
    return any(color.lower() != usual_colors.get(k, "").lower() for k, color in colors.items())
