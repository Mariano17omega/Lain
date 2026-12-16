"""The data of the convergence test figure as columns. Their names are data, the same in every language
(a script that reads an old CSV keeps finding them): never translated."""

from __future__ import annotations

import numpy as np

from ...plotting.table import FULL_PRECISION, Column, PlotTable
from .data import ConvergenceDataset


def convergence_table(dataset: ConvergenceDataset) -> PlotTable:
    """The value changed, the energy and the signed ΔE (empty at the first point)."""
    if dataset.by_mesh:
        varied = Column("Malha de k-points", np.array(dataset.labels))
    else:
        varied = Column("ecutwfc (Ry)", np.array(dataset.positions))
    energy = Column("Energia total (Ry)", np.array(dataset.energies), FULL_PRECISION)
    return PlotTable((varied, energy, Column("ΔE (Ry)", np.array([np.nan, *dataset.deltas]))))
