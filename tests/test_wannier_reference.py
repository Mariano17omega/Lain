"""The port against the user's own script (spec 113 R2.5): the same functions on the same data.

``plot_wannier_pure.py`` lives in ``Documentation/``, only in the development repository. It is
executed into a module of its own (no ``__pycache__`` is written next to it) inside
``matplotlib.rc_context()``, so the ``rcParams.update`` it does on import is undone.
"""

from __future__ import annotations

import types
from pathlib import Path

import matplotlib
import numpy as np
import pytest

from qe_studio.core.analysis.slack import kappa_l
from qe_studio.core.analysis.transport import dft_gaps, plane_block, tensor6, tensor9
from qe_studio.core.qe.wannier90.boltzwann import COMPONENTS, load_boltz
from reference_helpers import needs_reference

from conftest import FIXTURES

SCRIPT = (
    Path(__file__).parents[1]
    / "Documentation"
    / "Exemplos_Thermo_PW_e_Wannier90"
    / "scripts"
    / "plot_wannier_pure.py"
)
RUN = FIXTURES / "qe71_ilite_wannier"

pytestmark = [
    needs_reference,
    pytest.mark.skipif(not SCRIPT.is_file(), reason="the user's Wannier90 script is not here"),
]


@pytest.fixture(scope="module")
def script() -> types.ModuleType:
    module = types.ModuleType("plot_wannier_pure")
    module.__file__ = str(SCRIPT)
    code = compile(SCRIPT.read_text(encoding="utf-8"), str(SCRIPT), "exec")
    with matplotlib.rc_context():
        exec(code, module.__dict__)  # the user's own script, run only to compare with it
    return module


def close(a, b) -> bool:
    return bool(np.allclose(a, b, rtol=1e-12, atol=0.0, equal_nan=True))


def test_load_boltz_reads_the_same_grids(script):
    for kind, ncomp in COMPONENTS.items():
        mu, temperature, data = script.load_boltz(RUN / f"ilite_{kind}.dat", ncomp)
        grid = load_boltz(RUN / f"ilite_{kind}.dat", ncomp)
        assert close(grid.mu, mu) and close(grid.temperature, temperature)
        assert close(grid.data, data)


def test_the_plane_blocks_are_the_scripts_sym2_and_seebeck2(script):
    elcond = load_boltz(RUN / "ilite_elcond.dat", 6).data
    seebeck = load_boltz(RUN / "ilite_seebeck.dat", 9).data
    assert close(plane_block(tensor6(elcond), "z"), script.sym2(elcond))
    assert close(plane_block(tensor9(seebeck), "z"), script.seebeck2(seebeck))


@pytest.mark.parametrize("nu", [0.0, 0.27139, 0.45])
def test_kappa_l_is_the_scripts_slack(script, nu):
    temperatures = np.linspace(50.0, 900.0, 18)
    args = (20.915588210526312, 12.27258556143805, 19, 6391.53, 3568.997, nu)
    expected, info = script.kappa_L_slack(temperatures, *args)
    found, mine = kappa_l(temperatures, *args)
    assert close(found, expected)
    for name, key in (
        ("v_a", "v_a"),
        ("theta_d", "theta_D"),
        ("theta_a", "theta_a"),
        ("gamma", "gamma"),
        ("a", "A"),
        ("delta", "delta"),
    ):
        assert close(getattr(mine, name), info[key])


def test_dft_gaps_are_the_scripts(script):
    rng = np.random.default_rng(113)
    lows = np.sort(rng.uniform(-6.0, 6.0, 40))
    ranges = [
        (float(a), float(a + w)) for a, w in zip(lows, rng.uniform(0.0, 0.6, 40), strict=True)
    ]
    for gmin in (0.0, 0.1, 0.3):
        assert dft_gaps(ranges, -3.0, 3.0, gmin) == script.dft_gaps(ranges, -3.0, 3.0, gmin)
