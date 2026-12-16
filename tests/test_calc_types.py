"""Spec 25 R3, R4: the calculation types, their fields and the inputs derived from the SCF.

The plans here are of the ``avancado`` mode, where every field counts; spec 28 (names, modes, the
self-contained folder) has its own tests in ``test_calc_standard.py``.
"""

import difflib

import pytest

from qe_studio.core.calc_create.kpath import KMesh, KPath, KPoint, distribute
from qe_studio.core.calc_create.types import REGISTRY, InputFile, by_id
from qe_studio.core.calc_create.types.pdos import NO_BROADENING_NOTE
from qe_studio.core.calc_create.types.scf import ScfType
from qe_studio.core.calc_create.types.script import job_name
from qe_studio.core.config import JobsConfig
from qe_studio.core.qe.input_edit import RESTART_COMMENT, InputEditor
from qe_studio.core.qe.input_lint import lint
from qe_studio.core.qe.input_semantics import check_input

from calc_helpers import (
    AL_PATH,
    AL_SCF,
    JOBS,
    SI_SCF,
    al,
    from_text,
    hex_path,
    hex_scf,
    ni,
    runs,
)

FILES = {  # spec 28 R1.3, for the prefix 'al'; the name of a relaxation follows its choice (spec 95)
    "scf": ["scf.qsub", "scf_al.in"],
    "relax": ["relax.qsub", "relax_al.in"],
    "vc-relax": ["relax.qsub", "vc-relax_al.in"],
    "bandas": ["bands.qsub", "scf_al.in", "bands.in", "bands_pp.in"],
    "pdos": ["pdos.qsub", "scf_al.in", "nscf_al.in", "projwfc.in"],
    "charge": ["charge.qsub", "scf_al.in", "pp_charge.in"],
}


CASES = {"vc-relax": ("relax", {"calculation": "vc-relax"})}  # a case of FILES that is no type


def plan(type_id, scf=None, mode="avancado", **values):
    return by_id(type_id).plan(scf or al(), {"kpath": AL_PATH, **values}, JOBS, mode)


def case_plan(case, scf=None, **values):
    type_id, chosen = CASES.get(case, (case, {}))
    return plan(type_id, scf, **chosen, **values)


def unit(text: str) -> str:
    """The SCF as every generated pw.x input starts: ``outdir = './tmp/'`` (spec 28 R2.1)."""
    return text.replace("outdir='./tmp'", "outdir='./tmp/'")


def text_of(result, key: str) -> str:
    planned = result.by_key(key)
    assert planned is not None, key
    return planned.text


def changed(before: str, after: str) -> tuple[list[str], list[str]]:
    """Lines removed from and added to ``before``."""
    removed, added = [], []
    for line in difflib.ndiff(before.splitlines(), after.splitlines()):
        if line.startswith("- "):
            removed.append(line[2:])
        elif line.startswith("+ "):
            added.append(line[2:])
    return removed, added


def test_registry():
    assert [t.id for t in REGISTRY] == [
        "scf",
        "convergence",
        "relax",
        "thermo_pw",
        "bandas",
        "pdos",
        "wannier90",
        "charge",
        "charge_diff",
        "slab",
        "supercell",
        "adsorption",
        "ads_energy",
    ]
    assert [t.label for t in REGISTRY] == [
        "SCF",
        "Teste de convergência",
        "Relaxamento",
        "Constantes elásticas (thermo_pw)",
        "Bandas",
        "PDOS",
        "Wannier90 (BoltzWann)",
        "Carga",
        "Diferença de carga",
        "Slab",
        "Supercélula",
        "Molécula na superfície",
        "Energia de adsorção",
    ]
    assert [t.folder_prefix for t in REGISTRY] == [
        "SCF",
        "Conv_ecutwfc",
        "Relax",
        "Thermo",
        "Bands",
        "PDOS",
        "Wannier90",
        "Charge",
        "Diff_Charge",
        "Slab",
        "Supercell",
        "Adsorption",
        "Ads_energy",
    ]
    assert [t.script_name for t in REGISTRY] == [
        "scf.qsub",
        "convergence.qsub",
        "relax.qsub",
        "thermo_pw.qsub",
        "bands.qsub",
        "pdos.qsub",
        "wannier90.qsub",
        "charge.qsub",
        "charge_diff.qsub",
        "slab.qsub",
        "supercell.qsub",
        "adsorption.qsub",
        "ads_energy.qsub",
    ]
    with pytest.raises(KeyError):
        by_id("dos")


