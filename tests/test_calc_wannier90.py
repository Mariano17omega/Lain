"""Spec 111: the "Wannier90 (BoltzWann)" type of "Criar cálculo".

The reference is the user's own run, ``fixtures/qe71_ilite_wannier``: the illite (001) slab with MeHg.
Its ``scf.in`` is the SCF given in step 1, ``scf.out`` (trimmed) the output next to it; ``nscf.in``,
``ilite.pw2wan.in`` and ``ilite.win`` are what the user wrote by hand, and ``kpts_qe.txt`` /
``kpts_w90.txt`` what ``kmesh.pl 5 5 1`` printed. With the example's values typed, what the type writes
must be those files.
"""

import dataclasses
import re

import numpy as np
import pytest

from qe_studio.core.calc_create.kpath import KMesh, KPath, KPoint
from qe_studio.core.calc_create.scf_info import read_scf
from qe_studio.core.calc_create.types import by_id, shown_fields
from qe_studio.core.calc_create.types.wannier90 import NONCOLLINEAR_REFUSED, SPIN_REFUSED
from qe_studio.core.calc_create.types.wannier90_fields import PDOS, RANDOM, SCDM
from qe_studio.core.calc_create.wannier.geometry import periodicity
from qe_studio.core.calc_create.wannier.kmesh import kmesh_qe, kmesh_wannier, qe_card
from qe_studio.core.calc_create.wannier.win import path_rows
from qe_studio.core.calc_create.writer import create_folder
from qe_studio.core.detection import detect_folder
from qe_studio.core.qe.input_edit import InputEditor
from qe_studio.core.qe.input_semantics import check_input
from qe_studio.core.sniff import FileKind, SniffCache

from calc_helpers import JOBS, expanded, from_text
from conftest import FIXTURES

ILITE = FIXTURES / "qe71_ilite_wannier"
BULK = FIXTURES / "qe71_ilite_thermo" / "scf-base.in"
TYPE = by_id("wannier90")
# The band path of the user's .win: G - Z - C2 - Y2 - G.
PATH = KPath(
    (
        KPoint("G", (0.0, 0.0, 0.0)),
        KPoint("Z", (0.0, 0.5, 0.0)),
        KPoint("C2", (-0.5, 0.5, 0.0)),
        KPoint("Y2", (-0.5, 0.0, 0.0)),
        KPoint("G", (0.0, 0.0, 0.0)),
    )
)
EXAMPLE = {  # the values of the user's example, typed
    "kmesh": "5 5 1",
    "nbnd": 264,
    "num_wann": 147,
    "kpath": PATH,
    "boltz_mu_min": -2.033,
    "boltz_mu_max": 1.967,
    "dis_win_max": 4.467,
    "dis_win_min": -10.533,
    "dis_froz_max": 0.467,
    "dis_froz_min": -5.544,
}
SCDM_TYPED = {"projections": SCDM, "scdm_mu": -9.0, "scdm_sigma": 4.183}  # spec 126, typed
# The lines of the .win whose value the type writes with a comment the user's file has in Portuguese.
COMMENTED = (
    "boltz_2d_dir",
    "boltz_mu_min",
    "boltz_mu_max",
    "dis_win_max",
    "dis_win_min",
    "dis_froz_max",
    "dis_froz_min",
)


def ilite():
    return read_scf(ILITE / "scf.in")


def plan(scf=None, mode="padrao", **values):
    return TYPE.plan(scf or ilite(), {**EXAMPLE, **values}, JOBS, mode)


def text_of(result, key: str) -> str:
    planned = result.by_key(key)
    assert planned is not None
    return planned.text


def lines(text: str) -> list[str]:
    return text.splitlines()


