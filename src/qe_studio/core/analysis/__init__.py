"""Sums over results already computed (spec 78.5), without Qt.

- ``adsorption_energy``: the final energies of SCF outputs and the user's equation over them
  ("Calcular adsorção…", spec 78).
- ``level_of_theory``: what each output was computed with (cutoffs, functional, dispersion,
  pseudopotentials, occupations, spin, cell, k-points, composition), and its texts (spec 97).
- ``consistency``: the warnings when the energies of the equation are not comparable or the atoms do
  not balance, and the notes of the report (spec 97).
- ``adsorption_report``: the Markdown report of the window, never over a file.
- ``expression``: the evaluator of that equation, over a whitelist of the AST (never ``eval``).
- ``transport``: the thermoelectric quantities of the BoltzWann tensors (sign of σS, κ_e, masks, PF,
  ZT_e, ZT), the DFT gaps and the spurious Wannier90 states (spec 113); ``transport_direction``: those
  tensors along a direction n, ``n̂ᵀT n̂`` (spec 124).
- ``slack``: κ_L of the Slack model; ``bulk``: the bulk's facts it and the correction need;
  ``surface``: the surface correction by the bulk's volume; ``dos_compare``: the BoltzWann DOS against
  projwfc.x's (spec 113).
- ``layer2d``: the 2D moduli of a layer from thermo_pw's C_ij of its supercell, and its κ_L of Slack
  (spec 123).
"""