@pytest.mark.parametrize("case", FILES)
def test_files_in_tab_order_and_fields_in_their_tabs(case):
    result = case_plan(case)
    assert not result.errors, result.errors
    assert [f.name for f in result.files] == FILES[case]
    assert result.files[0].kind == "qsub" and result.files[0].tab_label.startswith("Script (")
    keys = {f.key for f in result.files}
    for field in by_id(CASES.get(case, (case,))[0]).fields(al(), JOBS):
        assert field.group in keys, field


def test_tab_labels():
    assert [f.tab_label for f in plan("pdos").files] == [
        "Script (pdos.qsub)",
        "SCF (scf_al.in)",
        "NSCF (nscf_al.in)",
        "projwfc.in",
    ]
    assert [f.tab_label for f in plan("bandas").files] == [
        "Script (bands.qsub)",
        "SCF (scf_al.in)",
        "Bandas (bands.in)",
        "bands_pp.in",
    ]


def input_namelist(planned) -> str:
    """The namelist of the generated input that holds ``prefix`` and ``outdir``."""
    if planned.kind == "pw_input":
        return "control"
    if planned.key.startswith("bands_pp"):
        return "bands"
    return "inputpp" if planned.key.startswith("pp_") else "projwfc"


@pytest.mark.parametrize("case", FILES)
def test_inputs_lint_clean_with_the_scf_prefix_and_outdir(case):
    for scf in (al(), ni(), from_text(SI_SCF.read_text())):
        for planned in case_plan(case, scf, nbnd=16).files:
            if not planned.name.endswith(".in"):
                continue
            # write and meaning checks (spec 104): no generated input makes pw.x stop
            errors = [i for i in check_input(planned.text).issues if i.severity == "error"]
            assert not errors, (planned.name, errors)
            editor = InputEditor.from_text(planned.text)
            namelist = input_namelist(planned)
            assert editor.get(namelist, "prefix") == scf.prefix
            assert editor.get(namelist, "outdir") == "./tmp/"  # spec 28 R2.1, both modes


def test_scf_copies_change_only_the_outdir():
    text = AL_SCF.read_text()
    for type_id in ("scf", "bandas", "pdos", "charge"):
        for mode in ("padrao", "avancado"):
            copy = text_of(plan(type_id, mode=mode), "scf")
            assert changed(text, copy) == (["    outdir='./tmp' "], ["    outdir='./tmp/' "])
            assert copy == unit(text)


def test_scf_mesh_field():
    gamma = AL_SCF.read_text().replace("K_POINTS automatic\n10 10 10 0 0 0", "K_POINTS gamma")
    scf = from_text(gamma)
    field = next(f for f in by_id("scf").fields(scf, JOBS) if f.id == "kmesh")
    assert field.default is None and not field.required  # empty keeps the SCF's card
    assert text_of(plan("scf", scf), "scf") == unit(gamma)
    denser = text_of(plan("scf", kmesh="12 12 12 1 1 1"), "scf")
    assert changed(unit(AL_SCF.read_text()), denser) == (["10 10 10 0 0 0"], ["12 12 12 1 1 1"])


def test_relax_changes_only_its_keys():
    removed, added = changed(unit(AL_SCF.read_text()), text_of(plan("relax"), "relax"))
    assert removed == ["    calculation = 'scf',"]
    assert added == [
        "    calculation = 'relax',",
        "    nstep = 100",
        "    ! restart_mode = 'restart'",
        "    forc_conv_thr = 0.001",
        "&ions",
        "  ion_dynamics = 'bfgs'",
        "/",
    ]


def test_only_the_types_that_relax_have_nstep_and_it_starts_at_100():
    """spec 102: ``nstep`` in the Padrão mode too, default 100 (pw.x's 50 is short for a slab)."""
    for calc_type in REGISTRY:
        fields = {f.id: f for f in calc_type.fields(al(), JOBS)}
        if calc_type.id in ("relax", "thermo_pw", "slab", "supercell", "adsorption"):
            assert (fields["nstep"].default, fields["nstep"].standard) == (100, True)
        else:
            assert "nstep" not in fields, calc_type.id


def test_the_relax_input_carries_the_restart_line_as_a_comment():
    text = text_of(plan("relax", mode="padrao"), "relax")
    assert text.count(f"! {RESTART_COMMENT}") == 1
    editor = InputEditor.from_text(text)
    assert editor.get("control", "restart_mode") is None  # a comment: pw.x starts from scratch
    assert editor.get("control", "nstep") == "100"
    assert not lint(text).issues or all(i.severity != "error" for i in lint(text).issues)
    vc = text_of(plan("relax", calculation="vc-relax"), "relax")
    assert vc.count(f"! {RESTART_COMMENT}") == 1