# -- R1: the type and its files --------------------------------------------------------------------
def test_the_five_files_in_their_tabs():
    result = plan()
    assert result.ok, result.errors
    assert [(f.key, f.name, f.tab_label) for f in result.files] == [
        ("script", "wannier90.qsub", "Script (wannier90.qsub)"),
        ("scf", "scf_ilite.in", "SCF (scf_ilite.in)"),
        ("nscf", "nscf_ilite.in", "NSCF (nscf_ilite.in)"),
        ("pw2wan", "ilite.pw2wan.in", "pw2wannier90 (ilite.pw2wan.in)"),
        ("win", "ilite.win", "Wannier90 (ilite.win)"),
    ]
    assert [f.kind for f in result.files] == [
        "qsub",
        "pw_input",
        "pw_input",
        "qe_input",
        "qe_input",
    ]


def test_the_pw2wan_name_can_change_and_the_win_follows_the_seed():
    ids = {f.id for f in TYPE.fields(ilite(), JOBS)}
    assert {"name:scf", "name:nscf", "name:pw2wan"} <= ids and "name:win" not in ids
    renamed = plan(mode="avancado", **{"name:pw2wan": "w.in"})
    assert renamed.by_key("pw2wan").name == "w.in"
    assert '-i "w.in" > "w.out"' in expanded(renamed.files[0].text)
    other = from_text(ilite().text.replace("prefix = 'ilite'", "prefix = 'mehg 001'"))
    assert [f.name for f in TYPE.input_files(other)][2:] == ["mehg_001.pw2wan.in", "mehg_001.win"]


def test_step_1_refuses_spin_noncollinear_and_an_unreadable_structure():
    text = ilite().text
    assert TYPE.check_scf(ilite()) is None
    spin = from_text(text.replace("ibrav = 0", "ibrav = 0\n  nspin = 2"))
    assert TYPE.check_scf(spin) == SPIN_REFUSED
    assert SPIN_REFUSED == (
        "O tipo Wannier90 não trata spin polarizado (nspin = 2): o pw2wannier90.x roda uma vez "
        "por canal"
    )
    noncollinear = from_text(text.replace("ibrav = 0", "ibrav = 0\n  noncolin = .true."))
    assert TYPE.check_scf(noncollinear) == NONCOLLINEAR_REFUSED
    broken = from_text(text.replace("CELL_PARAMETERS angstrom", "CELL_PARAMETERS furlong"))
    assert broken.structure_problem and broken.structure_problem in TYPE.check_scf(broken)


def test_an_empty_form_still_plans_every_file():
    """The window shows the files while fields are missing; the errors keep "Criar" disabled."""
    result = TYPE.plan(ilite(), {}, JOBS)
    assert [f.key for f in result.files] == ["script", "scf", "nscf", "pw2wan", "win"]
    assert {"num_wann", "kpath"} <= set(result.problems) and not result.ok


# -- R2: the SCF and the NSCF ----------------------------------------------------------------------
def test_the_nscf_is_the_users():
    result = plan()
    nscf = InputEditor.from_text(text_of(result, "nscf"))
    assert nscf.get("control", "calculation") == "nscf"
    assert [nscf.get("system", key) for key in ("nosym", "noinv", "nbnd")] == [
        ".true.",
        ".true.",
        "264",
    ]
    assert nscf.get("electrons", "diago_full_acc") == ".true."
    assert nscf.get("system", "occupations") == "smearing"  # as the SCF has it
    # The same text as the user's nscf.in, but for blank lines (and the units' outdir/pseudo_dir).
    users = [line for line in lines((ILITE / "nscf.in").read_text()) if line.strip()]
    ours = [line for line in lines(text_of(result, "nscf")) if line.strip()]
    assert ours == users
    errors = [i for i in check_input(text_of(result, "nscf")).issues if i.severity == "error"]
    assert errors == []


def test_the_nscf_list_is_kmesh_pl():
    result = plan()
    card = InputEditor.from_text(text_of(result, "nscf")).card("K_POINTS")
    assert card is not None and card.option == "crystal" and len(card.lines) == 26
    expected = (ILITE / "kpts_qe.txt").read_text()
    assert expected in text_of(result, "nscf")  # the card, line by line, as kmesh.pl printed it


