"""The user's cluster scripts in ``Documentation/``, which only the development repository has.

The public repository gets release snapshots without ``Documentation/``: a test that reads these
scripts carries ``needs_reference`` and is skipped there, while the development checkout runs it."""

from pathlib import Path

import pytest

REFERENCE = Path(__file__).parents[1] / "Documentation" / "Referencia_de_scripts_QSUB"
needs_reference = pytest.mark.skipif(
    not REFERENCE.is_dir(), reason="Documentation/ is only in the development repository"
)

# The user's convergence tests (spec 148), with the same rule.
CONVERGENCE = REFERENCE.parent / "Referencia_testes_convergencia"
needs_convergence = pytest.mark.skipif(
    not CONVERGENCE.is_dir(), reason="Documentation/ is only in the development repository"
)

# QE's own .gitignore leaves its ``*.out`` (the reference outputs the examples corpus is built
# from) out of git, so a checkout of the development repository has the sources but not the
# outputs: only the developer's disk does. A test that needs them carries ``needs_qe_outputs``.
QE_SOURCE = Path(__file__).parents[1] / "Documentation" / "Quantum_ESPRESSO-qe-7.3"
needs_qe_outputs = pytest.mark.skipif(
    not (QE_SOURCE / "PP" / "examples" / "example01" / "reference" / "si.scf.out").is_file(),
    reason="QE's reference outputs (*.out) are git-ignored: only the developer's disk has them",
)