def test_an_scf_that_already_sets_restart_mode_gets_no_second_line():
    scf = from_text(
        AL_SCF.read_text().replace("outdir='./tmp' ", "outdir='./tmp', restart_mode='restart'")
    )
    text = text_of(plan("relax", scf), "relax")
    assert f"! {RESTART_COMMENT}" not in text
    assert InputEditor.from_text(text).get("control", "restart_mode") == "restart"


def test_vc_relax_adds_cell():
    cell = {"press": 10, "ion_dynamics": "damp", "cell_dynamics": "damp-w"}
    result = plan("relax", calculation="vc-relax", **cell)
    assert not result.errors
    editor = InputEditor.from_text(text_of(result, "relax"))
    assert editor.get("control", "calculation") == "vc-relax"
    assert (editor.get("cell", "cell_dynamics"), editor.get("cell", "press")) == ("damp-w", "10.0")
    assert editor.get("ions", "ion_dynamics") == "damp"
    assert not InputEditor.from_text(text_of(plan("relax"), "relax")).has_namelist("cell")
    # Spec 95 R1.5: a relax has no &CELL, even with the cell fields typed (shown_when hides them).
    relax = InputEditor.from_text(text_of(plan("relax", calculation="relax", **cell), "relax"))
    assert relax.get("control", "calculation") == "relax" and not relax.has_namelist("cell")


def test_bfgs_on_one_side_needs_it_on_the_other():
    vc = {"calculation": "vc-relax"}
    assert "cell_dynamics" in plan("relax", cell_dynamics="damp-pr", **vc).problems
    assert "cell_dynamics" in plan("relax", ion_dynamics="damp", **vc).problems
    assert not plan("relax", ion_dynamics="damp", cell_dynamics="damp-pr", **vc).errors
    assert not plan("relax", **vc).errors
    assert not plan("relax", cell_dynamics="damp-pr").errors  # a relax writes no &CELL


def test_a_pair_of_the_scf_that_does_not_fit_takes_the_cell_that_does():
    """Spec 95 R1.4: the ion_dynamics stays the SCF's (the relax keeps it); the cell_dynamics is the
    one that goes with it, so a vc-relax of the padrao mode never starts blocked."""
    ions = "&IONS\n  ion_dynamics='damp'\n/\n"
    electrons = "&electrons\n    conv_thr =  1.0d-8\n/\n"
    text = AL_SCF.read_text().replace(electrons, electrons + ions)
    scf = from_text(text)
    fields = {f.id: f.default for f in by_id("relax").fields(scf, JOBS)}
    assert (fields["ion_dynamics"], fields["cell_dynamics"]) == ("damp", "damp-pr")
    assert not plan("relax", scf, mode="padrao", calculation="vc-relax").errors
    valid = from_text(text.replace(ions, ions + "&CELL\n  cell_dynamics='damp-w'\n/\n"))
    fields = {f.id: f.default for f in by_id("relax").fields(valid, JOBS)}
    assert (fields["ion_dynamics"], fields["cell_dynamics"]) == ("damp", "damp-w")
    bfgs = from_text(
        AL_SCF.read_text().replace(electrons, electrons + "&CELL\n  cell_dynamics='damp-w'\n/\n")
    )
    fields = {f.id: f.default for f in by_id("relax").fields(bfgs, JOBS)}
    assert (fields["ion_dynamics"], fields["cell_dynamics"]) == ("bfgs", "bfgs")


def test_the_name_follows_the_calculation():
    """Spec 95 R2: the standard name is ``<calculation>_<prefix>.in``; a typed name stays."""
    names = {
        (): ["relax.qsub", "relax_al.in"],
        (("calculation", "vc-relax"),): ["relax.qsub", "vc-relax_al.in"],
        (("calculation", "vc-relax"), ("name:relax", "meu.in")): ["relax.qsub", "meu.in"],
        (("calculation", "relax"), ("name:relax", "meu.in")): ["relax.qsub", "meu.in"],
    }
    for values, expected in names.items():
        result = plan("relax", **dict(values))
        assert [f.name for f in result.files] == expected, values
    for mode in ("padrao", "avancado"):
        result = plan("relax", mode=mode, calculation="vc-relax")
        assert result.by_key("relax").tab_label == "Relaxamento (vc-relax_al.in)"
    relax = by_id("relax")
    assert relax.field_data("name:relax", al(), {"calculation": "vc-relax"}) == "vc-relax_al.in"
    assert relax.field_data("name:relax", al(), {}) == "relax_al.in"
    name = next(f for f in relax.fields(al(), JOBS) if f.id == "name:relax")
    assert (name.default, name.data, name.depends_on) == (None, "relax_al.in", ("calculation",))


