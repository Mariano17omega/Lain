"""Output summary extractor (spec 12 R1, R2): no Qt."""

from __future__ import annotations

import shutil

import pytest

from qe_studio.core.qe import summary as summary_package
from qe_studio.core.qe.input_extract import extract
from qe_studio.core.qe.input_lint import lint
from qe_studio.core.qe.pw_output import parse_pw_output
from qe_studio.core.qe.summary import OutputSummary, summarize, summarize_lines, to_text
from qe_studio.core.qe.summary.mesh import k_mesh_of
from qe_studio.core.qe.summary.text import (
    clock_text,
    duration_text,
    format_duration,
    normalize_number,
    parse_qe_time,
)

from conftest import FIXTURES, copy_fixture

AL_SCF = FIXTURES / "al_bands" / "al.scf.out"
BANDS_X = FIXTURES / "al_bands" / "bands.out"
VC_RELAX = FIXTURES / "kao_vc_relax" / "vc-relax.out"
SI_RELAX = FIXTURES / "si_relax" / "si.rel.out"
NI_SCF = FIXTURES / "qe731_ni_spin_bands" / "ni.scf.out"


def rows(summary: OutputSummary, title: str) -> dict:
    (section,) = [s for s in summary.sections if s.title == title]
    return {row.label: row for row in section.rows}


def titles(summary: OutputSummary) -> list[str]:
    return [section.title for section in summary.sections]


def from_text(text: str) -> OutputSummary:
    return summarize_lines(text.splitlines(keepends=True), parse_pw_output(text))


HEAD = "     Program PWSCF v.7.3.1 starts on  3Jan2025 at  6:59:51 \n\n"
ERROR_BLOCK = (
    " %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%\n"
    "     Error in routine cdiaghg (3):\n"
    "     S matrix not positive definite\n"
    " %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%\n"
)


# -- acceptance: real fixtures ----------------------------------------------------------------
def test_scf_output():
    summary = summarize(AL_SCF)
    assert summary.program == "PWSCF"
    assert titles(summary) == ["Geral", "Sistema", "Resultados", "Avisos e erros"]
    general, system, results = (rows(summary, t) for t in ("Geral", "Sistema", "Resultados"))
    assert general["Programa"].value == "PWSCF 7.3.1"
    assert (general["Estado"].value, general["Estado"].level) == ("Concluído", "success")
    assert general["Tempo (WALL)"].value == "1.90 s"
    assert general["Tempo (CPU)"].value == "1.88 s"
    assert general["Paralelização"].value == "Serial"
    assert general["Início"].value == "3Jan2025 6:59:51"
    assert general["Término"].value == "3Jan2025 6:59:53"
    assert system["Cálculo"].value == "scf"
    assert system["Fórmula"].value == "Al"
    assert system["Cutoff da função de onda"].value == "100.0 Ry"
    assert system["Cutoff da densidade de carga"].value == "143.0 Ry"
    assert system["Funcional (XC)"].value == "PBE"
    assert system["k-pontos irredutíveis"].value == "47"
    assert system["Malha k"].value == "automatic 10×10×10 (0 0 0)"  # from al.scf.in next to it
    assert system["Malha k"].line is None  # another file: nothing to jump to
    assert "Gaussian" in system["Smearing"].value and "0.0100" in system["Smearing"].value
    assert system["Spin"].value == "não polarizado"
    assert results["Energia total"].value == "-5.03855495 Ry"
    assert results["Energia de Fermi"].value == "8.0584 eV"
    assert (results["SCF"].value, results["SCF"].level) == ("Convergiu em 4 iterações", "success")
    messages = [(issue.routine, issue.message) for issue in summary.issues]
    assert ("set_cutoff", "ecutrho < 4*ecutwfc, are you sure?") in messages
    assert all(issue.level == "warning" for issue in summary.issues)


