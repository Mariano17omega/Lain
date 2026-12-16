"""The fixed energy of the Wannier90 figures against T (spec 127 R2), and the fields of their panel.

The energy is the chemical potential μ BoltzWann tabulates, relative to E_F when it is known (absolute
without it): one or more, typed like the temperatures of the figures against μ − E_F, each taken at the
nearest μ of the grid. The carrier density at a fixed μ changes with T.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import numpy as np

from ....i18n import _
from ..params import ParamField

if TYPE_CHECKING:
    from .data import WannierDataset

__all__ = [
    "ON_GRID",
    "chosen_energies",
    "energy_axis",
    "energy_name",
    "energy_text",
    "gap_notes",
    "parse_energies",
    "t_fields",
]

ON_GRID = 5e-4  # eV: closer to a μ of the grid than the shown precision is that μ, without a note


def parse_energies(text: str) -> tuple[list[float], list[str]]:
    """The energies typed (eV, signed, separated by commas, semicolons or spaces) and what was
    ignored."""
    values, ignored = [], []
    for token in re.split(r"[,;\s]+", text.strip()):
        if not token:
            continue
        try:
            value = float(token)
        except ValueError:
            ignored.append(token)
            continue
        if np.isfinite(value):
            values.append(value)
        else:
            ignored.append(token)
    return values, ignored


def energy_axis(ds: WannierDataset) -> tuple[np.ndarray, bool]:
    """The grid's μ relative to E_F (absolute without one) and whether E_F is known."""
    if ds.fermi is None:
        return ds.transport.mu, False
    return ds.transport.mu - ds.fermi, True


def energy_text(value: float) -> str:
    """``0.12``: the energy as the legend, the title, the notes and the CSV show it (no "-0")."""
    return f"{round(float(value), 3) + 0.0:g}"


def energy_name(known: bool) -> str:
    """``μ − E_F``, or ``μ`` without E_F: data, the same in every language."""
    return "μ − E_F" if known else "μ"


def chosen_energies(text: str, ds: WannierDataset) -> tuple[list[int], list[str]]:
    """The indices in the μ grid of the typed energies, the nearest when one is not on it (with a
    note), each once; 0 (E_F) when nothing valid was typed."""
    values, ignored = parse_energies(text)
    notes = []
    if ignored:
        notes.append(_("Energias ignoradas: {values}").format(values=", ".join(ignored)))
    if not values:
        values = [0.0]
    grid, known = energy_axis(ds)
    name = energy_name(known)
    indices: list[int] = []
    for value in values:
        j = int(np.argmin(np.abs(grid - value)))
        used = float(grid[j])
        if abs(used - value) > ON_GRID:
            message = _("{name} = {x} eV não está na grade do BoltzWann: usado {used} eV")
            notes.append(message.format(name=name, x=f"{value:g}", used=energy_text(used)))
        if j not in indices:
            indices.append(j)
    return indices, notes


def gap_notes(ds: WannierDataset, indices: list[int]) -> list[str]:
    """One note per energy drawn inside a DFT gap (R3): there BoltzWann's values are zero."""
    grid, known = energy_axis(ds)
    if not known:
        return []
    message = _(
        "μ − E_F = {x} eV está dentro de um gap DFT: a curva é zero onde o BoltzWann não tem estados"
    )
    return [
        message.format(x=energy_text(grid[j]))
        for j in indices
        if any(a < grid[j] < b for a, b in ds.gaps)
    ]


def _temperature(name: str, label: str) -> ParamField:
    return ParamField(
        name,
        label,
        "x_axis",
        "float",
        minimum=0.0,
        maximum=1e5,
        step=50.0,
        decimals=1,
        suffix="K",
        optional=True,
    )


def t_fields(
    *, off_diagonal: bool, direction: list[ParamField], known: bool, log: bool = True
) -> list[ParamField]:
    """The energies, the direction (its fields, spec 124), panels, log scale, components and the T
    window of a figure against T: the fields of ``transport_fields`` without the DFT gaps."""
    fields_ = [
        ParamField(
            "energies",
            _("Energias μ − E_F (eV)") if known else _("Energias μ (eV)"),
            "transport",
            "values",
            suffix="eV",
            parse=parse_energies,
            tooltip=_(
                "Digite uma energia em “+ eV” e tecle Enter; o × remove. A energia fixa é o "
                "potencial químico μ do BoltzWann: a densidade de portadores muda com T. Uma energia "
                "fora da grade usa a mais próxima. Com várias, uma curva por energia e um painel por "
                "componente diagonal."
            ),
        ),
        *direction,
    ]
    if off_diagonal:
        fields_.append(
            ParamField(
                "panels",
                _("Painéis"),
                "transport",
                "choice",
                choices=(
                    ("both", _("Diagonais e fora da diagonal")),
                    ("diagonal", _("Só as diagonais")),
                ),
                disabled_by="direction",
                disabled_hint=_("Numa direção, a figura tem um só painel"),
            )
        )
    if log:
        fields_.append(ParamField("y_log", _("Escala log (diagonais)"), "transport", "bool"))
    fields_ += [
        ParamField(
            "hidden_series",
            _("Componentes"),
            "transport",
            "series",
            colors="series_colors",
            disabled_by="direction",
            disabled_hint=_("Numa direção, uma curva por energia"),
        ),
        _temperature("t_min", _("T mín (K)")),
        _temperature("t_max", _("T máx (K)")),
    ]
    return fields_
