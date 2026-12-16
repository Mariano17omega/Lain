"""The description and the method of each figure in an exported document (spec 146 R5, R8): every
figure has them, the method follows what was drawn, and its equations are what the code computes."""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from document_helpers import needs_latex
from every_text import every_block
from qe_studio.core.analysis import dos_compare, slack
from qe_studio.core.calculations import REGISTRY
from qe_studio.core.calculations import methods as common
from qe_studio.core.calculations.figure_text import REFERENCES, MethodBlock
from qe_studio.core.calculations.wannier90 import methods as wannier
from qe_studio.core.calculations.wannier90 import methods_kappa as kappa
from qe_studio.core.config import AppConfig
from qe_studio.core.detection import detect_folder
from qe_studio.core.plotting.document.methods import MethodWriter
from qe_studio.core.sniff import SniffCache
from test_wannier_figures import load
from test_wannier_layer import with_layer

from conftest import FIXTURES
from wannier_helpers import wannier_project, write_fingerprint

# The figures of the "Gráficos" tab: what draws one folder. Not the Wannier90 run, which only opens its
# figures, nor what is made of several folders (the bands with the DOS, the grids).
MADE_OF_OTHERS = ("bands_dos", "grid")
FIGURES = [
    module
    for module in REGISTRY
    if module.plottable and not module.figures and module.kind not in MADE_OF_OTHERS
]
RUNS = {
    "bands": "qe71_ilite_bands",
    "pdos": "qe71_ilite_pdos",
    "relax": "si_relax",
    "convergence": "qe71_montmorillonite_conv/ecutwfc",
    "scf": "qe731_ni_spin_fixed",
}
CODATA = {"e": 1.602176634e-19, "hbar": 1.054571817e-34, "kB": 8.617333262e-5}


@pytest.fixture
def project(tmp_path) -> Path:
    found = wannier_project(tmp_path / "raiz")
    write_fingerprint(found / "7_w90")
    return found


def method_of(folder: Path, kind: str, **changes) -> tuple[MethodBlock, ...]:
    sniff = SniffCache()
    (result,) = [r for r in detect_folder(folder, sniff.sniff) if r.module.kind == kind]
    dataset = result.module.load(result, sniff.sniff)
    params = result.module.default_params(AppConfig(), dataset)
    for name, value in changes.items():
        assert hasattr(params, name), name
        setattr(params, name, value)
    return result.module.method(dataset, params)


def wannier_method(project: Path, kind: str, **changes) -> tuple[MethodBlock, ...]:
    module, dataset, params = load(project, kind)
    for name, value in changes.items():
        assert hasattr(params, name), name
        setattr(params, name, value)
    return module.method(dataset, params)


# -- every figure has its texts --------------------------------------------------------------------
@pytest.mark.parametrize("module", FIGURES, ids=lambda module: module.kind)
def test_every_figure_has_a_description(module):
    assert module.explanation.strip()


@pytest.mark.parametrize("module", FIGURES, ids=lambda module: module.kind)
def test_every_figure_has_a_method(module, project):
    if module.kind.startswith("w90"):
        assert wannier_method(project, module.kind)
    else:
        assert method_of(FIXTURES / RUNS[module.kind], module.kind)


def test_no_text_quotes_a_number_of_the_calculation():
    """The texts are the same for every calculation: what varies is in the figure."""
    for module in FIGURES:
        assert "{" not in re.sub(r"\$[^$]*\$", "", module.explanation), module.kind


# -- the blocks --------------------------------------------------------------------------------------
def blocks() -> list[MethodBlock]:
    return [block for group in every_block() for block in group]


def test_each_equation_belongs_to_one_block():
    """Its name is the label in LaTeX: two with the same one would point to the wrong equation."""
    names = [name for block in dict.fromkeys(blocks()) for name, __ in block.equations]
    repeated = {name for name in names if names.count(name) > 1}
    # the marks of the two drawings (points only, or the whole path) are never in the same figure
    assert not repeated - {name for name, __ in wannier._marks(True).equations}