def test_rows_know_their_line():
    summary = summarize(AL_SCF)
    lines = AL_SCF.read_text().splitlines()
    energy = rows(summary, "Resultados")["Energia total"]
    assert energy.line is not None and lines[energy.line - 1].startswith("!")
    warning = next(issue for issue in summary.issues if issue.routine == "set_cutoff")
    assert warning.line is not None and "Message from routine set_cutoff" in lines[warning.line - 1]


def test_vc_relax_output():
    summary = summarize(VC_RELAX)
    general, system, results = (rows(summary, t) for t in ("Geral", "Sistema", "Resultados"))
    pseudos = system["Pseudopotenciais"]
    assert pseudos.value == "4"
    assert [child.label for child in pseudos.children] == ["Al", "H", "O", "Si"]  # no repeats
    assert pseudos.children[0].value == "Al.pbe-nl-kjpaw_psl.1.0.0.UPF"
    assert system["Cálculo"].value == "vc-relax"
    assert system["Átomos na célula"].value == "34"
    assert results["Força total"].value == "0.000433 Ry/Bohr"  # the last one
    assert results["Pressão"].value == "0.08 kbar"
    assert [child.value for child in results["Pressão"].children][0] == "0.11  0.01  0.07"
    assert results["Passos BFGS"].value != "0"
    assert results["BFGS"].value.startswith("Convergiu") and results["BFGS"].level == "success"
    assert results["Entalpia final"].value == "-1107.4641917963 Ry"
    assert results["E inicial"].value != results["E final"].value
    assert results["Volume (inicial → final)"].value == "2218.2317 → 2253.94778 a.u.^3"
    assert results["Pressão"].line is not None and results["Entalpia final"].line is not None
    assert general["Paralelização"].value == "MPI, 64 processadores"
    assert general["Divisão de k-pontos (npool)"].value == "8"
    assert general["RAM máx. estimada por processo"].value == "103.84 MB"  # printed twice: last
    assert general["Tempo (WALL)"].value == "1h 15min 00s"
    assert "HOMO" in results  # fixed occupations: no Fermi energy


def test_relax_final_energy():
    results = rows(summarize(SI_RELAX), "Resultados")
    assert results["Energia final (BFGS)"].value == "-15.8682760727 Ry"
    assert results["BFGS"].level == "success"
    assert "Pressão" not in results  # a fixed-cell relax prints no stress
    assert "Entalpia final" not in results and "Volume (inicial → final)" not in results


def test_bands_x_output_has_only_general_and_messages():
    summary = summarize(BANDS_X)
    assert summary.program == "BANDS"
    assert titles(summary) == ["Geral", "Avisos e erros"]
    general = rows(summary, "Geral")
    assert general["Estado"].value == "Concluído"
    assert general["Início"].value == "3Jan2025 7:00:07"  # QE pads the clock with spaces
    assert [child.value for child in general["Arquivos escritos"].children] == [
        "bands.dat.gnu",
        "bands.dat",
    ]
    assert rows(summary, "Avisos e erros")["Mensagens"].value == "Nenhum aviso ou erro"


def test_a_pp_output_has_only_general_and_messages():
    """L-01: ``Program POST-PROC`` and its ``POST-PROC : … CPU … WALL`` clock line both have a hyphen."""
    text = (
        "\n     Program POST-PROC v.7.3 starts on  9Nov2026 at 10: 2:31 \n\n"
        "     Calling punch_plot, plot_num =   0\n\n"
        "     POST-PROC    :      0.15s CPU      0.15s WALL\n\n\n"
        "   This run was terminated on:  10: 2:32   9Nov2026            \n\n"
        "   JOB DONE.\n"
    )
    summary = summarize_lines(text.splitlines(keepends=True))
    assert summary.program == "POST-PROC"
    assert titles(summary) == ["Geral", "Avisos e erros"]
    general = rows(summary, "Geral")
    assert general["Programa"].value == "POST-PROC 7.3"
    assert general["Estado"].value == "Concluído"
    assert general["Tempo (WALL)"].value == duration_text("0.15s")


