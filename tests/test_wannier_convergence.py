"""Spec 125: every Wannier90 figure says whether the run converged and how localised its functions
are, from the ``.wout`` of the ``.win``'s seed.

The fixture's ``.wout`` is the user's run, which converged neither time. No real run that converged
exists: that case, and the others, are made in the copy with Wannier90's own messages.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from qe_studio.core.calculations import module_for
from qe_studio.core.calculations.wannier90.data import load_wannier
from qe_studio.core.detection import detect_folder
from qe_studio.core.qe.units import BOHR_TO_ANGSTROM
from qe_studio.core.qe.wannier90.wout import read_wout
from qe_studio.core.sniff import SniffCache
from test_wannier_figures import draw, load

from wannier_helpers import wannier_project, write_fingerprint

FIGURES = module_for("wannier90").figures

NO_WOUT = "Sem a saída do wannier90.x (.wout): a convergência da Wannierização não foi conferida"
NO_FINAL = "O ilite.wout não tem o estado final das funções de Wannier: o wannier90.x terminou?"
DIS = (
    "O desemaranhamento não convergiu (ilite.wout): fora da janela congelada o subespaço não é o "
    "ótimo e a interpolação perde precisão. Aumente dis_num_iter"
)
WANN = (
    "A wannierização não convergiu (ilite.wout): o espalhamento ainda mudou 3.3 % nas últimas 50 "
    "iterações. Aumente num_iter e use conv_window"
)
SPREADS = (
    "Espalhamentos (ilite.wout): Ω_I = 445.7, Ω_D = 55.8, Ω_OD = 204.8, total = 706.2 Å²; "
    "maior função: 98.1 Å²"
)


@pytest.fixture
def project(tmp_path):
    proj = wannier_project(tmp_path / "raiz")
    write_fingerprint(proj / "7_w90")
    return proj


def wout_of(project: Path) -> Path:
    return project / "7_w90" / "ilite.wout"


def edit(project: Path, old: str, new: str, count: int = 1) -> None:
    path = wout_of(project)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) >= count
    path.write_text(text.replace(old, new, count), encoding="utf-8")


def dataset(project: Path):
    sniff = SniffCache().sniff
    (result,) = [r for r in detect_folder(project / "7_w90", sniff) if r.kind == "wannier90"]
    return load_wannier(result, sniff)


def lines(project: Path) -> list[str]:
    return list(dataset(project).groups["convergence"])


# -- the reader ---------------------------------------------------------------------------------
def test_what_the_users_run_says(project):
    wout = read_wout(wout_of(project))
    assert wout.disentangled and wout.dis_converged is False
    assert not wout.converged and wout.finished
    assert wout.change is not None and wout.change[1] == 50
    assert wout.change[0] == pytest.approx((729.3723999385 - 706.2001602214) / 706.2001602214)
    spreads = wout.spreads
    assert spreads is not None
    assert spreads.omega_i == pytest.approx(445.665562152)
    assert spreads.omega_d == pytest.approx(55.779250870)
    assert spreads.omega_od == pytest.approx(204.755347199)
    assert spreads.total == pytest.approx(706.200160221)
    # The Final State's, not the Initial State's 215.6.
    assert "215.56801084" in wout_of(project).read_text(encoding="utf-8")
    assert spreads.largest == pytest.approx(98.14369081)


# -- the notes ----------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", ["w90_bands", "w90_zt"])
def test_the_bands_and_zt_figures_say_it_did_not_converge(project, kind):
    module, data, params = load(project, kind)
    __, info = draw(module, data, params)
    assert {DIS, WANN, SPREADS} <= set(info.notes)
    assert NO_WOUT not in info.notes and NO_FINAL not in info.notes


def test_every_figure_shows_them_right_after_what_could_not_be_read(project):
    (project / "7_w90" / "ilite.eig").write_text("not an eig\n", encoding="utf-8")
    data = dataset(project)
    (unread,) = data.groups["read"]
    assert "ilite.eig" in unread
    for kind in FIGURES:
        assert module_for(kind).notes(data)[:4] == [unread, DIS, WANN, SPREADS], kind
    assert list(data.diagnostics[:4]) == [unread, DIS, WANN, SPREADS]


def test_with_both_messages_only_the_spreads_are_left(project):
    edit(project, "criteria not satisfied", "criteria satisfied")
    edit(
        project,
        " Final State",
        "             <<< Wannierisation convergence criteria satisfied >>>\n\n Final State",
    )
    assert lines(project) == [SPREADS]


@pytest.mark.parametrize("name", [None, "other.wout"])
def test_without_the_seeds_wout_the_figures_still_open(project, name):
    if name is None:
        wout_of(project).unlink()
    else:  # a run of another seed in the folder says nothing about this one
        wout_of(project).rename(wout_of(project).with_name(name))
    for kind in FIGURES:
        module, data, params = load(project, kind)
        __, info = draw(module, data, params)
        assert NO_WOUT in info.notes, kind
        assert list(data.groups["convergence"]) == [NO_WOUT]


@pytest.mark.parametrize(
    "cut",
    [
        " Final State",  # an interrupted job, or only the -pp
        "  WF centre and spread    3  (  2.050919",  # in the middle of the final state
        "                               Omega OD     =",
    ],
)
def test_without_the_whole_final_state(project, cut):
    text = wout_of(project).read_text(encoding="utf-8")
    assert cut in text
    wout_of(project).write_text(text[: text.index(cut)], encoding="utf-8")
    assert lines(project) == [NO_FINAL, DIS]


def test_without_disentanglement_nothing_speaks_of_it(project):
    path = wout_of(project)
    kept = [row for row in path.read_text(encoding="utf-8").splitlines() if "<-- DIS" not in row]
    path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    assert lines(project) == [WANN, SPREADS]


@pytest.mark.parametrize("before, warns", [("706.2501602214", False), ("706.3001602214", True)])
def test_a_spread_that_barely_changed_is_converged(project, before, warns):
    edit(project, "729.3723999385", before)  # 0.007 % and 0.014 % over the last one
    assert any(line.startswith("A wannierização") for line in lines(project)) is warns


def test_one_printed_iteration_gives_no_change(project):
    path = wout_of(project)
    kept = [row for row in path.read_text(encoding="utf-8").splitlines() if "   450  " not in row]
    path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    assert read_wout(path).change is None
    assert lines(project) == [DIS, SPREADS]


def test_the_gamma_only_rows_have_no_gradient(project):
    edit(project, "     9.1038337233      ", " " * 23)
    edit(project, "     7.7125380436      ", " " * 23)
    assert lines(project) == [DIS, WANN, SPREADS]


def test_spreads_in_bohr_are_given_in_angstrom(project):
    edit(project, "Spreads (Ang^2)", "Spreads (Bohr^2)")
    spreads = read_wout(wout_of(project)).spreads
    assert spreads is not None
    assert spreads.total == pytest.approx(706.200160221 * BOHR_TO_ANGSTROM**2)
    assert spreads.largest == pytest.approx(98.14369081 * BOHR_TO_ANGSTROM**2)


def test_selective_localisation_has_no_spreads_line(project):
    edit(project, "Omega I      =", "Omega IOD    =")
    edit(project, "Omega OD     =", "Omega Rest   =")
    wout = read_wout(wout_of(project))
    assert wout.finished and wout.spreads is None
    assert lines(project) == [DIS, WANN]


def test_a_new_wout_drops_the_cached_dataset(project):
    path = wout_of(project)
    text = path.read_text(encoding="utf-8")
    path.unlink()
    assert lines(project) == [NO_WOUT]
    path.write_text(text, encoding="utf-8")
    assert lines(project) == [DIS, WANN, SPREADS]
