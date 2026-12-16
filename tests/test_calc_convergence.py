"""Spec 147 R1 to R4: "Teste de convergência", its fields and the two files of its folder."""

import pytest

from qe_studio.core.calc_create.naming import inherited_suffix
from qe_studio.core.calc_create.overrides import apply_overrides
from qe_studio.core.calc_create.scf_info import read_other_scf
from qe_studio.core.calc_create.series import EcutSeries
from qe_studio.core.calc_create.types import by_id, shown_fields
from qe_studio.core.calc_create.types.convergence_fields import (
    ECUTWFC,
    FACTOR,
    KMESHES,
    KPOINTS,
    MANUAL,
    NC,
    PAW,
    SERIES,
    US,
    VARY,
)
from qe_studio.core.calc_create.writer import create_folder, preview_names
from qe_studio.core.config import JobsConfig
from qe_studio.core.qe.input_edit import InputEditor

from calc_helpers import AL_SCF, JOBS, al, from_text

TYPE = by_id("convergence")
AL_TEXT = AL_SCF.read_text()
MESHES = "2 1 1 0 0 0\n3 2 1 0 0 0"


def plan(scf=None, mode="padrao", **values):
    return TYPE.plan(scf or al(), values, JOBS, mode)


def kpoints(text: str = MESHES, scf=None, mode="padrao", **values):
    return plan(scf, mode, **{VARY: KPOINTS, KMESHES: text}, **values)


def system(result, key):
    return InputEditor.from_text(result.files[1].text).get("system", key)


# -- R1 --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("mode", ["padrao", "avancado"])
def test_only_the_fields_of_the_choice_show(mode):
    fields = TYPE.fields(al(), JOBS)
    assert fields[0].id == VARY and fields[0].default == ECUTWFC and fields[0].radio

    def shown(**values):
        found = [f.id for f in shown_fields(fields, mode, values)]
        return [field_id for field_id in found if field_id not in ("job_name", "np", "nk")]

    names = ["name:scf"] if mode == "avancado" else []
    cutoff = [VARY, "ecut_start", "ecut_stop", "ecut_step", "pseudo"]
    assert shown() == [*cutoff, FACTOR, SERIES, *names]
    assert shown(pseudo=PAW) == [*cutoff, SERIES, *names]
    assert shown(**{VARY: KPOINTS}) == [VARY, KMESHES, *names]


def test_the_folder_is_named_by_what_varies(tmp_path):
    for result, name in ((plan(), "Conv_ecutwfc"), (kpoints(), "Conv_kpoints")):
        assert result.folder_prefix == name
        asked = preview_names(tmp_path, TYPE, "Al", True, "", "", result.folder_prefix)
        assert asked == (f"0_{name}_Al", f"0_{name}_Al")
        assert inherited_suffix(tmp_path / f"3_{name}_Al" / "scf_al.in") == "Al"


# -- R2 --------------------------------------------------------------------------------------------
def test_the_factor_starts_as_the_scf_has_it():
    def factor(text):
        return {f.id: f.default for f in TYPE.fields(from_text(text), JOBS)}[FACTOR]

    assert factor(AL_TEXT.replace("ecutwfc = 100", "ecutwfc = 80").replace("143", "640")) == 8
    assert factor(AL_TEXT.replace("    ecutrho = 143,\n", "")) == 4
    assert factor(AL_TEXT.replace("143", "450")) == 4.5
    assert {f.id: f.default for f in TYPE.fields(al(), JOBS)}["pseudo"] == MANUAL


@pytest.mark.parametrize("pseudo, rho", [(NC, "160"), (PAW, "160"), (US, "320"), (MANUAL, "240")])
def test_the_pseudopotential_is_a_shortcut_of_the_factor(pseudo, rho):
    result = plan(pseudo=pseudo, ecut_factor="6")
    assert result.ok and (system(result, "ecutwfc"), system(result, "ecutrho")) == ("40", rho)


