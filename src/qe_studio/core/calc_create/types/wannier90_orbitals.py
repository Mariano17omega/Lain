"""The third initial projections of the Wannier90 type (spec 142): the orbitals of the PDOS.

With "Orbitais da PDOS", ``pdos_orbitals`` turns the count of the PDOS folder in the outer window in force
(``found.count``, ``num_wann.py``) into one ``projections`` line per species (``wannier/orbitals.py``) and
the read-only table the window shows under the radio buttons (``work.auto``). The automatic ``num_wann``
is then the sum of the table's functions; ``orbital_checks`` blocks a ``num_wann`` below it (Wannier90
does not check that case itself) and says how many functions a larger one leaves to ``random``.

The method needs the PDOS folder and a PDOS without spin-orbit: ``projection_data`` turns its radio button
off for one with ``j`` (``CalcType.field_data``), and the plan refuses it as well.
"""

from __future__ import annotations

from typing import Any

from ....i18n import _
from ..surface.report import decimal
from ..wannier.orbitals import PdosProjections, has_spin_orbit, species_projections
from ..wannier.sources import PdosSource
from .base import Work
from .table import FieldTable
from .wannier90_fields import NUM_WANN, PDOS, PDOS_DIR, PDOS_ORBITALS, PROJECTIONS
from .wannier90_folders import Filled

__all__ = [
    "orbital_checks",
    "pdos_orbitals",
    "projection_data",
    "report_block",
    "report_lines",
]

NO_PDOS = _("Preencha a pasta do cálculo de PDOS")
SPIN_ORBIT = _("A PDOS tem spin-órbita: os orbitais dela não dão estas projeções. Use outro método")
NO_ORBITALS = _(
    "Nenhum orbital da PDOS tem 1 % ou mais dos estados da janela externa: mude a janela ou o "
    "método das projeções"
)
MISSING = _("A espécie {species} da PDOS não está entre os rótulos de atoms_cart")
DIVERGES = _(
    "{species} {l}: {n} de {total} átomos da espécie têm o orbital acima de 1 % na PDOS; o "
    "Wannier90 o põe em todos"
)
FEWER = _("num_wann ({n}) é menor que as {m} funções das projeções da PDOS")
RANDOM_REST = _("{n} funções ficam aleatórias")


def projection_data(pdos: Any) -> dict[str, str]:
    """The choices of "Projeções iniciais" that are off, each with why: the orbitals of a PDOS with
    spin-orbit."""
    if isinstance(pdos, PdosSource) and has_spin_orbit(pdos):
        return {PDOS: SPIN_ORBIT}
    return {}


def _headers() -> tuple[str, ...]:
    return (_("Espécie"), _("Orbital"), _("% da janela"), _("Funções"))


def _rows(orbitals: PdosProjections) -> tuple[tuple[str, ...], ...]:
    return tuple(
        (row.species, row.l, decimal(100 * row.fraction, 2), str(row.functions))
        for row in orbitals.rows
    )


def pdos_orbitals(work: Work, found: Filled) -> PdosProjections | None:
    """The projections of the PDOS when they are the method chosen (else None), with the table, the
    errors (no folder, spin-orbit, no orbital in the window, a species not in ``atoms_cart``) and the
    warning of a species whose atoms differ. Needs ``found.count`` (the outer window in force); without
    it the energies already have their errors."""
    if work.values[PROJECTIONS] != PDOS:
        return None
    work.auto[PDOS_ORBITALS] = FieldTable(_headers())
    pdos = found.pdos
    if pdos is None:
        work.problem(PDOS_DIR, NO_PDOS)
        return None
    if has_spin_orbit(pdos):
        work.problem(PROJECTIONS, SPIN_ORBIT)
        return None
    if found.count is None:
        return None
    crystal = work.scf.crystal
    orbitals = species_projections(found.count, crystal.labels if crystal is not None else ())
    if not orbitals.rows:
        work.problem(PROJECTIONS, NO_ORBITALS)
        return None
    work.auto[PDOS_ORBITALS] = FieldTable(_headers(), _rows(orbitals))
    for species in orbitals.missing:
        work.problem(PROJECTIONS, MISSING.format(species=species))
    for row in orbitals.divergent():
        text = DIVERGES.format(species=row.species, l=row.l, n=row.with_orbital, total=row.in_pdos)
        work.advise(PDOS_ORBITALS, text)
    return orbitals


def orbital_checks(work: Work, orbitals: PdosProjections, num_wann: int | None) -> None:
    """A ``num_wann`` below the functions of the projections blocks "Criar"; one above leaves the rest
    to ``random`` (Wannier90's gaussians s of random centres), which is said."""
    if num_wann is None:
        return
    functions = orbitals.functions
    if num_wann < functions:
        work.problem(NUM_WANN, FEWER.format(n=num_wann, m=functions))
    elif num_wann > functions:
        work.advise(NUM_WANN, RANDOM_REST.format(n=num_wann - functions))


def report_lines(orbitals: PdosProjections | None, num_wann: int | None) -> list[tuple[str, str]]:
    """What ``geracao.md`` adds with this method: the functions of the projections and how many stay
    random."""
    if orbitals is None:
        return []
    lines = [(_("Funções das projeções da PDOS"), str(orbitals.functions))]
    if num_wann is not None:
        lines.append((_("Funções aleatórias"), str(max(num_wann - orbitals.functions, 0))))
    return lines


def report_block(orbitals: PdosProjections | None) -> list[str]:
    """The table of the projections, for ``geracao.md``, with the lines the ``.win`` got."""
    if orbitals is None:
        return []
    heads = _headers()
    rows = [
        _("## Projeções da PDOS"),
        "",
        "| " + " | ".join(heads) + " |",
        "|---|---|---:|---:|",
        *("| " + " | ".join(row) + " |" for row in _rows(orbitals)),
        "",
        _("No .win, depois de random:"),
        "",
        "```",
        *orbitals.lines(),
        "```",
    ]
    return ["\n".join(rows)]