def test_relax_keeps_what_the_scf_already_has():
    text = (
        AL_SCF.read_text()
        .replace(
            "&electrons\n    conv_thr =  1.0d-8\n/\n",
            "&electrons\n    conv_thr =  1.0d-8\n/\n&IONS\n  ion_dynamics='damp'\n/\n",
        )
        .replace("outdir='./tmp' ", "outdir='./tmp', nstep=200")
    )
    scf = from_text(text)
    fields = {f.id: f.default for f in by_id("relax").fields(scf, JOBS)}
    assert (fields["nstep"], fields["ion_dynamics"]) == (200, "damp")
    removed, added = changed(unit(text), text_of(plan("relax", scf), "relax"))
    assert removed == ["    calculation = 'scf',"]
    assert added == [
        "    calculation = 'relax',",
        "    ! restart_mode = 'restart'",
        "    forc_conv_thr = 0.001",
    ]


class FixedInputType(ScfType):
    """A type with an input its program reads by a fixed name (spec 109 R0)."""

    def __init__(self, fixed_name: str = "program_control"):
        self.fixed_name = fixed_name

    def input_files(self, scf, name="", scfs=()):
        control = InputFile("control", self.fixed_name, fixed=True)
        return [*super().input_files(scf), control]

    def inputs(self, work):
        return [*super().inputs(work), work.planned("control", "qe_input", "&INPUT\n/\n")]


def test_a_fixed_input_keeps_its_name_without_the_in_suffix():
    calc = FixedInputType()
    ids = [f.id for f in calc.fields(al(), JOBS)]
    assert "name:scf" in ids and "name:control" not in ids
    result = calc.plan(al(), {"name:control": "outro"}, JOBS, "avancado")
    assert result.ok and not result.problems, result.errors
    assert [f.name for f in result.files] == ["scf.qsub", "scf_al.in", "program_control"]
    assert result.by_key("control").tab_label == "program_control"


def test_a_name_that_repeats_a_fixed_one_marks_the_typed_field():
    calc = FixedInputType("taken.in")
    result = calc.plan(al(), {"name:scf": "taken.in"}, JOBS, "avancado")
    assert result.errors == ("Nome de arquivo repetido: taken.in",)
    assert dict(result.problems) == {"name:scf": "Nome de arquivo repetido: taken.in"}
    calc = FixedInputType("scf.qsub")  # the script's name: no field to mark
    assert calc.plan(al(), {}, JOBS).errors == ("Nome de arquivo repetido: scf.qsub",)


def test_bands_input():
    text = plan("bandas", nbnd=12).file("bands.in").text
    removed, added = changed(unit(AL_SCF.read_text()), text)
    assert removed == ["    calculation = 'scf',", "K_POINTS automatic", "10 10 10 0 0 0"]
    assert added[:2] == ["    calculation = 'bands',", "    nbnd = 12"]
    assert added[2:4] == ["K_POINTS crystal_b", "5"]
    assert added[4].endswith("20  ! L") and added[-1].endswith("1  ! Gamma")


def test_bands_swaps_tetrahedra_for_smearing():
    text = AL_SCF.read_text().replace(
        "    occupations= 'smearing',\n    smearing= 'gaussian',\n    degauss= 0.01\n",
        "    occupations= 'tetrahedra_opt'\n",
    )
    result = plan("bandas", from_text(text))
    editor = InputEditor.from_text(result.file("bands.in").text)
    assert editor.get("system", "occupations") == "smearing"
    assert (editor.get("system", "smearing"), editor.get("system", "degauss")) == (
        "gaussian",
        "0.01",
    )
    assert any("tetrahedra_opt" in note for note in result.notes)
    pdos = InputEditor.from_text(text_of(plan("pdos", from_text(text), nbnd=8), "nscf"))
    assert pdos.get("system", "occupations") == "tetrahedra_opt"  # the NSCF keeps tetrahedra