def test_kmesh_ports_kmesh_pl():
    mesh = KMesh((5, 5, 1))
    assert ["K_POINTS crystal", "25", *kmesh_qe(mesh)] == lines((ILITE / "kpts_qe.txt").read_text())
    assert kmesh_wannier(mesh) == lines((ILITE / "kpts_w90.txt").read_text())
    option, body = qe_card(KMesh((2, 3, 4), (1, 1, 1)))  # the shift is not used, as in kmesh.pl
    assert option == "crystal" and body[0] == "24" and len(body) == 25
    assert body[1:4] == [
        "  0.00000000  0.00000000  0.00000000  4.166667e-02",
        "  0.00000000  0.00000000  0.25000000  4.166667e-02",
        "  0.00000000  0.00000000  0.50000000  4.166667e-02",
    ]


def test_the_scf_is_kept_and_a_shifted_mesh_is_said():
    result = plan()
    scf = InputEditor.from_text(text_of(result, "scf"))
    assert KMesh.parse(scf.card("K_POINTS").lines[0]) == KMesh((5, 5, 1))
    shifted = plan(kmesh="5 5 1 1 1 0")
    assert shifted.advice["kmesh"] == (
        "A lista do NSCF é centrada em Γ, como a do kmesh.pl: o deslocamento do SCF não é usado"
    )
    assert "kmesh" not in plan().advice


def test_the_nscf_fields_are_in_the_standard_mode():
    scf = ilite()
    shown = {f.id: f for f in shown_fields(TYPE.fields(scf, JOBS), "padrao", {})}
    assert {"nbnd", "kmesh", "boltz_2d_dir", "num_wann", "kpath", "boltz_mu_min"} <= set(shown)
    assert shown["kmesh"].label == "Malha do NSCF e do Wannier90 (mp_grid)"
    assert shown["kmesh"].default == KMesh((5, 5, 1))
    assert shown["nbnd"].default == 317  # 20 % above the 264 states of scf.out (no nbnd in scf.in)
    assert "boltz_kmesh" not in shown  # computed from the structure; the avancado mode shows it


def test_tetrahedra_become_smearing_in_the_nscf():
    """pw.x refuses tetrahedra without an automatic mesh, and the NSCF's list is explicit."""
    text = ilite().text.replace("occupations ='smearing'", "occupations ='tetrahedra_opt'")
    result = plan(from_text(text))
    nscf = InputEditor.from_text(text_of(result, "nscf"))
    assert nscf.get("system", "occupations") == "smearing"
    assert any("tetrahedra_opt" in note for note in result.notes)
    assert InputEditor.from_text(text_of(result, "scf")).get("system", "occupations") == (
        "tetrahedra_opt"
    )


# -- R3: the pw2wan.in -----------------------------------------------------------------------------
def test_the_pw2wan_is_the_users_but_for_outdir():
    ours = [line.rstrip() for line in lines(text_of(plan(), "pw2wan"))]
    users = [line.rstrip() for line in lines((ILITE / "ilite.pw2wan.in").read_text())]
    assert ours[1] == "   outdir = './tmp/'" and users[1] == "   outdir = './tmp'"
    assert ours[:1] + ours[2:] == users[:1] + users[2:]


# -- R4: the .win ----------------------------------------------------------------------------------
def _value(line: str) -> tuple[str, str]:
    key, value = line.split("!")[0].split("=")
    return key.strip(), value.strip()


def _numbers(line: str) -> tuple[str, list[float]]:
    label, *rest = line.split()
    return label, [float(v) for v in rest]


def _block(text: str, name: str) -> list[str]:
    rows = lines(text)
    return rows[rows.index(f"begin {name}") + 2 : rows.index(f"end {name}")]  # after "Ang"