# -- projwfc.x: spilling and Löwdin charges (spec 99, R2) ------------------------------------------
NI_PROJWFC = FIXTURES / "qe731_ni_spin_pdos" / "ni.pdos.out"
AL_PROJWFC = FIXTURES / "al_pdos_flat" / "al.projwfc.out"
PROJWFC_HEAD = "     Program PROJWFC v.7.3.1 starts on  3Oct2026 at 19:11: 4 \n\n"


def test_projwfc_output_has_spilling_and_lowdin_charges():
    summary = summarize(NI_PROJWFC)
    assert titles(summary) == ["Geral", "Resultados", "Avisos e erros"]
    results = rows(summary, "Resultados")
    spilling = results["Spilling"]
    assert (spilling.value, spilling.line, spilling.level) == ("0.0116 (1.16 %)", 79, None)
    charges = results["Cargas de Löwdin"]
    assert charges.value == "1 átomo"
    (atom,) = charges.children
    assert (atom.label, atom.line) == ("1 · Ni", 71)
    assert atom.value == "9.8838 e · s 0.9412 · d 8.9426"  # no p: Ni has no p states
    assert [(c.label, c.value) for c in atom.children] == [
        ("↑", "5.2970 e · s 0.4649 · d 4.8321"),
        ("↓", "4.5868 e · s 0.4763 · d 4.1105"),
        ("Polarização (↑−↓)", "0.7103 · s -0.0114 · d 0.7217"),
    ]
    assert "Nota" not in results
    assert "1 · Ni               9.8838 e · s 0.9412 · d 8.9426" in to_text(summary)


def test_projwfc_without_spin_has_no_spin_rows():
    results = rows(summarize(AL_PROJWFC), "Resultados")
    assert results["Spilling"].value == "0.0143 (1.43 %)"
    (atom,) = results["Cargas de Löwdin"].children
    assert (atom.label, atom.value, atom.children) == (
        "1 · Al",
        "2.9570 e · s 0.9319 · p 2.0251",
        (),
    )


def lowdin_text(spilling: str = "0.0612", states: str = "") -> str:
    return (
        PROJWFC_HEAD
        + states
        + "\nLowdin Charges: \n\n"
        + "     Atom #   1: total charge =   0.6000, s =  0.6000, \n"
        + "     Atom #   2: total charge =   0.4000, s =  0.4000, \n"
        + f"     Spilling Parameter:   {spilling}\n\n   JOB DONE.\n"
    )


def test_high_spilling_is_a_warning():
    results = rows(from_text(lowdin_text()), "Resultados")
    assert (results["Spilling"].value, results["Spilling"].level) == ("0.0612 (6.12 %)", "warning")
    charges = results["Cargas de Löwdin"]
    assert charges.value == "2 átomos"
    assert [c.label for c in charges.children] == ["1", "2"]  # no list of states: no species
    assert rows(from_text(lowdin_text("0.0500")), "Resultados")["Spilling"].level is None


def test_finished_projwfc_without_block_says_where_it_went():
    done = from_text(PROJWFC_HEAD + "     Calling projwave_paw .... \n\n   JOB DONE.\n")
    assert rows(done, "Resultados")["Cargas de Löwdin"].value == (
        "não impressas nesta saída (filowdin ou pawproj)"
    )
    running = from_text(PROJWFC_HEAD + "     Calling projwave .... \n")
    assert titles(running) == ["Geral", "Avisos e erros"]


def test_spinor_note():
    states = (
        "     state #   1: atom   1 (Fe ), wfc  1 (l=0 m= 1 s_z= 0.5)\n"
        "     state #   2: atom   1 (Fe ), wfc  1 (l=0 m= 1 s_z=-0.5)\n"
    )
    block = (
        PROJWFC_HEAD + states + "\nLowdin Charges: \n\n"
        "     Atom #   1: total charge =   1.0000, s =  1.0000, \n"
        "                   spin up      =   0.6000, s =  0.6000, \n"
        "                   spin down    =   0.4000, s =  0.4000, \n"
        "                   polarization =   0.2000, s =  0.2000, \n"
        "     Spilling Parameter:   0.0100\n"
    )
    results = rows(from_text(block), "Resultados")
    assert results["Nota"].value.startswith("não colinear sem spin-órbita")
    (atom,) = results["Cargas de Löwdin"].children
    assert atom.label == "1 · Fe" and len(atom.children) == 3


