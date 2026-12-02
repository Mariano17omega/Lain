"""The plots of a Wannier90 + BoltzWann run (specs 113 and 114), without Qt.

``data`` loads the ``WannierDataset`` every figure draws from: the folder's own files (``own_files``),
the folders of the bands, PDOS, bulk and thermo_pw runs (``other_folders``) and the checks of the
user's script (``diagnostics``), after the convergence the ``.wout`` reports (``convergence``,
spec 125). The readers are in ``core/qe/wannier90/`` and the physics in
``core/analysis/`` (``transport``, ``slack``, ``bulk``, ``surface``, ``dos_compare``).
"""
