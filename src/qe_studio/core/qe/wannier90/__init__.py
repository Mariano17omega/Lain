"""What Wannier90 and its BoltzWann module wrote, read back without Qt (spec 113 R1, R3).

``win`` reads the ``.win`` (keys, blocks, cell and atoms), ``bands`` the interpolated bands
(``<seed>_band.dat``, ``<seed>_band.labelinfo.dat``) and the ``.eig`` of pw2wannier90.x,
``boltzwann`` the transport grids, the DOS and the relaxation time of postw90.x, ``wout`` the
convergence of the wannier90.x run (spec 125), and ``sources``
finds the other folders a plot of the run reads (bands, PDOS, the bulk's thermo_pw and SCF) in its
``fingerprint.md``. The physics over them is in ``core/analysis/``; the dataset that puts them
together is ``core/calculations/wannier90/``.
"""