def users_win() -> list[str]:
    """The user's ``ilite.win`` with the iterations of spec 126 R1, the only lines the template changes
    besides the keys of the protocol: 2000 and 5000 iterations, and ``conv_window`` after ``num_iter``."""
    users = lines((ILITE / "ilite.win").read_text())
    r1 = {
        "dis_num_iter      = 120": ["dis_num_iter      = 2000"],
        "num_iter          = 500": ["num_iter          = 5000", "conv_window       = 3"],
    }
    assert all(users.count(line) == 1 for line in r1)
    return [new for line in users for new in r1.get(line, [line])]


def test_the_win_is_the_users_but_for_the_comments():
    """Line by line: the commented lines compare by key and value (the user's file aligns its values
    and comments in Portuguese), lines of blanks are empty lines, the rest is the same text."""
    ours = lines(text_of(plan(), "win"))
    users = users_win()
    assert len(ours) == len(users)
    for number, (mine, theirs) in enumerate(zip(ours, users, strict=True), 1):
        if theirs.startswith(COMMENTED):
            (key, mine_value), (their_key, their_value) = _value(mine), _value(theirs)
            assert key == their_key, number
            if key == "boltz_2d_dir":
                assert mine_value == their_value, number
            else:
                assert float(mine_value) == float(their_value), number
            assert "!" not in mine, number  # a typed value has no rule to tell
        elif not theirs.strip():
            assert mine == "", number  # the user's "    " lines come out empty
        else:
            assert mine == theirs, number


def _cell(rows: list[str]) -> np.ndarray:
    return np.array([[float(v) for v in row.split()] for row in rows])


def _atoms(rows: list[str]) -> tuple[list[str], np.ndarray]:
    found = [_numbers(row) for row in rows]
    return [label for label, __ in found], np.array([values for __, values in found])


def test_the_cell_and_the_atoms_are_in_angstrom():
    ours, users = text_of(plan(), "win"), (ILITE / "ilite.win").read_text()
    for name in ("unit_cell_cart", "atoms_cart"):
        assert lines(ours)[lines(ours).index(f"begin {name}") + 1] == "Ang"
    assert np.allclose(
        _cell(_block(ours, "unit_cell_cart")),
        _cell(_block(users, "unit_cell_cart")),
        rtol=0,
        atol=1e-9,
    )
    (labels, mine), (their_labels, theirs) = (
        _atoms(_block(ours, "atoms_cart")),
        _atoms(_block(users, "atoms_cart")),
    )
    assert labels == their_labels and len(labels) == 81
    assert np.allclose(mine, theirs, rtol=0, atol=1e-9)


def test_a_cell_in_other_units_is_written_in_angstrom():
    """``CELL_PARAMETERS bohr`` and ``ATOMIC_POSITIONS crystal`` give the same .win blocks."""
    scf = ilite()
    crystal = scf.crystal
    editor = InputEditor.from_text(scf.text)
    bohr = [" ".join(f"{v / 0.529177210903:.12f}" for v in row) for row in crystal.cell]
    editor.replace_card("CELL_PARAMETERS", "bohr", bohr)
    labels = [line.split()[0] for line in editor.card("ATOMIC_POSITIONS").lines]
    crystal_rows = [
        f"{label} " + " ".join(f"{v:.14f}" for v in frac)
        for label, frac in zip(labels, crystal.frac, strict=True)
    ]
    editor.replace_card("ATOMIC_POSITIONS", "crystal", crystal_rows)
    other = text_of(plan(from_text(editor.text())), "win")
    ours = text_of(plan(), "win")
    cell = _block(other, "unit_cell_cart"), _block(ours, "unit_cell_cart")
    assert np.allclose(_cell(cell[0]), _cell(cell[1]), rtol=0, atol=1e-9)
    atoms = _atoms(_block(other, "atoms_cart")), _atoms(_block(ours, "atoms_cart"))
    assert atoms[0][0] == atoms[1][0]
    assert np.allclose(atoms[0][1], atoms[1][1], rtol=0, atol=1e-9)