def test_only_a_projwfc_output_feeds_the_lowdin_reader(monkeypatch):
    """The reader starts after a PROJWFC banner: a relax of hundreds of MB pays nothing for it."""
    fed: list[str] = []

    class Spy(summary_package.LowdinReader):
        def feed(self, line, number=None):
            fed.append(line)
            super().feed(line, number)

    monkeypatch.setattr(summary_package, "LowdinReader", Spy)
    block = "\nLowdin Charges: \n\n     Atom #   1: total charge =   1.0000, s =  1.0000, \n"
    from_text(HEAD + block)
    assert fed == []
    from_text(PROJWFC_HEAD + block)
    assert any("Atom #" in line for line in fed)


def test_spin_polarized_output_reports_the_last_magnetization():
    results = rows(summarize(NI_SCF), "Resultados")
    assert results["Magnetização total"].value == "0.71 Bohr mag/cell"
    assert results["Magnetização absoluta"].value == "0.81 Bohr mag/cell"
    assert rows(summarize(NI_SCF), "Sistema")["Spin"].value == "colinear (nspin=2)"


# -- truncated, errors, odd inputs ------------------------------------------------------------
def test_truncated_output_is_incomplete(tmp_path):
    out = copy_fixture("al_bands", tmp_path) / "al.scf.out"
    lines = out.read_text().splitlines(keepends=True)
    out.write_text("".join(lines[:300]))
    summary = summarize(out)
    state = rows(summary, "Geral")["Estado"]
    assert (state.value, state.level) == ("Incompleto", "warning")
    results = rows(summary, "Resultados")
    assert "Energia total" not in results  # the "!" line is at 390
    assert results["SCF"].value.startswith("Em andamento")


def test_error_block_sets_the_state_and_lists_the_routine():
    summary = from_text(HEAD + "     some line\n" + ERROR_BLOCK + "     Program stopped\n")
    state = rows(summary, "Geral")["Estado"]
    assert (state.value, state.level) == ("Erro", "error")
    (issue,) = summary.issues
    assert (issue.level, issue.routine, issue.message) == (
        "error",
        "cdiaghg",
        "S matrix not positive definite",
    )
    row = rows(summary, "Avisos e erros")["Erro em cdiaghg"]
    assert (row.value, row.level) == ("S matrix not positive definite", "error")
    assert row.line == 4  # the opening bar


def test_error_block_still_open_at_the_end_of_a_cut_file():
    summary = from_text(HEAD + ERROR_BLOCK.rsplit("\n", 2)[0] + "\n")
    assert [issue.routine for issue in summary.issues] == ["cdiaghg"]
    assert rows(summary, "Geral")["Estado"].value == "Erro"


def test_bar_without_a_message_is_not_an_issue():
    summary = from_text(HEAD + " %%%%%%%%%%%%%%%%\n")
    assert summary.issues == ()
    assert rows(summary, "Geral")["Estado"].value == "Incompleto"


def test_repeated_warnings_are_folded():
    message = "     Message from routine setup:\n     no reason to have ecutrho>4*ecutwfc\n"
    summary = from_text(HEAD + message + "\n" + message + message)
    (issue,) = summary.issues
    assert issue.count == 3
    assert rows(summary, "Avisos e erros")["setup"].value.endswith("(×3)")


def test_warning_message_may_follow_a_blank_line():
    summary = from_text(HEAD + "     Message from routine setup :\n\n     the message\n")
    assert [(i.routine, i.message) for i in summary.issues] == [("setup", "the message")]


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ("     Noncollinear calculation without spin-orbit\n", "não colinear"),
        ("     Noncollinear calculation with spin-orbit\n", "spin-órbita"),
        ("     Starting magnetic structure\n", "colinear (nspin=2)"),
    ],
)
def test_spin_kinds(extra, expected):
    assert rows(from_text(HEAD + extra), "Sistema")["Spin"].value == expected


