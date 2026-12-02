"""Spec 109: "Criar cálculo" of the elastic constants with thermo_pw. The golden is the fixture
``qe71_ilite_thermo``: the user's ``thermo_control``, the SCF and the ``scf.in`` converted from it
that ran in thermo_pw."""

import pytest
from PyQt6 import sip
from PyQt6.QtWidgets import QLabel

from qe_studio.core.calc_create.kpath import KMesh
from qe_studio.core.calc_create.scf_info import read_scf
from qe_studio.core.calc_create.surface.report import REPORT_KEY
from qe_studio.core.calc_create.types import by_id, shown_fields
from qe_studio.core.calc_create.writer import create_folder
from qe_studio.core.detection import detect_folder
from qe_studio.core.qe.input_edit import RESTART_COMMENT, InputEditor
from qe_studio.core.qe.input_semantics import check_input
from qe_studio.ui.dialogs.calc_create import CalcCreateDialog
from qe_studio.ui.dialogs.calc_create import dialog as dialog_module
from qe_studio.ui.theme.manager import ThemeManager

from calc_dialog_helpers import to_files
from calc_helpers import JOBS, SI_SCF, expanded, from_text
from conftest import FIXTURES

ILITE = FIXTURES / "qe71_ilite_thermo"
BASE = (ILITE / "scf-base.in").read_text(encoding="utf-8")
GOLDEN = (ILITE / "scf.in").read_text(encoding="utf-8")
SLOWER = "O thermo_pw roda com ibrav = 0, mais devagar"
FORCES_NOTE = "O thermo_pw relaxa os íons em cada deformação"


def ilite():
    return read_scf(ILITE / "scf-base.in")


def plan(scf=None, mode="avancado", **values):
    return by_id("thermo_pw").plan(scf or ilite(), values, JOBS, mode)


def text_of(result, key="thermo") -> str:
    planned = result.by_key(key)
    assert planned is not None, key
    return planned.text


def editor_of(result) -> InputEditor:
    return InputEditor.from_text(text_of(result))


def value(result, namelist: str, key: str) -> str | None:
    return editor_of(result).get(namelist, key)


def card(text: str, name: str) -> list[str]:
    found = InputEditor.from_text(text).card(name)
    assert found is not None, name
    return [line.rstrip() for line in found.lines if line.strip()]


def facts(result) -> dict[str, str]:
    """``geracao.md`` as ``{label: value}``."""
    lines = text_of(result, REPORT_KEY).splitlines()
    pairs = (line.removeprefix("- **").split("**: ", 1) for line in lines if line.startswith("- "))
    return dict(pairs)


def noted(result, part: str) -> list[str]:
    return [note for note in result.notes if part in note]


# -- R1: the type and its files --------------------------------------------------------------------
def test_the_files_in_tab_order():
    result = plan()
    assert result.ok, result.errors
    assert [f.name for f in result.files] == [
        "thermo_pw.qsub",
        "thermo_ilite.in",
        "thermo_control",
        "geracao.md",
    ]
    assert [f.kind for f in result.files] == ["qsub", "pw_input", "qe_input", "report"]
    assert result.by_key("thermo").tab_label == "thermo_pw (thermo_ilite.in)"
    assert result.by_key("thermo_control").tab_label == "thermo_control"


def test_thermo_control_is_the_users_file():
    assert text_of(plan(), "thermo_control") == (ILITE / "thermo_control").read_text()


def test_the_script_runs_thermo_pw_in_a_tmp_folder_and_checks_it():
    script = text_of(plan(), "script")
    assert 'QE_COMMAND="/opt/espresso-7.1/bin/thermo_pw.x -nk $NK"\n' in script
    assert "pw.x -nk" not in script.replace("thermo_pw.x -nk", "")
    run = expanded(script)
    step = '${MPICOMMAND} ${QE_COMMAND} -i "thermo_ilite.in" > "thermo_ilite.out"\n'
    assert run.index("mkdir -p ./tmp\n") < run.index(step)
    assert step + 'check_step $? "thermo_ilite.out"\n' in run