def test_the_marks_of_the_texts_resolve():
    known = {name for block in blocks() for name, __ in block.equations}
    for block in blocks():
        placed = set(re.findall(r"\[\[([\w-]+)\]\]", block.text))
        assert {name for name, __ in block.equations} <= placed <= known, block.title
        for cited in re.findall(r"\[(@[^\]]+)\]", block.text):
            assert {key.strip(" @") for key in cited.split(";")} <= set(REFERENCES)
        assert "[=" not in block.text, block.title


def test_the_limits_come_from_the_code():
    assert "$\\kappa_{e,ii} \\le 10^{-6}\\,K_{ii}$" in wannier._lost_digits().text
    assert "0.1 eV" in wannier._gaps().text


@pytest.mark.parametrize("language", ["pt_BR", "en"])
@needs_latex
def test_every_text_compiles(language, tmp_path):
    script = Path(__file__).with_name("every_text.py")
    done = subprocess.run(
        [sys.executable, str(script), language, str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=55,
        check=False,
    )
    assert (done.returncode, done.stdout.strip()) == (0, ""), done.stderr


# -- the method follows the figure -----------------------------------------------------------------
def test_the_surface_correction_is_told_only_where_it_was_used(project):
    assert wannier.SURFACE in wannier_method(project, "w90_kappa_e", surface_correction=True)
    assert wannier.SURFACE not in wannier_method(project, "w90_kappa_e", surface_correction=False)
    assert wannier.SURFACE not in wannier_method(project, "w90_seebeck", surface_correction=True)
    assert wannier.SURFACE not in wannier_method(project, "w90_zte", surface_correction=True)


def test_the_direction_is_told_only_where_it_was_used(project):
    assert wannier.DIRECTION not in wannier_method(project, "w90_pf")
    along = wannier_method(project, "w90_pf", direction=True, n_x=1.0, n_y=1.0)
    assert wannier.DIRECTION in along


def test_the_chemical_potential_or_the_temperature(project):
    assert wannier.AXIS_MU in wannier_method(project, "w90_sigma")
    against_t = wannier_method(project, "w90_sigma_t")
    assert wannier.AXIS_T in against_t and wannier.AXIS_MU not in against_t


def test_kappa_l_by_each_average_and_by_the_layer(project):
    directional = wannier_method(project, "w90_kappa_l", layer_2d=False)
    assert kappa.DIRECTIONAL in directional and kappa.HILL not in directional
    hill = wannier_method(project, "w90_kappa_l", layer_2d=False, slack_average="hill")
    assert kappa.HILL in hill and kappa.DIRECTIONAL not in hill
    module, dataset, params = load(project, "w90_kappa_l")
    params.layer_2d = True
    from_bulk = module.method(dataset, params)
    assert kappa.LAYER_BULK in from_bulk and kappa.LAYER not in from_bulk
    without = module.method(replace(dataset, layer=None), params)  # asked for, with none to use
    assert kappa.LAYER_BULK not in without and kappa.BULK in without
    layer = module.method(with_layer(dataset), params)
    assert kappa.LAYER in layer and kappa.LAYER_AUTOMATIC in layer and kappa.BULK not in layer
    params.layer_thickness = 8.0
    assert kappa.LAYER_TYPED in module.method(with_layer(dataset), params)


def test_the_gap_and_the_reference_of_the_bands():
    insulator = FIXTURES / "si_bands"
    fermi = method_of(insulator, "bands")
    assert common.BANDS_EDGES in fermi and common.REFERENCE_MIDGAP in fermi
    assert common.REFERENCE_VBM in method_of(insulator, "bands", reference="vbm")
    absolute = method_of(insulator, "bands", reference="absolute", legend_gap=False)
    assert absolute == (common.BANDS_PATH, common.REFERENCE_ABSOLUTE)
    metal = method_of(FIXTURES / "al_bands", "bands")
    assert metal == (common.BANDS_PATH, common.REFERENCE_FERMI)


def test_the_panels_drawn_are_the_ones_explained():
    folder = FIXTURES / "qe731_ni_spin_fixed"
    with_spin = method_of(folder, "scf")
    assert common.SCF_MAGNETIZATION in with_spin
    assert common.SCF_DELTA in with_spin and common.SCF_TOTAL not in with_spin
    total = method_of(folder, "scf", energy_mode="total")
    assert common.SCF_TOTAL in total and common.SCF_DELTA not in total
    fixed_cell = method_of(FIXTURES / "si_relax", "relax")
    assert common.RELAX_ENERGY in fixed_cell and common.RELAX_ENTHALPY not in fixed_cell
    assert common.RELAX_ENTHALPY in method_of(FIXTURES / "kao_vc_relax", "relax")


# -- written once ----------------------------------------------------------------------------------
def test_a_block_is_written_once_and_cited_after():
    writer = MethodWriter()
    first = writer.write([wannier.TDF, wannier.SIGMA], "fig:a")
    second = writer.write([wannier.TDF, wannier.SIGMA, wannier.SIGMA_S], "fig:b")
    assert first.count(r"\begin{equation}") == 2 and second.count(r"\begin{equation}") == 1
    assert r"Como na Figura \ref{fig:a}: a distribuição de transporte (equação \ref{eq:tdf})" in (
        second
    )
    assert writer.write([wannier.TDF, wannier.SIGMA], "fig:c") == (
        "O método é o mesmo da Figura \\ref{fig:a} (equações \\ref{eq:tdf} e \\ref{eq:sigma}).\n"
    )
    assert writer.cited == ["pizzi2014", "yates2007"]
    assert writer.references().count(r"\bibitem") == 2


# -- the equations against the code ----------------------------------------------------------------
def test_the_derived_quantities_are_the_equations_of_the_text(project):
    __, dataset, __ = load(project, "w90_zt")
    t = dataset.transport
    good = ~t.bad & ~t.noise.any(axis=-1)
    s, sigma, k = t.seebeck[good], t.sigma[good], t.k[good]
    temperature = np.broadcast_to(t.temperature, t.bad.shape)[good]
    product = np.swapaxes(s, -1, -2) @ sigma @ s  # P = Sᵀ σ S
    power_factor = np.diagonal(product, axis1=-2, axis2=-1)
    kappa_e = k - temperature[:, None, None] * product  # κ_e = K − T P
    diagonal = np.diagonal(kappa_e, axis1=-2, axis2=-1)
    assert len(s) > 100
    np.testing.assert_allclose(t.pf[good], power_factor, rtol=1e-9)
    np.testing.assert_allclose(t.kappa_e[good], kappa_e, rtol=1e-6, atol=1e-12)
    np.testing.assert_allclose(
        t.zte[good], temperature[:, None] * power_factor / diagonal, rtol=1e-6
    )
    lattice = np.full(len(t.temperature), 2.0)
    zt = temperature[:, None] * power_factor / (diagonal + 2.0)
    np.testing.assert_allclose(t.zt(lattice)[good], zt, rtol=1e-6)
    # S = σ⁻¹(σS), with the sign the text gives to σS
    np.testing.assert_allclose(np.linalg.solve(sigma, t.sigma_s[good]), s, rtol=0.02, atol=2e-6)


def test_the_surface_factor_is_the_equation_of_the_text(project):
    __, dataset, __ = load(project, "w90_sigma")
    surface, bulk = dataset.surface, dataset.bulk
    assert surface is not None and bulk is not None
    assert surface.v_material == pytest.approx(surface.n_material * bulk.v_atom)
    assert surface.factor == pytest.approx(surface.v_cell / surface.v_material)


def test_the_broadening_is_the_equation_of_the_text():
    degauss, width = 0.01, 0.03
    qe, bw, extra = dos_compare.gaussian_sigmas(degauss, width)
    assert qe == pytest.approx(degauss * 13.6057 / np.sqrt(2), rel=1e-5)
    assert bw == pytest.approx(width / np.sqrt(2))
    assert extra == pytest.approx(np.sqrt(qe**2 - bw**2))


def test_the_slack_model_is_the_equation_of_the_text():
    mass, volume, n, v_a, nu, t = 20.5, 14.2, 10, 3900.0, 0.21, 300.0
    info = slack.slack_info(mass, volume, n, v_a, nu)
    hbar, k_b = 1.054571817e-34, 1.380649e-23
    theta_d = 2 * np.pi * hbar / k_b * (3 / (4 * np.pi * volume * 1e-30)) ** (1 / 3) * v_a
    theta_a = theta_d / n ** (1 / 3)
    gamma = 1.5 * (1 + nu) / (2 - 3 * nu)
    correction = 1 - 0.514 / gamma + 0.228 / gamma**2
    prefactor = 2.43e-6 / correction  # the number the text gives for M̄ in u and δ in Å
    kappa_l = prefactor * mass * volume ** (1 / 3) * n ** (1 / 3) * theta_a**3 / (gamma**2 * t)
    assert (info.theta_d, info.theta_a, info.gamma) == pytest.approx((theta_d, theta_a, gamma))
    assert float(info.at(t)) == pytest.approx(kappa_l, rel=2e-3)
    assert slack.hill_velocity(6000.0, 3500.0) == pytest.approx(
        ((1 / 6000.0**3 + 2 / 3500.0**3) / 3) ** (-1 / 3)
    )


def test_the_layer_is_the_equations_of_the_text(project):
    __, dataset, __ = load(project, "w90_kappa_l")
    layer = with_layer(dataset).layer
    assert layer is not None and dataset.bulk is not None
    moduli = layer.moduli
    c11, c22, c12, c66 = (c * 1e8 * moduli.h * 1e-10 for c in moduli.c)  # kbar → Pa, × h
    k2d, g2d = (c11 + c22 + 2 * c12) / 4, c66
    assert (moduli.k2d, moduli.g2d) == pytest.approx((k2d, g2d))
    assert moduli.nu2d == pytest.approx((k2d - g2d) / (k2d + g2d))
    assert layer.v_l == pytest.approx(np.sqrt((k2d + g2d) / layer.rho2d))
    assert layer.v_t == pytest.approx(np.sqrt(g2d / layer.rho2d))
    surface = dataset.surface
    assert surface is not None
    assert layer.auto_thickness(dataset.bulk) == pytest.approx(
        surface.n_material * dataset.bulk.v_atom / moduli.area
    )


def test_boltzwann_writes_the_integrals_of_the_text():
    """σ, σS and K of the files against the integrals over the TDF BoltzWann wrote."""
    folder = FIXTURES / "qe71_ilite010_wannier"
    tdf = np.loadtxt(folder / "ilite_tdf.dat")
    tables = [np.loadtxt(folder / f"ilite_{name}.dat") for name in ("elcond", "sigmas", "kappa")]
    energy, step = tdf[:, 0], tdf[1, 0] - tdf[0, 0]
    e, unit = CODATA["e"], CODATA["e"] * 1e-15 / 1e-10 / CODATA["hbar"] ** 2  # eV·fs/(ħ²·Å) → SI
    found = []
    mu, temperature = tables[0][:, 0], tables[0][:, 1]
    inside = (temperature > 250) & (mu > energy[0] + 1) & (mu < energy[-1] - 1)
    for row in np.flatnonzero(inside):
        kt = CODATA["kB"] * temperature[row]
        x = (energy - mu[row]) / kt
        slope = 0.25 / np.cosh(np.clip(x, -200, 200) / 2) ** 2 / kt  # −∂f/∂E, 1/eV
        for column in (2, 4, 7):  # xx, yy, zz
            if tables[0][row, column] < 1:
                continue
            weighted = slope * tdf[:, column - 1] * unit * step
            sigma = e**2 * weighted.sum()
            heat = (weighted * ((energy - mu[row]) * e) ** 2).sum() / temperature[row]
            # the file has σS without the sign of the electron's charge
            current = e * (weighted * (energy - mu[row]) * e).sum() / temperature[row]
            found.append((sigma, tables[0][row, column], current, tables[1][row, column]))
            found.append((heat, tables[2][row, column], heat, tables[2][row, column]))
    computed = np.array(found)
    assert len(computed) > 50
    np.testing.assert_allclose(computed[:, 0], computed[:, 1], rtol=1e-4)
    np.testing.assert_allclose(
        computed[:, 2], computed[:, 3], rtol=1e-4, atol=1e-6 * np.abs(computed[:, 3]).max()
    )