def test_num_bands_is_the_nbnd_of_the_nscf():
    win = text_of(plan(nbnd=300), "win")
    assert "num_bands         = 300" in lines(win)
    assert InputEditor.from_text(text_of(plan(nbnd=300), "nscf")).get("system", "nbnd") == "300"


@pytest.mark.parametrize(
    ("num_wann", "problem"),
    [(265, "num_wann não pode passar de num_bands (264)"), (0, "num_wann deve ser ao menos 1")],
)
def test_num_wann_fits_the_bands(num_wann, problem):
    result = plan(num_wann=num_wann)
    assert result.problems["num_wann"] == problem and not result.ok
    assert plan(num_wann=264).ok


def test_the_slab_is_2d_along_z_and_the_bulk_is_not():
    slab = ilite()
    found = periodicity(slab.crystal)
    assert (found.vacuum_axes, found.direction) == ((2,), "z") and found.tilt < 1
    fields = {f.id: f.default for f in TYPE.input_fields(slab)}
    assert (fields["boltz_2d_dir"], fields["boltz_kmesh"]) == ("z", "60 60 1")
    bulk = read_scf(BULK)
    fields = {f.id: f.default for f in TYPE.input_fields(bulk)}
    assert (fields["boltz_2d_dir"], fields["boltz_kmesh"]) == ("no", "60 60 60")
    assert TYPE.check_scf(bulk) is None
    win = lines(text_of(TYPE.plan(bulk, {"num_wann": 10, "kpath": PATH}, JOBS), "win"))
    assert (
        "boltz_2d_dir                 = no" in win
        and "kmesh                        = 60 60 60" in win
    )


def test_a_slab_whose_plane_is_not_cartesian_is_said():
    """The slab turned 30° about x: its periodic plane's normal is no Cartesian axis any more."""
    scf = ilite()
    angle = np.radians(30)
    turn = np.array(
        [[1, 0, 0], [0, np.cos(angle), np.sin(angle)], [0, -np.sin(angle), np.cos(angle)]]
    )
    editor = InputEditor.from_text(scf.text)
    editor.replace_card(
        "CELL_PARAMETERS",
        "angstrom",
        [" ".join(f"{v:.10f}" for v in row) for row in scf.crystal.cell @ turn],
    )
    labels = [line.split()[0] for line in editor.card("ATOMIC_POSITIONS").lines]
    editor.replace_card(
        "ATOMIC_POSITIONS",
        "crystal",
        [
            f"{a} " + " ".join(f"{v:.12f}" for v in f)
            for a, f in zip(labels, scf.crystal.frac, strict=True)
        ],
    )
    result = plan(from_text(editor.text()))
    assert "o BoltzWann inverte o bloco 2×2 errado" in result.advice["boltz_2d_dir"]
    assert "boltz_2d_dir" not in plan().advice


def test_the_boltzwann_kmesh_takes_one_or_three_numbers():
    assert "kmesh                        = 40" in lines(
        text_of(plan(boltz_kmesh=" 40 ", mode="avancado"), "win")
    )
    for bad in ("60 60", "60 0 1", "a b c"):
        result = plan(boltz_kmesh=bad, mode="avancado")
        assert "boltz_kmesh" in result.problems and not result.ok, bad


def test_the_kpoint_path_rows():
    assert path_rows(PATH) == [
        "G   0.0  0.0  0.0    Z   0.0  0.5  0.0",
        "Z   0.0  0.5  0.0    C2 -0.5  0.5  0.0",
        "C2 -0.5  0.5  0.0    Y2 -0.5  0.0  0.0",
        "Y2 -0.5  0.0  0.0    G   0.0  0.0  0.0",
    ]
    jump = KPath(PATH.points, breaks=frozenset({1}))  # Z|C2: no segment between them
    assert [row.split()[0] + row.split()[4] for row in path_rows(jump)] == ["GZ", "C2Y2", "Y2G"]
    third = KPath((KPoint("Gamma", (0, 0, 0)), KPoint("", (1 / 3, 1 / 3, 0))))
    assert path_rows(third) == ["Gamma  0.0  0.0  0.0    K2 0.33333333 0.33333333  0.0"]


