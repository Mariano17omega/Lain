"""Convergence test: the total energy of the same SCF against ``ecutwfc`` or the k-point mesh (spec 148).

``series`` recognizes the folder and its runs, ``data`` reads the points, ``criterion`` has the sums (the
order, the steps, the converged point), ``params`` the plot parameters, ``render`` the figure,
``table`` its CSV and ``module`` ties the parts together.
"""

from .data import ConvergenceDataset
from .module import ConvergenceModule
from .params import ConvergenceParams

__all__ = ["ConvergenceDataset", "ConvergenceModule", "ConvergenceParams"]