def test_the_window_says_what_will_run():
    assert plan(ecut_factor=8).auto[SERIES] == "10 cálculos: 40, 50, 60, …, 130 Ry"
    assert plan(ecut_stop="45", ecut_step="2,5").auto[SERIES] == "3 cálculos: 40, 42.5, 45 Ry"


@pytest.mark.parametrize(
    "values, marked",
    [
        ({"ecut_start": "0"}, "ecut_start"),
        ({"ecut_stop": "-1"}, "ecut_stop"),
        ({"ecut_step": "0"}, "ecut_step"),
        ({"ecut_start": "x"}, "ecut_start"),
        ({"ecut_start": "140"}, "ecut_stop"),
        ({"ecut_start": "130"}, "ecut_step"),
        ({"ecut_step": "200"}, "ecut_step"),
        ({"ecut_factor": "1"}, FACTOR),
        ({"ecut_factor": "0.5"}, FACTOR),
    ],
)
def test_a_wrong_number_blocks_on_its_field(values, marked):
    result = plan(**{"ecut_factor": "8", **values})
    assert not result.ok and list(result.problems) == [marked]
    assert len(result.errors) == 1 and len(result.files) == 2  # the preview is still there
    assert SERIES not in result.auto or marked == FACTOR
    assert not kpoints(**values).problems  # hidden with the other choice


def test_a_low_factor_only_warns():
    result = plan(ecut_factor="3")
    assert result.ok and "INPUT_PW" in result.advice[FACTOR]
    assert FACTOR not in plan(ecut_factor="4").advice
    assert FACTOR not in plan(pseudo=NC).advice


def test_a_fixed_fft_grid_is_warned_about():
    scf = from_text(AL_TEXT.replace("    nat=  1,", "    nat=  1, nr1=32, nr2=32, nr3=32,"))
    assert any(note.startswith("nr1, nr2, nr3 no SCF") for note in plan(scf).notes)
    assert not any("nr1" in note for note in kpoints(scf=scf).notes)


# -- R3 --------------------------------------------------------------------------------------------
def test_a_wrong_line_blocks_on_the_field():
    result = kpoints("2 2 1\n\n4 4")
    assert result.problems[KMESHES].startswith("Linha 3: use n1 n2 n3") and not result.ok
    assert "duas malhas" in kpoints("").problems[KMESHES]
    assert "duas malhas" in kpoints("", from_text(AL_TEXT.split("K_POINTS")[0])).errors[0]


def test_the_mesh_test_keeps_the_cutoffs():
    result = kpoints()
    assert result.ok and KMESHES not in result.problems
    assert (system(result, "ecutwfc"), system(result, "ecutrho")) == ("100", "143")


def test_the_pools_follow_the_smallest_mesh():
    """Not the SCF's (47 points give 16) nor the first of the list."""
    few = kpoints("10 10 10\n1 1 1")
    assert few.auto["nk"] == 1 and "\nNK=1\n" in few.files[0].text
    assert kpoints("10 10 10\n2 2 2").auto["nk"] == 4
    assert kpoints("10 10 10\n12 12 12").auto["nk"] == 16
    assert kpoints("999 999 999\n998 998 998").auto["nk"] == 16  # never counted by spglib
    typed = kpoints("10 10 10\n1 1 1", mode="avancado", nk="8")
    assert "\nNK=8\n" in typed.files[0].text


# -- R4 --------------------------------------------------------------------------------------------
def unit(text: str) -> str:
    return text.replace("outdir='./tmp' ", "outdir='./tmp/' ")


def test_the_base_is_the_scf_with_the_first_value():
    expected = unit(AL_TEXT).replace("ecutwfc = 100", "ecutwfc = 40").replace("143", "320")
    assert plan(ecut_factor=8).files[1].text == expected
    assert kpoints().files[1].text == unit(AL_TEXT).replace("10 10 10 0 0 0", "2 1 1 0 0 0")