def test_spin_bands_run_bands_x_per_channel():
    result = plan("bandas", ni())
    assert [f.name for f in result.files] == [
        "bands.qsub",
        "scf_ni.in",
        "bands.in",
        "bands_pp_up.in",
        "bands_pp_dw.in",
    ]
    for name, filband, component in (
        ("bands_pp_up.in", "./band_up", "1"),
        ("bands_pp_dw.in", "./band_dw", "2"),
    ):
        editor = InputEditor.from_text(result.file(name).text)
        assert editor.get("bands", "filband") == filband
        assert editor.get("bands", "spin_component") == component
    assert runs(result.files[0].text)[2:] == ["bands_pp_up.in", "bands_pp_dw.in"]
    assert any("nspin = 2" in note for note in result.notes)


def test_pdos_inputs():
    result = plan("pdos", nbnd=20, kmesh=KMesh((20, 20, 20)), occupations="tetrahedra")
    removed, added = changed(unit(AL_SCF.read_text()), result.file("nscf_al.in").text)
    assert removed == [
        "    calculation = 'scf',",
        "    occupations= 'smearing',",
        "10 10 10 0 0 0",
    ]
    assert added == [
        "    calculation = 'nscf',",
        "    occupations= 'tetrahedra',",
        "    nbnd = 20",
        "20 20 20 0 0 0",
    ]
    projwfc = InputEditor.from_text(result.file("projwfc.in").text)
    assert projwfc.get("projwfc", "filpdos") == "al.dat"
    assert [projwfc.get("projwfc", k) for k in ("DeltaE", "Emin", "Emax", "ngauss", "degauss")] == [
        "0.01",
        None,  # L-10: no window typed, so projwfc.x takes the whole range of the bands
        None,
        None,  # tetrahedra: no broadening in projwfc.in
        None,
    ]
    assert NO_BROADENING_NOTE in result.notes


@pytest.mark.parametrize(
    "occupations, broadening",
    [
        ("smearing", True),
        ("fixed", True),
        ("tetrahedra", False),
        ("tetrahedra_opt", False),
        ("tetrahedra_lin", False),
    ],
)
def test_pdos_broadening_follows_the_occupations(occupations, broadening):
    result = plan("pdos", occupations=occupations, ngauss=1, degauss=0.02, e_min=-25, e_max=25)
    projwfc = InputEditor.from_text(result.file("projwfc.in").text)
    assert projwfc.get("projwfc", "ngauss") == ("1" if broadening else None)
    assert projwfc.get("projwfc", "degauss") == ("0.02" if broadening else None)
    assert [projwfc.get("projwfc", k) for k in ("DeltaE", "Emin", "Emax")] == [
        "0.01",
        "-25.0",
        "25.0",
    ]
    assert (NO_BROADENING_NOTE in result.notes) is not broadening


def test_pdos_tooltips_explain_occupations_and_the_energy_window():
    fields = {f.id: f.tooltip for f in by_id("pdos").fields(al(), JOBS)}
    for key in ("occupations", "degauss", "ngauss"):
        assert "tetraedros" in fields[key]
    assert "Ry" in fields["degauss"] and "ignorado com tetraedros" in fields["ngauss"]
    for key in ("nbnd", "e_max"):
        assert "energias absolutas" in fields[key] and "a DOS é zero" in fields[key]
    bands = {f.id: f.tooltip for f in by_id("bandas").fields(al(), JOBS)}
    assert "energias absolutas" not in bands["nbnd"]  # the hint is the PDOS's


def test_pdos_defaults():
    fields = {f.id: f for f in by_id("pdos").fields(al(), JOBS)}
    assert fields["kmesh"].default == KMesh((10, 10, 10)) and fields["kmesh"].required
    assert fields["occupations"].default == "smearing"
    assert fields["nbnd"].default == 8 and fields["nbnd"].required  # 1.2 × 6 states of al.scf.out
    si = {f.id: f.default for f in by_id("pdos").fields(from_text(SI_SCF.read_text()), JOBS)}
    assert si["nbnd"] == 16 and si["occupations"] == "fixed"
    nscf = InputEditor.from_text(
        text_of(plan("pdos", from_text(SI_SCF.read_text()), nbnd=16), "nscf")
    )
    assert nscf.get("system", "occupations") is None  # "fixed" is pw.x's default: no line added


def test_pdos_smearing_gets_its_width():
    text = SI_SCF.read_text()
    result = plan("pdos", from_text(text), occupations="smearing", nbnd=16)
    editor = InputEditor.from_text(text_of(result, "nscf"))
    assert (editor.get("system", "smearing"), editor.get("system", "degauss")) == (
        "gaussian",
        "0.01",
    )