def test_an_unlabelled_point_is_said():
    path = KPath((KPoint("G", (0, 0, 0)), KPoint("", (0, 0.5, 0))))
    result = plan(kpath=path)
    assert result.advice["kpath"] == (
        "Ponto 2 do caminho sem rótulo: o kpoint_path do .win o chama de K2"
    )
    assert result.ok


def test_the_rules_of_the_computed_energies_are_comments():
    typed = {key: None for key in COMMENTED[1:]}
    win = lines(text_of(plan(**typed), "win"))
    assert "boltz_mu_min                 = -2.033   ! E_F - 1.500 eV" in win
    assert "boltz_mu_max                 = 0.467   ! E_F + 1.000 eV" in win
    assert "dis_win_max       = 5.243  ! froz_max + 4.000 eV / froz_min - 5.000 eV" in win
    assert "dis_froz_max      = 1.243  ! mu_max + 10 kT(900 K) / mu_min - 10 kT(900 K)" in win
    assert "dis_win_min       = -7.809" in win and "dis_froz_min      = -2.809" in win
    mixed = lines(text_of(plan(**{**typed, "dis_win_min": -9.0}), "win"))
    assert "dis_win_max       = 5.243  ! froz_max + 4.000 eV" in mixed


@pytest.mark.parametrize("projections", [RANDOM, SCDM])
def test_the_generated_files_are_known_by_content(tmp_path, projections):
    """Spec 107: what this type writes is read back as pw2wannier90's input and a Wannier90 input, with
    either projections (spec 126)."""
    created = create_folder(
        tmp_path, TYPE, "ilite", plan(**{**SCDM_TYPED, "projections": projections})
    )
    folder = created.folder
    assert folder.name == "Wannier90_ilite"
    cache = SniffCache()
    assert cache.sniff(folder / "ilite.pw2wan.in").kind is FileKind.PW2WAN_IN
    assert cache.sniff(folder / "ilite.win").kind is FileKind.W90_WIN
    assert [r.kind for r in detect_folder(folder)] == ["wannier90"]


# -- R6: the .qsub ---------------------------------------------------------------------------------
def test_the_script_runs_the_users_steps_in_order():
    script = expanded(plan().files[0].text)
    runs = re.findall(r"^\$\{MPICOMMAND\} (.+)$", script, re.MULTILINE)
    assert runs == [
        '${QE_COMMAND} -i "scf_ilite.in" > "scf_ilite.out"',
        '${QE_COMMAND} -i "nscf_ilite.in" > "nscf_ilite.out"',
        '${W90_COMMAND} -pp "ilite.win"',
        '${PW2WAN_COMMAND} -i "ilite.pw2wan.in" > "ilite.pw2wan.out"',
        '${W90_COMMAND} "ilite.win"',
        '${POSTW90_COMMAND} "ilite.win"',
    ]
    for program in ("wannier90.x", "pw2wannier90.x", "postw90.x"):
        assert f'="/opt/espresso-7.1/bin/{program}"\n' in script


def test_every_step_is_checked_by_its_own_message():
    script = expanded(plan().files[0].text)
    checks = re.findall(r"^(check_\w+ \$\? .+)$", script, re.MULTILINE)
    assert checks == [
        'check_step $? "scf_ilite.out"',
        'check_step $? "nscf_ilite.out"',
        'check_w90 $? "ilite.wout" ".nnkp written"',
        'check_step $? "ilite.pw2wan.out"',
        'check_w90 $? "ilite.wout" "All done: wannier90 exiting"',
        'check_w90 $? "ilite.wpout" "All done: postw90 exiting"',
    ]
    assert script.count("check_w90() {") == 1 and "<seed>.werr" in script
    function = script[
        script.index("check_w90() {") : script.index("\n}\n", script.index("check_w90"))
    ]
    assert 'grep -qF "$3" "$2"' in function and 'sendMail "Job failed: $2"' in function
    assert "exit 1" in function