def test_the_folder_has_one_input_that_is_an_scf(tmp_path):
    for result in (plan(ecut_factor=8), kpoints()):
        created = create_folder(tmp_path, TYPE, "Al", result)
        assert created.folder.name == f"{result.folder_prefix}_Al"
        names = sorted(path.name for path in created.folder.iterdir())
        assert names == ["convergence.qsub", "scf_al.in"]
        assert read_other_scf(created.folder / "scf_al.in").prefix == "al"


def test_a_base_without_ecutrho_gets_it():
    scf = from_text(AL_TEXT.replace("    ecutrho = 143,\n", ""))
    assert system(plan(scf), "ecutrho") == "160"
    assert system(kpoints(scf=scf), "ecutrho") is None


@pytest.mark.parametrize(
    "card, note", [("K_POINTS gamma\n", "K_POINTS gamma do SCF"), ("", "não tem")]
)
def test_another_kind_of_k_points_is_replaced_with_a_note(card, note):
    scf = from_text(AL_TEXT.split("K_POINTS")[0] + card)
    result = kpoints(scf=scf)
    assert result.ok and any(note in text for text in result.notes)
    found = InputEditor.from_text(result.files[1].text).card("K_POINTS")
    assert (found.option, found.lines) == ("automatic", ("2 1 1 0 0 0",))
    assert not any("K_POINTS automatic" in text for text in kpoints().notes)


def test_nothing_starts_from_the_previous_scf():
    text = AL_TEXT.replace("prefix='al',", "prefix='al', restart_mode='restart',").replace(
        "conv_thr =", "startingpot='file', startingwfc = 'file'\n    conv_thr ="
    )
    for result in (plan(from_text(text)), kpoints(scf=from_text(text))):
        editor = InputEditor.from_text(result.files[1].text)
        assert editor.get("control", "restart_mode") is None
        assert editor.keys("electrons") == ["conv_thr"]
        assert sum("removido" in note for note in result.notes) == 3
    kept = from_text(AL_TEXT.replace("conv_thr =", "startingwfc='atomic'\n    conv_thr ="))
    assert "startingwfc='atomic'" in plan(kept).files[1].text


def test_a_base_edited_into_something_the_script_cannot_read_blocks():
    result = plan(ecut_factor=8)
    text = result.files[1].text
    broken = apply_overrides(result, {"scf": text.replace("ecutwfc = 40,", "")}, TYPE)
    assert len(broken.errors) == 1 and "o script não acha ecutwfc" in broken.errors[0]
    assert apply_overrides(result, {"scf": text + "\n! mine\n"}, TYPE).ok
    meshes = kpoints()
    gamma = meshes.files[1].text.replace("automatic", "gamma")
    assert "não acha a malha" in apply_overrides(meshes, {"scf": gamma}, TYPE).errors[0]


def test_the_values_are_together_at_the_top_of_the_script():
    script = plan(ecut_step="2.5", ecut_factor="4.5").files[0].text
    assert (
        "ECUT_START=40\nECUT_STOP=130\nECUT_STEP=2.5\n# ecutrho = ECUTRHO_FACTOR x ecutwfc\n"
        "ECUTRHO_FACTOR=4.5\n" in script
    )
    assert 'KMESHES=(\n    "2 1 1 0 0 0"\n    "3 2 1 0 0 0"\n)\n' in kpoints().files[0].text
    assert script.index("ECUT_START=") < script.index("###       Grid setup")


def test_the_series_uses_the_numbers_as_written():
    """7.1111… is cut to ten digits in the script, so the base has to start from those too."""
    result = plan(ecut_start="45", ecut_factor=repr(320 / 45))
    assert system(result, "ecutrho") == EcutSeries(45, 130, 10, 7.111111111).pair(0)[1] == "320"


def test_it_takes_the_config_like_the_other_types():
    result = TYPE.plan(al(), {}, JobsConfig(pseudo_dir="/cluster/pseudo", cores=32))
    assert "pseudo_dir = '/cluster/pseudo'" in result.files[1].text
    assert "#$ -pe physica 32\n" in result.files[0].text