def test_noncollinear_magnetization_keeps_the_three_components():
    text = HEAD + "     total magnetization       =     0.00     0.00     1.50 Bohr mag/cell\n"
    assert rows(from_text(text), "Resultados")["Magnetização total"].value.startswith("0.00")


def test_non_magnetic_spin_orbit_is_shown_as_spin_orbit():
    text = HEAD + "     Non magnetic calculation with spin-orbit\n"
    assert rows(from_text(text), "Sistema")["Spin"].value == "spin-órbita"


def etot(mark: str, value: float) -> str:
    return f"{mark:<5}total energy              =     {value:.8f} Ry\n"


def test_energy_of_a_hybrid_run_is_the_double_bang_one():
    text = HEAD + etot("!", -11.0) + etot("!", -11.4) + etot("!!", -11.5)
    assert rows(from_text(text), "Resultados")["Energia total"].value == "-11.50000000 Ry"


def test_a_hybrid_relax_compares_energies_of_one_functional():
    text = HEAD + etot("!", -11.0) + etot("!!", -11.5) + "     number of bfgs steps    =   1\n"
    results = rows(from_text(text + etot("!", -11.1) + etot("!!", -11.6)), "Resultados")
    assert results["E inicial"].value == "-11.50000000 Ry"
    assert results["E final"].value == "-11.60000000 Ry"


def test_parallel_and_gpu_lines_of_recent_versions():
    text = (
        HEAD
        + "     Parallel version (MPI & OpenMP), running on     128 processor cores\n"
        + "     Number of MPI processes:                64\n"
        + "     Threads/MPI process:                     2\n"
        + "     GPU acceleration is ACTIVE.\n"
    )
    general = rows(from_text(text), "Geral")
    assert general["Paralelização"].value == "MPI & OpenMP, 128 processadores"
    assert general["Processos MPI"].value == "64"
    assert general["Threads por processo MPI"].value == "2"
    assert general["GPU"].value == "Ativa"


def test_routine_timing_lines_are_not_the_total_time():
    text = HEAD + "     init_run     :      0.04s CPU      0.04s WALL (       1 calls)\n"
    assert "Tempo (WALL)" not in rows(from_text(text), "Geral")


def test_empty_text_has_a_state_and_no_exception():
    summary = from_text("")
    assert summary.program is None
    assert titles(summary) == ["Geral", "Avisos e erros"]
    assert rows(summary, "Geral")["Programa"].value == "—"
    assert rows(summary, "Geral")["Estado"].value == "Incompleto"


def test_summarize_creates_no_file(tmp_path):
    folder = copy_fixture("al_bands", tmp_path)
    before = sorted(p.name for p in folder.iterdir())
    summarize(folder / "al.scf.out")
    assert sorted(p.name for p in folder.iterdir()) == before


def test_unreadable_path_raises_oserror(tmp_path):
    with pytest.raises(OSError):
        summarize(tmp_path / "missing.out")


# -- plain text and formatting ----------------------------------------------------------------
# -- spec 33 R1: the mesh from the input next to the output -----------------------------------------
SI_SCF = FIXTURES / "si_bands" / "si.scf.out"


def chip_of(path) -> str:
    (chip,) = [c for c in extract(lint(path.read_text())) if c.label == "K_POINTS"]
    return chip.value


def test_mesh_row_is_the_inputs_k_points_chip_after_the_irreducible_count():
    summary = summarize(SI_SCF)
    system = rows(summary, "Sistema")
    assert (
        system["Malha k"].value == chip_of(SI_SCF.with_suffix(".in")) == "automatic 8×8×8 (0 0 0)"
    )
    assert system["k-pontos irredutíveis"].value == "29"  # what pw.x prints, as before
    labels = list(system)
    assert labels.index("Malha k") == labels.index("k-pontos irredutíveis") + 1
    assert "k-pontos" not in system