def test_the_wannier90_messages_are_the_programs():
    """The texts ``check_w90`` looks for are what the user's outputs end with (Wannier90 3.1.0)."""
    assert "All done: wannier90 exiting" in (ILITE / "ilite.wout").read_text()
    assert "All done: postw90 exiting" in (ILITE / "ilite.wpout").read_text()


def test_the_scf_without_its_output_still_plans():
    scf = dataclasses.replace(ilite(), scf_fermi=None, scf_bands=None)
    result = TYPE.plan(scf, EXAMPLE, JOBS)
    assert result.ok, result.errors


# -- spec 126: the initial projections -------------------------------------------------------------
def test_the_random_projections_are_the_default():
    result = plan()
    field = {f.id: f for f in TYPE.fields(ilite(), JOBS)}["projections"]
    assert (field.default, field.choices, field.standard) == (RANDOM, (RANDOM, SCDM, PDOS), True)
    assert field.label == "Projeções iniciais" and field.radio  # spec 142 R1: three radio buttons
    win = text_of(result, "win")
    assert "\nbegin projections\nrandom\nend projections\n" in win and "auto_projections" not in win
    assert "scdm" not in text_of(result, "pw2wan")
    hidden = plan(scdm_mu=-9.0, scdm_sigma=0.0)  # without SCDM the two fields take their defaults
    assert hidden.ok and text_of(hidden, "pw2wan") == text_of(result, "pw2wan")


def test_the_scdm_fields_show_only_with_scdm():
    fields = TYPE.fields(ilite(), JOBS)
    shown = {f.id for f in shown_fields(fields, "padrao", {})}
    assert "projections" in shown and not {"scdm_mu", "scdm_sigma"} & shown
    shown = {f.id for f in shown_fields(fields, "padrao", {"projections": SCDM})}
    assert {"projections", "scdm_mu", "scdm_sigma"} <= shown


def test_scdm_writes_auto_projections_and_its_four_keys():
    result = plan(**SCDM_TYPED)
    assert result.ok, result.errors
    random = lines(text_of(plan(), "win"))
    start = random.index("begin projections")
    assert random[start : start + 3] == ["begin projections", "random", "end projections"]
    expected = [*random[:start], "auto_projections = true", *random[start + 3 :]]
    assert lines(text_of(result, "win")) == expected
    pw2wan = lines(text_of(result, "pw2wan"))
    unk = pw2wan.index("   write_unk = .false.")
    assert pw2wan[unk + 1 : unk + 5] == [
        "   scdm_proj = .true.",
        "   scdm_entanglement = 'erfc'",
        "   scdm_mu = -9.000",
        "   scdm_sigma = 4.183",
    ]
    assert pw2wan[: unk + 1] + pw2wan[unk + 5 :] == lines(text_of(plan(), "pw2wan"))
    assert "scdm_mu" not in result.auto and "scdm_sigma" not in result.auto


def test_without_a_pdos_folder_scdm_asks_for_mu_and_sigma():
    result = plan(projections=SCDM)
    assert result.problems["scdm_mu"] == "Preencha μ do SCDM (scdm_mu, eV)"
    assert result.problems["scdm_sigma"] == "Preencha σ do SCDM (scdm_sigma, eV)"
    assert not result.ok and "scdm_mu" not in result.advice  # the rule's note needs the folder
    assert plan(**SCDM_TYPED).ok


@pytest.mark.parametrize("sigma", [0.0, -1.0])
def test_a_sigma_not_above_zero_blocks(sigma):
    """pw2wannier90.x stops on it: "Sigma in the SCDM method must be positive"."""
    result = plan(**{**SCDM_TYPED, "scdm_sigma": sigma})
    assert result.problems["scdm_sigma"] == "σ do SCDM precisa ser maior que zero"
    assert not result.ok