def test_thermo_control_has_no_name_field():
    ids = [f.id for f in by_id("thermo_pw").fields(ilite(), JOBS)]
    assert "name:thermo" in ids and "name:thermo_control" not in ids
    assert plan(**{"name:thermo": "scf.in"}).by_key("thermo").name == "scf.in"
    repeated = plan(**{"name:thermo": "thermo_control"})
    assert "name:thermo" in repeated.problems  # it does not end in .in either


def test_the_folder_is_detected_as_thermo_pw(tmp_path):
    calc = by_id("thermo_pw")
    created = create_folder(tmp_path, calc, "ilita", plan(more_steps=True))
    assert created.folder.name == "Thermo_ilita"
    assert [r.kind for r in detect_folder(created.folder)] == ["thermo_pw"]


# -- R2: the converted SCF -------------------------------------------------------------------------
def test_the_ilite_scf_is_converted_as_the_file_that_ran():
    result = plan()
    text = text_of(result)
    assert value(result, "system", "ibrav") == "-13"
    assert value(result, "system", "nat") == "19"
    assert value(result, "system", "nbnd") == "65"
    assert value(result, "control", "outdir") == "./tmp/"
    for name in ("ATOMIC_POSITIONS", "K_POINTS"):
        assert card(text, name) == card(GOLDEN, name)
    assert InputEditor.from_text(text).card("CELL_PARAMETERS") is None
    assert noted(result, "thermo_ilite.in: ibrav = 0 convertido para ibrav = -13")
    assert noted(result, "thermo_ilite.in: nbnd 130 → 65")
    assert not noted(result, SLOWER)
    report = facts(result)
    assert report["Rede (ibrav)"].startswith("-13:")
    assert report["what"] == "'scf_elastic_constants'"
    assert report["calculation"] == "'scf'"
    assert report["nstep"] == "20 (padrão do thermo_pw)"


def test_the_standard_mode_converts():
    assert value(plan(mode="padrao", convert_ibrav=False), "system", "ibrav") == "-13"


def test_an_scf_that_has_an_ibrav_is_used_as_it_is():
    scf = read_scf(SI_SCF)
    assert scf.ibrav
    ids = [f.id for f in by_id("thermo_pw").fields(scf, JOBS)]
    assert "convert_ibrav" not in ids and "symprec" not in ids and "kmesh" in ids
    result = plan(scf)
    assert result.ok, result.errors
    expected = scf.value("control", "outdir")
    assert text_of(result) == scf.text.replace(f"'{expected}'", "'./tmp/'")
    assert f"O SCF já usa ibrav = {scf.ibrav}: sem conversão" in result.notes
    assert facts(result)["Conversão de ibrav"] == f"Sem conversão (ibrav = {scf.ibrav})"
    assert "kmesh" not in result.auto


def test_a_conversion_that_fails_does_not_block():
    text = BASE.rstrip("\n") + "\nCONSTRAINTS\n1\n'distance' 1 2\n"
    result = plan(from_text(text))
    assert result.ok, result.errors
    assert value(result, "system", "ibrav") == "0" and value(result, "system", "nat") == "38"
    (note,) = noted(result, SLOWER)
    assert note.startswith("Não foi possível converter para ibrav ≠ 0: cartão CONSTRAINTS")
    assert result.advice["convert_ibrav"] == note
    assert facts(result)["Conversão de ibrav"] == note
    assert result.auto["kmesh"] == KMesh((10, 5, 5))  # the SCF's: what the input keeps


@pytest.mark.parametrize("symprec", [-1.0, 0.0, 0.2, 1.5, 2.0, float("nan"), "-1", "2"])
def test_a_tolerance_spglib_cannot_take_is_a_note(symprec):
    """spglib 2.8 kills the process with some of these (spec 109): they never reach it."""
    result = plan(symprec=symprec)
    assert result.ok, result.errors
    assert value(result, "system", "ibrav") == "0"
    (note,) = noted(result, SLOWER)
    assert "deve ser maior que 0 e no máximo 0.1 Å" in note


def test_a_tolerance_is_read_with_a_comma():
    assert value(plan(symprec="1,0d-3"), "system", "ibrav") == "-13"


