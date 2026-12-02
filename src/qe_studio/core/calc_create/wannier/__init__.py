"""What the "Wannier90 (BoltzWann)" type of "Criar cálculo" computes (spec 111), without Qt.

``kmesh`` ports the ``kmesh.pl`` of Wannier90 (the explicit k-point list of the NSCF and of the
``.win``), ``geometry`` reads the non-periodic direction of a slab (``boltz_2d_dir`` and the
BoltzWann ``kmesh``), ``windows`` sets the chemical potentials and the disentanglement windows from
the SCF's Fermi energy, and ``win`` writes the rows of the ``.win`` blocks. The type itself, which
puts them together, is ``core/calc_create/types/wannier90.py``.
"""