def test_script_fields_and_pool_warnings():
    fields = {f.id: f.default for f in by_id("bandas").fields(al(), JOBS)}
    assert fields["job_name"] == "al" and fields["np"] == 64 and fields["nk"] is None
    for (
        calc_type
    ) in REGISTRY:  # no default: the plan computes it, whatever jobs.nk holds (spec 102)
        pools = {f.id: f for f in calc_type.fields(al(), JOBS)}["nk"]
        assert pools.auto and pools.default is None
        eight = JobsConfig(nk=8, cores=32)
        defaults = {f.id: f.default for f in calc_type.fields(al(), eight)}
        assert (defaults["nk"], defaults["np"]) == (None, 32)
    result = plan("pdos", np=10, nk=4)
    assert not result.errors
    assert any("NP = 10 não é múltiplo de nk = 4" in note for note in result.notes)
    assert any("maior que NP" in note for note in plan("pdos", np=4, nk=8).notes)
    long = plan("scf", job_name="meu cálculo muito longo")
    assert '#$ -N "meu_c_lculo_mui"' in long.files[0].text
    assert any("ajustado" in note for note in long.notes)


def test_a_job_name_does_not_start_with_a_digit():
    assert job_name("3x3-kaol") == "j3x3-kaol"
    assert job_name("1234567890123456") == "j12345678901234"
    assert job_name("kaol-3x3") == "kaol-3x3"
    typed = plan("scf", job_name="3x3")
    assert '#$ -N "j3x3"' in typed.files[0].text
    assert any("não começa com número" in note for note in typed.notes)


def test_missing_and_invalid_values_are_errors():
    no_path = by_id("bandas").plan(al(), {}, JOBS)  # the "padrao" mode asks for the path too
    assert "Preencha Caminho de alta simetria" in no_path.errors
    assert "K_POINTS crystal_b\n0\n" in no_path.file("bands.in").text  # the preview still renders
    one_point = plan("bandas", kpath=KPath((KPoint("Gamma", (0, 0, 0)),)))
    assert "Defina ao menos 2 pontos do caminho" in one_point.errors
    no_bands = plan("bandas", from_text(AL_SCF.read_text()))  # no output next to it
    assert "Preencha Número de bandas (nbnd)" in no_bands.errors
    assert any("Valor inválido em Núcleos (NP)" in e for e in plan("scf", np="muitos").errors)
    assert any("rede de k-points" in e for e in plan("scf", kmesh=KMesh((0, 4, 4))).errors)
    assert "Emin deve ser menor que Emax" in plan("pdos", e_min=5, e_max=-5).errors


def test_an_empty_value_falls_back_to_the_default():
    assert text_of(plan("pdos", nbnd="", kmesh=" "), "nscf") == text_of(plan("pdos"), "nscf")


def test_unreadable_structure_is_a_note_of_bands():
    text = AL_SCF.read_text().replace("    celldm(1)=  7.630781648,\n", "")
    result = plan("bandas", from_text(text), nbnd=8)
    assert not result.errors
    assert any("Estrutura do SCF não lida" in note for note in result.notes)
    assert any("checagem do eixo x das bandas não feita" in note for note in result.notes)
    # Nothing to check against: no collapse note, even for a path that would collapse.
    assert not any(
        "colapsa" in note for note in plan("bandas", from_text(text), kpath=hex_path()).notes
    )


def collapse_notes(result) -> list[str]:
    return [note for note in result.notes if "colapsa no eixo x" in note]


def test_bands_notes_the_segment_that_collapses_on_the_x_axis():
    scf = hex_scf()
    result = plan("bandas", scf, nbnd=8, kpath=hex_path())
    assert not result.errors  # a note, never an error
    assert len(collapse_notes(result)) == 1
    assert collapse_notes(result)[0].startswith("Segmento A→L colapsa no eixo x do bands.x")
    spread = distribute(hex_path(), scf.crystal.cell, 25)
    assert collapse_notes(plan("bandas", scf, nbnd=8, kpath=spread)) == []
    assert collapse_notes(plan("bandas")) == []  # Al
    assert collapse_notes(plan("bandas", nbnd=8, kpath=KPath(()))) == []  # nothing typed yet
    assert collapse_notes(plan("scf")) == [] and collapse_notes(plan("pdos")) == []