def test_the_conversion_can_be_turned_off():
    result = plan(convert_ibrav=False, symprec="abc")  # the tolerance is hidden: its default
    assert result.ok, result.errors
    assert value(result, "system", "ibrav") == "0"
    assert text_of(result) == BASE  # its outdir is already the unit's
    assert SLOWER in result.notes
    assert facts(result)["Conversão de ibrav"] == "Sem conversão (desligada): ibrav = 0"


@pytest.mark.parametrize("convert", [True, False])
def test_the_mesh_typed_goes_into_the_input(convert):
    result = plan(convert_ibrav=convert, kmesh="6 6 4")
    assert result.ok, result.errors
    assert card(text_of(result), "K_POINTS") == ["6 6 4 0 0 0"]
    assert "kmesh" not in result.auto


def test_an_empty_mesh_is_the_one_of_the_input():
    assert plan().auto["kmesh"] == KMesh((10, 10, 5))
    assert plan(convert_ibrav=False).auto["kmesh"] == KMesh((10, 5, 5))


def test_a_mesh_with_a_zero_blocks():
    result = plan(kmesh=KMesh((0, 4, 4)))
    assert not result.ok and any("n1, n2, n3" in error for error in result.errors)


# -- R3: the nstep box -----------------------------------------------------------------------------
def test_unchecked_the_input_stays_an_scf():
    result = plan(nstep=300)  # hidden: it counts for nothing
    editor = editor_of(result)
    assert editor.get("control", "calculation") == "scf"
    assert editor.get("control", "nstep") is None and not editor.has_namelist("ions")
    assert RESTART_COMMENT not in text_of(result)


def test_checked_it_is_a_relax_with_its_ions():
    result = plan(more_steps=True, nstep=120)
    editor = editor_of(result)
    assert editor.get("control", "calculation") == "relax"
    assert editor.get("control", "nstep") == "120"
    assert editor.get("ions", "ion_dynamics") == "bfgs"
    assert f"! {RESTART_COMMENT}" in text_of(result)
    assert editor.get("control", "restart_mode") is None
    assert [i for i in check_input(text_of(result)).issues if i.severity == "error"] == []
    assert "nstep" not in result.advice
    assert facts(result)["calculation"] == "'relax'" and facts(result)["nstep"] == "120"


@pytest.mark.parametrize(("written", "default"), [(None, 100), (15, 100), (20, 100), (60, 60)])
def test_the_default_nstep(written, default):
    text = BASE if written is None else BASE.replace("&CONTROL\n", f"&CONTROL\n nstep={written}\n")
    fields = {f.id: f for f in by_id("thermo_pw").fields(from_text(text), JOBS)}
    assert fields["nstep"].default == default
    assert not fields["more_steps"].default


def test_nstep_below_one_blocks():
    result = plan(more_steps=True, nstep=0)
    assert not result.ok
    assert result.problems["nstep"] == "nstep deve ser ao menos 1"


@pytest.mark.parametrize(
    ("nstep", "advice"),
    [
        (1, "a caixa não muda nada"),
        (20, "a caixa não muda nada"),
        (2, "menos passos que o padrão"),
        (19, "menos passos que o padrão"),
        (21, ""),
    ],
)
def test_the_advice_of_a_short_nstep(nstep, advice):
    """thermo_pw replaces only a ``nstep`` of 1 by its 20: from 2 to 19 the box shortens."""
    result = plan(more_steps=True, nstep=nstep)
    assert result.ok, result.errors
    if advice:
        assert advice in result.advice["nstep"]
        assert result.advice["nstep"] in result.notes
    else:
        assert "nstep" not in result.advice


def test_nstep_shows_only_with_the_box():
    fields = by_id("thermo_pw").fields(ilite(), JOBS)
    ids = lambda values: [f.id for f in shown_fields(fields, "padrao", values)]  # noqa: E731
    assert ids({}) == ["more_steps"]
    assert ids({"more_steps": True}) == ["more_steps", "nstep"]