def test_no_mesh_row_without_the_input(tmp_path):
    output = tmp_path / "si.scf.out"
    output.write_bytes(SI_SCF.read_bytes())
    system = rows(summarize(output), "Sistema")
    assert "Malha k" not in system
    assert system["k-pontos irredutíveis"].value == "29"


def test_summarize_lines_has_no_mesh():
    text = SI_SCF.read_text()
    assert "Malha k" not in rows(from_text(text), "Sistema")


@pytest.mark.parametrize(
    "content",
    [
        b"&control\n calculation='scf'\n/\n\xff\xfe\xfa\n",  # not UTF-8, no K_POINTS
        b"&control\n\x00\x01\x02\n/\n",  # binary
        b"",
    ],
)
def test_unreadable_input_leaves_the_summary_whole(tmp_path, content):
    output = tmp_path / "si.scf.out"
    output.write_bytes(SI_SCF.read_bytes())
    output.with_suffix(".in").write_bytes(content)
    assert k_mesh_of(output) is None
    system = rows(summarize(output), "Sistema")
    assert "Malha k" not in system
    assert system["k-pontos irredutíveis"].value == "29"


def test_mesh_of_a_directory_named_like_the_input(tmp_path):
    output = tmp_path / "si.scf.out"
    output.write_bytes(SI_SCF.read_bytes())
    (tmp_path / "si.scf.in").mkdir()
    assert k_mesh_of(output) is None


def test_to_text_has_one_block_per_section():
    text = to_text(summarize(AL_SCF))
    blocks = text.strip().split("\n\n")
    assert [block.splitlines()[0] for block in blocks] == [
        "GERAL",
        "SISTEMA",
        "RESULTADOS",
        "AVISOS E ERROS",
    ]
    assert "WALL" in text and "Concluído" in text
    assert "  Al  " in text  # the pseudopotential child is indented under its parent


@pytest.mark.parametrize(
    ("field", "seconds"),
    [
        ("1.88s", 1.88),
        ("1h10m", 4200),
        ("3h 4m", 11040),
        ("38m32.15s", 2312.15),
        ("40m 7.94s", 2407.94),
        (" 1d 3h54m", 100440),
        (" 3d23h54m", 345240),
    ],
)
def test_parse_qe_time(field, seconds):
    assert parse_qe_time(field) == pytest.approx(seconds)


def test_parse_qe_time_of_garbage():
    assert parse_qe_time("n/a") is None
    assert duration_text("n/a") == "n/a"


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (1.9, "1.90 s"),
        (59.99, "59.99 s"),
        (59.996, "1min 00s"),
        (125, "2min 05s"),
        (3725, "1h 02min 05s"),
        (4500.4, "1h 15min 00s"),
    ],
)
def test_format_duration(seconds, text):
    assert format_duration(seconds) == text


def test_number_and_clock_text():
    assert normalize_number("100.0000") == "100.0"
    assert normalize_number("0.0100") == "0.01"
    assert normalize_number("144.00") == "144.0"
    assert normalize_number("34") == "34"
    assert normalize_number("1.0E-05") == "1.0E-05"
    assert clock_text(" 7: 0: 9") == "7:00:09"
    assert clock_text("odd") == "odd"


# -- thermo_pw (spec 110 R2) ------------------------------------------------------------------
THERMO = FIXTURES / "qe71_ilite_thermo" / "scf-thermo.out"
THERMO_TITLES = [
    "Constantes elásticas",
    "Compliâncias",
    "Módulos elásticos (Voigt / Reuss / Hill)",
    "Velocidades do som (Hill)",
    "Debye",
]


def line_with(path, needle: str) -> int:
    return next(n for n, line in enumerate(path.read_text().splitlines(), 1) if needle in line)


