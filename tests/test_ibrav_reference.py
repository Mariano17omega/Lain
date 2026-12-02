"""Spec 108 R2.8: the port gives what the user's ``ibrav0_para_ibrav.py`` gives.

The script lives in ``Documentation/`` (development repository only), hence ``needs_reference``; the
golden the CI uses is the fixture ``qe71_ilite_thermo/scf.in``. The one place they may differ is the
automatic mesh: where the script's loses more than 5 % of the k density, the port adds points
(R3.1), so there the port's mesh is at least the script's on each axis and keeps 95 %.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from qe_studio.core.calc_create.ibrav import IbravConversionError, convert_to_ibrav
from qe_studio.core.qe.input_edit import InputEditor
from qe_studio.core.qe.pw_input import fortran_float, fortran_int
from reference_helpers import needs_reference

from conftest import FIXTURES
from qe_examples_helpers import CASES, PW

pytestmark = [needs_reference, pytest.mark.filterwarnings("ignore::DeprecationWarning")]

SCRIPT = (
    Path(__file__).parents[1]
    / "Documentation"
    / "Exemplos_Thermo_PW_e_Wannier90"
    / "scripts"
    / "ibrav0_para_ibrav.py"
)
EXAMPLES = sorted(
    {
        case.input_path
        for case in CASES
        if case.program == PW
        and fortran_int(InputEditor.from_text(case.input_text).get("system", "ibrav")) == 0
    }
)
INPUTS = [
    FIXTURES / "qe71_ilite_thermo" / "scf-base.in",
    FIXTURES / "kao_surface_inputs" / "scf-kaolinite.in",
    *EXAMPLES,
]


@pytest.fixture(scope="module")
def script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ibrav0_para_ibrav", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def facts(text: str):
    """ibrav, celldm(1..6), labels, positions, automatic mesh and K_POINTS rows of an input."""
    editor = InputEditor.from_text(text)
    celldm = [fortran_float(editor.get("system", f"celldm({i})") or "0") for i in range(1, 7)]
    lines = editor.card("ATOMIC_POSITIONS").lines
    labels = [line.split()[0] for line in lines]
    frac = np.array([[float(v) for v in line.split()[1:4]] for line in lines])
    card = editor.card("K_POINTS")
    mesh = None
    if card is not None and card.option == "automatic":
        mesh = tuple(int(v) for v in card.lines[0].split()[:3])
    rows = [line.split() for line in card.lines] if card is not None else []
    return fortran_int(editor.get("system", "ibrav")), celldm, labels, frac, mesh, rows


def ratio(new: tuple[int, ...], old: tuple[int, ...], lattice_points: int) -> float:
    return float(np.prod(new)) / (float(np.prod(old)) * lattice_points)


@pytest.mark.parametrize("path", INPUTS, ids=[str(p.relative_to(FIXTURES)) for p in INPUTS])
def test_the_port_gives_what_the_script_gives(script, path):
    convert_to_ibrav.cache_clear()
    text = path.read_text(encoding="utf-8", errors="replace")
    try:
        expected, __, __ = script.converte(text)
    except script.ErroConversao:
        with pytest.raises(IbravConversionError):
            convert_to_ibrav(text)
        return
    conversion = convert_to_ibrav(text)
    ibrav, celldm, labels, frac, mesh, rows = facts(conversion.text)
    s_ibrav, s_celldm, s_labels, s_frac, s_mesh, s_rows = facts(expected)
    assert ibrav == s_ibrav
    assert celldm == pytest.approx(s_celldm, abs=1e-8)
    assert labels == s_labels
    delta = frac - s_frac
    assert np.abs(delta - np.round(delta)).max() < 1e-8
    if s_mesh is None:  # gamma or a list: the same rows (numbers to 1e-8, weights and labels)
        assert len(rows) == len(s_rows)
        for row, s_row in zip(rows, s_rows, strict=True):
            numbers = [fortran_float(v) for v in row[:3]]
            if len(row) >= 3 and None not in numbers:
                assert numbers == pytest.approx([float(v) for v in s_row[:3]], abs=1e-8)
                assert row[3:] == s_row[3:]
            else:
                assert row == s_row
        return
    assert mesh is not None and conversion.kmesh_before is not None
    if mesh != s_mesh:  # only the 95 % rule may change the script's mesh
        old, n = conversion.kmesh_before.n, conversion.lattice_points
        assert ratio(s_mesh, old, n) < 0.95 <= ratio(mesh, old, n)
        assert all(a >= b for a, b in zip(mesh, s_mesh, strict=True))
