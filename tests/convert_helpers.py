"""Inputs and readings shared by the tests of the unit and ``ibrav`` conversions (spec 144)."""

from pathlib import Path

import numpy as np

from qe_studio.core.calc_create.convert.source import Source, source_of
from qe_studio.core.qe.input_edit import InputEditor

BOHR = 0.529177210903  # Å, QE's
ILITE = "qe71_ilite_thermo/scf-base.in"

# alat = celldm(1) = 10.0 Bohr is not |v1| (7.0711 Bohr), and the k points are in 2π/alat.
ALAT = """\
&CONTROL
  calculation = 'nscf'   ! keep me
/
&SYSTEM
  ibrav = 0, celldm(1) = 10.0
  nat = 2, ntyp = 1
  ecutwfc = 30.0
/
&ELECTRONS
/
ATOMIC_SPECIES
  Si 28.086 Si.UPF
CELL_PARAMETERS alat
  0.5 0.5 0.0
  0.0 0.5 0.5
  0.5 0.0 0.5
ATOMIC_POSITIONS {alat}  ! two atoms
  Si   0.00  0.00  0.00  0 0 0  ! fixed
! a comment between the rows

  Si   0.25  0.25 -0.25
K_POINTS tpiba
2
  0.5 0.5 0.5 1.0  ! L
  1.0 0.0 0.0 3.0
"""

IBRAV2 = """\
&CONTROL
/
&SYSTEM
  ibrav = 2, celldm(1) = 10.2, nat = 2, ntyp = 1, ecutwfc = 30
/
&ELECTRONS
/
ATOMIC_SPECIES
Si 28.086 Si.UPF
ATOMIC_POSITIONS alat
Si 0.00 0.00 0.00
Si 0.25 0.25 0.25
K_POINTS tpiba
1
0.5 0.5 0.5 1
"""


def source(text: str, name: str = "scf.in") -> Source:
    return source_of(Path(name), text.encode("utf-8"))


def k_cartesian(text: str, alat_bohr: float) -> np.ndarray:
    """The points of a ``K_POINTS`` list in 2π/alat, in Bohr⁻¹ without the 2π."""
    card = InputEditor.from_text(text).card("K_POINTS")
    assert card is not None and card.option == "tpiba"
    return np.array([[float(v) for v in row.split()[:3]] for row in card.lines[1:]]) / alat_bohr