def test_thermo_pw_output():
    summary = summarize(THERMO)
    assert summary.program == "THERMO_PW"
    assert titles(summary) == ["Geral", *THERMO_TITLES, "Avisos e erros"]
    assert rows(summary, "Geral")["Estado"].value == "Concluído"
    elastic = rows(summary, "Constantes elásticas")
    assert elastic["Íons"].value == "relaxados" and "Pressão estimada" not in elastic
    c_ij = elastic["C_ij (kbar)"]
    assert c_ij.matrix and [child.label for child in c_ij.children] == list("123456")
    first = c_ij.children[0]
    assert first.value.split() == [
        "2044.36369",
        "675.89544",
        "170.81207",
        "0.00000",
        "38.89403",
        "0.00000",
    ]
    assert first.line == line_with(THERMO, "2044.36369")
    assert c_ij.line == line_with(THERMO, "Elastic constants C_ij")
    s_ij = rows(summary, "Compliâncias")["S_ij (1/Mbar)"]
    assert s_ij.matrix and s_ij.children[0].value.split()[0] == "0.54818"
    moduli = rows(summary, "Módulos elásticos (Voigt / Reuss / Hill)")
    assert list(moduli) == ["Volumétrico B", "Young E", "Cisalhamento G", "Poisson ν"]
    bulk = moduli["Volumétrico B"]
    assert bulk.value == "806.96348 / 543.95505 / 675.45927 kbar (67.55 GPa)"
    assert bulk.line == line_with(THERMO, "675.45927")
    assert moduli["Poisson ν"].value == "0.25598 / 0.30032 / 0.27139"
    sound = rows(summary, "Velocidades do som (Hill)")
    assert sound["Compressional V_P"].value == "6391.530 m/s"
    assert sound["Volumétrica V_B"].value == "4885.489 m/s"
    assert sound["Cisalhamento V_G"].value == "3568.997 m/s"
    debye = rows(summary, "Debye")
    assert debye["Temperatura de Debye"].value == "457.482 K"
    assert debye["Temperatura de Debye aproximada"].value == "506.888 K"
    assert debye["Velocidade média do som"].value == "3544.333 m/s"
    zero = debye["Energia de ponto zero"]
    assert zero.value == "0.06193 Ry/célula · 81.30441 kJ/(N·mol)"
    # the table goes in steps of 3 K: the nearest row of each hundred, with its own T
    sampled = [label for label in debye if label.startswith("T = ")]
    assert sampled == [f"T = {t} K" for t in (100, 199, 301, 400, 499, 601, 700, 799)]
    assert debye["T = 100 K"].value == "Cv 200.160 · entropia 94.206 J/(K·N·mol)"
    assert debye["T = 100 K"].line is None
    assert "2044.36369" in to_text(summary)


def test_thermo_pw_without_the_thermal_file(tmp_path):
    shutil.copy(THERMO, tmp_path / "scf-thermo.out")
    debye = rows(summarize(tmp_path / "scf-thermo.out"), "Debye")
    assert list(debye) == [
        "Temperatura de Debye",
        "Temperatura de Debye aproximada",
        "Velocidade média do som",
    ]


def test_thermo_pw_with_a_thermal_file_of_another_format(tmp_path, caplog):
    folder = copy_fixture("qe71_ilite_thermo", tmp_path)
    (folder / "therm_files" / "output_therm.dat_debye.g1").write_text("not a table\n")
    debye = rows(summarize(folder / "scf-thermo.out"), "Debye")
    assert "Energia de ponto zero" not in debye and "Temperatura de Debye" in debye
    assert "file: cannot read the thermal table" in caplog.text


def test_thermo_pw_stopped_before_the_constants(tmp_path):
    text = THERMO.read_text()
    path = tmp_path / "cut.out"
    path.write_text(text[: text.index("Elastic constant     1    1")])
    assert titles(summarize(path)) == ["Geral", "Avisos e erros"]


def test_thermo_pw_from_lines_alone():
    summary = summarize_lines(THERMO.read_text().splitlines(keepends=True))
    assert titles(summary) == ["Geral", *THERMO_TITLES, "Avisos e erros"]
    assert "Energia de ponto zero" not in rows(summary, "Debye")
