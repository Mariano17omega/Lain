"""A form field's value as its kind holds it, and the default of an empty one (spec 25 R3, spec 112 R0).

``base.py`` re-exports these: the window and the types call them through it. A text typed in a line edit
is fine for every kind that has one (a decimal comma is read as a point, CLAUDE.md, Numbers); the kinds
the window fills with an object (the band path, another SCF, a folder read in a worker) take only it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from ....i18n import _
from ...qe.pw_input import fortran_float, fortran_int
from ..folders import FolderInfo
from ..kpath import KMesh, KPath
from ..scf_info import ScfInfo
from .table import FieldTable

if TYPE_CHECKING:
    from .base import FormField

__all__ = ["coerce", "is_empty", "resolve_all", "resolve_one"]


def is_empty(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _point(text: str) -> str:
    """``text`` with a typed decimal comma read as a point (CLAUDE.md, Numbers)."""
    return text.strip().replace(",", ".")


def coerce(form_field: FormField, value: Any) -> Any:
    """``value`` as the field's kind holds it; raises ValueError (texts from a line edit are fine)."""
    kind = form_field.kind
    if kind == "int":
        if isinstance(value, bool):
            raise ValueError
        if isinstance(value, int):
            return value
        number = fortran_int(_point(str(value)))
        if number is None:
            raise ValueError
        return number
    if kind == "float":
        if isinstance(value, int | float) and not isinstance(value, bool):
            return float(value)
        number = fortran_float(_point(str(value)))
        if number is None:
            raise ValueError
        return number
    if kind == "bool":
        if not isinstance(value, bool):
            raise ValueError
        return value
    if kind == "choice":
        text = str(value).strip()
        if form_field.choices and text not in form_field.choices:
            raise ValueError
        return text
    if kind == "kmesh":
        mesh = value if isinstance(value, KMesh) else KMesh.parse(str(value))
        if mesh is None:
            raise ValueError
        return mesh
    if kind == "kpath":
        if not isinstance(value, KPath):
            raise ValueError
        return value
    if kind == "atoms":
        # The picked atoms (1-based): empty is a value, whose problem the type says (``split_input``).
        if isinstance(value, str | bytes) or not isinstance(value, Iterable):
            raise ValueError
        if any(isinstance(n, bool) or not isinstance(n, int) for n in value):
            raise ValueError
        return tuple(sorted(set(value)))
    if kind == "scf_file":
        # Another SCF, read by the window in a worker (spec 40 R1.1): the ``ScfInfo`` itself.
        if not isinstance(value, ScfInfo):
            raise ValueError
        return value
    if kind == "folder":
        # A folder the field's reader (``FormField.data``) read in a worker (spec 112 R0.2).
        if not isinstance(value, FolderInfo):
            raise ValueError
        return value
    if kind == "table":
        # Read-only (spec 142): only what a plan computed, never a text.
        if not isinstance(value, FieldTable):
            raise ValueError
        return value
    if kind == "lines":  # as typed: a problem names its line by number (spec 147)
        return str(value)
    return str(value).strip()


def resolve_one(form_field: FormField, value: Any) -> tuple[Any, str | None]:
    """The field's value (an empty one → its default) and its problem, if any."""
    if is_empty(value):
        value = form_field.default
    problem = None
    if not is_empty(value):
        try:
            value = coerce(form_field, value)
        except (TypeError, ValueError):
            problem = _("Valor inválido em {label}: {value}").format(
                label=form_field.label, value=value
            )
            value = None
    if is_empty(value):
        value = None
        if form_field.required and problem is None:
            problem = _("Preencha {label}").format(label=form_field.label)
    return value, problem


def resolve_all(
    fields: Sequence[FormField], values: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, str]]:
    resolved: dict[str, Any] = {}
    problems: dict[str, str] = {}
    for form_field in fields:
        resolved[form_field.id], problem = resolve_one(form_field, values.get(form_field.id))
        if problem is not None:
            problems[form_field.id] = problem
    return resolved, problems