# -- R4: the force threshold -----------------------------------------------------------------------
def test_pw_xs_force_threshold_is_advised():
    result = plan()
    assert FORCES_NOTE in result.advice["forc_conv_thr"]
    assert value(result, "control", "forc_conv_thr") == "1.0D-3"  # as the SCF wrote it


def test_a_smaller_force_threshold_is_written_and_not_advised():
    result = plan(forc_conv_thr="1.0D-4")
    assert "forc_conv_thr" not in result.advice and not noted(result, FORCES_NOTE)
    assert value(result, "control", "forc_conv_thr") == "1.0d-4"


def test_an_scf_without_the_force_threshold_keeps_none():
    scf = from_text(BASE.replace("  forc_conv_thr = 1.0D-3\n", ""))
    result = plan(scf)
    assert value(result, "control", "forc_conv_thr") is None
    assert FORCES_NOTE in result.advice["forc_conv_thr"]  # pw.x's 1.0D-3 holds
    assert value(plan(scf, forc_conv_thr="5e-5"), "control", "forc_conv_thr") == "5.0d-5"


def test_the_other_keys_stay_as_the_scf_has_them():
    editor = editor_of(plan(more_steps=True, forc_conv_thr="1.0D-4"))
    assert editor.get("control", "tstress") is None and editor.get("control", "tprnfor") is None
    assert editor.get("control", "etot_conv_thr") == "1.0D-4"
    assert editor.get("electrons", "conv_thr") == "1.0d-12"


# -- the window ------------------------------------------------------------------------------------
@pytest.fixture
def tabs(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(dialog_module, "ask_discard", lambda parent: True)
    place = tmp_path / "proj"
    place.mkdir()
    dialog = CalcCreateDialog(ThemeManager("dark"), place, place, JOBS)
    dialog.set_mode("avancado")
    dialog.show()
    yield to_files(qtbot, dialog, "thermo_pw", scf=ILITE / "scf-base.in", suffix="ilita")
    if not sip.isdeleted(dialog):
        dialog.close()


def mesh_of(editor) -> tuple[int, ...]:
    return tuple(count.value() for count in editor.counts)


def test_the_window_shows_nstep_when_the_box_is_checked(tabs):
    box, nstep = tabs.widget_of("more_steps"), tabs.widget_of("nstep")
    form = tabs.form_of("nstep")
    assert not form.shown("nstep")
    cell = form.rows["more_steps"][-1]  # the box and the line under it
    assert box.parent() is cell and cell.isVisibleTo(form)
    assert [label.text() for label in cell.findChildren(QLabel)] == [
        "Sem marcar, o thermo_pw usa nstep = 20 em cada relaxação"
    ]
    assert box.accessibleName() == "Aumentar nstep (relax)"
    box.click()
    assert form.shown("nstep") and nstep.text() == "100"
    assert "calculation = 'relax'" in tabs.previews["thermo"].toPlainText()
    nstep.setText("12")
    nstep.textEdited.emit("12")
    assert "menos passos" in form.advice("nstep")


def test_the_window_fills_the_mesh_until_one_is_typed(tabs):
    editor = tabs.widget_of("kmesh")
    assert mesh_of(editor) == (10, 10, 5)
    assert tabs.values()["kmesh"] is None  # what the plan shows is not a value
    editor.counts[0].setValue(6)
    assert tabs.values()["kmesh"] == KMesh((6, 10, 5))
    assert "6 10 5 0 0 0" in tabs.previews["thermo"].toPlainText()
    for count in editor.counts:
        count.setValue(0)
    assert tabs.values()["kmesh"] is None
    assert mesh_of(editor) == (10, 10, 5)


def test_the_window_shows_the_mesh_of_an_unconverted_input(tabs):
    box = tabs.widget_of("convert_ibrav")
    box.click()
    assert not tabs.form_of("symprec").shown("symprec")
    assert mesh_of(tabs.widget_of("kmesh")) == (10, 5, 5)
    assert "ibrav = 0" in tabs.previews["thermo"].toPlainText()
    box.click()
    assert mesh_of(tabs.widget_of("kmesh")) == (10, 10, 5)
