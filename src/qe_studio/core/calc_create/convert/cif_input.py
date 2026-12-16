"""The pw.x input written from a CIF (spec 145 R2, R4): the structure with ``ibrav = 0`` and ``???``
in what depends on the calculation.

The text is written here: ASE's writer takes numbers for the cutoffs and file names for the
pseudopotentials, and ``???`` is what makes pw.x stop instead of using a default in silence.
"""

from __future__ import annotations

import re
import warnings

import numpy as np

from ....i18n import _
from ...qe.input_edit import InputEditor
from ...qe.lattice import Crystal, StructureError, crystal_from_editor
from .check import LIMIT, deviation
from .source import ConvertError

__all__ = ["PLACEHOLDER", "check_cif", "input_prefix", "input_text", "primitive"]

PLACEHOLDER = "???"
DECIMALS = 12
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")
# Exact translations of the CIF's symmetry: this only absorbs rounding.
_SYMPREC = 1e-4


def input_prefix(name: str) -> str:
    """``name`` with only letters, digits, ``.``, ``_`` and ``-``."""
    return _UNSAFE.sub("_", name) or "pwscf"


def primitive(crystal: Crystal) -> Crystal:
    """``crystal`` on a primitive cell, no atom moved: spglib does not idealize the positions, so the
    distances stay as they are."""
    import spglib

    kinds = list(dict.fromkeys(crystal.labels))
    numbers = [kinds.index(label) for label in crystal.labels]
    cell = (crystal.cell.tolist(), crystal.frac.tolist(), numbers)
    try:
        with warnings.catch_warnings():  # 2.x warns about its error handling at every call
            warnings.simplefilter("ignore", DeprecationWarning)
            found = spglib.standardize_cell(
                cell, to_primitive=True, no_idealize=True, symprec=_SYMPREC
            )
    except spglib.SpglibError as exc:
        raise ConvertError(_("spglib falhou: {exc}").format(exc=exc)) from exc
    if found is None:  # the old error handling
        raise ConvertError(_("spglib falhou: {exc}").format(exc="standardize_cell"))
    lattice, frac, types = found
    labels = tuple(kinds[int(i)] for i in types)
    return Crystal(np.asarray(lattice, float), labels, np.asarray(frac, float) % 1.0)


def _row(values: np.ndarray) -> str:
    # + 0.0: no "-0.000"
    return " ".join(f"{round(float(v), DECIMALS) + 0.0:{DECIMALS + 4}.{DECIMALS}f}" for v in values)


def input_text(crystal: Crystal, prefix: str, pseudo_dir: str | None) -> str:
    """The input of R4 for ``crystal``, whose labels are element symbols."""
    from ase.data import atomic_masses, atomic_numbers

    species = list(dict.fromkeys(crystal.labels))
    folder = (pseudo_dir or PLACEHOLDER).replace("'", "''")
    lines = [
        "&CONTROL",
        "  calculation = 'scf'",
        f"  prefix = '{prefix}'",
        "  outdir = './tmp/'",
        f"  pseudo_dir = '{folder}'",
        "/",
        "&SYSTEM",
        "  ibrav = 0",
        f"  nat = {len(crystal.labels)}",
        f"  ntyp = {len(species)}",
        f"  ecutwfc = {PLACEHOLDER}",
        f"  ecutrho = {PLACEHOLDER}",
        "/",
        "&ELECTRONS",
        "/",
        "ATOMIC_SPECIES",
        *(f"{s:<3} {atomic_masses[atomic_numbers[s]]:.3f}  {PLACEHOLDER}" for s in species),
        "CELL_PARAMETERS angstrom",
        *(f"  {_row(vector)}" for vector in crystal.cell),
        "ATOMIC_POSITIONS crystal",
        *(f"{s:<3} {_row(p)}" for s, p in zip(crystal.labels, crystal.frac, strict=True)),
        "K_POINTS automatic",
        PLACEHOLDER,
    ]
    return "\n".join(lines) + "\n"


def check_cif(expected: Crystal, text: str) -> None:
    """Raise ``ConvertError`` when the app does not read ``expected`` back from ``text``."""
    try:
        read = crystal_from_editor(InputEditor.from_text(text))
    except StructureError as exc:
        raise ConvertError(_("A verificação falhou: {exc}").format(exc=exc)) from exc
    distance = deviation(expected, read)
    if not distance <= LIMIT:
        message = _("A verificação falhou: desvio máximo {d} Å")
        raise ConvertError(message.format(d=f"{distance:.2e}"))
