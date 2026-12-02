"""The summary as Markdown (spec 110 R3): no Qt."""

from __future__ import annotations

from qe_studio.core.qe.summary import summarize
from qe_studio.core.qe.summary.markdown import save_summary, summary_markdown
from qe_studio.core.qe.summary.model import OutputSummary, SummaryRow, SummarySection

from conftest import FIXTURES, copy_fixture

THERMO = FIXTURES / "qe71_ilite_thermo" / "scf-thermo.out"
AL_SCF = FIXTURES / "al_bands" / "al.scf.out"


def test_the_thermo_pw_report():
    text = summary_markdown(summarize(THERMO), THERMO.name)
    assert text.startswith("# Resumo de scf-thermo.out\n\n## Geral\n")
    assert [line for line in text.splitlines() if line.startswith("## ")] == [
        "## Geral",
        "## Constantes elásticas",
        "## Compliâncias",
        "## Módulos elásticos (Voigt / Reuss / Hill)",
        "## Velocidades do som (Hill)",
        "## Debye",
        "## Avisos e erros",
    ]
    table = (
        "**C_ij (kbar)**\n"
        "\n"
        "| i \\ j | 1 | 2 | 3 | 4 | 5 | 6 |\n"
        "|---|---|---|---|---|---|---|\n"
        "| 1 | 2044.36369 | 675.89544 | 170.81207 | 0.00000 | 38.89403 | 0.00000 |\n"
        "| 2 | 682.56046 | 2437.51486 | 196.18313 | 0.00000 | -3.07954 | 0.00000 |\n"
        "| 3 | 173.71650 | 189.57381 | 695.01150 | 0.00000 | 16.03440 | 0.00000 |\n"
        "| 4 | 0.00000 | 0.00000 | 0.00000 | 152.19304 | 0.00000 | -7.00481 |\n"
        "| 5 | 35.45965 | -7.43185 | 19.03818 | 0.00000 | 123.51567 | 0.00000 |\n"
        "| 6 | 0.00000 | 0.00000 | 0.00000 | -8.38567 | 0.00000 | 698.06106 |\n"
        "\n"
        "- Íons: relaxados\n"
    )
    assert f"## Constantes elásticas\n\n{table}" in text
    assert "**S_ij (1/Mbar)**\n\n| i \\ j |" in text
    assert "- Volumétrico B: 806.96348 / 543.95505 / 675.45927 kbar (67.55 GPa)\n" in text
    assert "- T = 799 K: Cv 466.938 · entropia 900.735 J/(K·N·mol)\n" in text
    assert text.endswith("\n") and "\n\n\n" not in text


def test_a_pw_summary_is_lists_without_tables():
    text = summary_markdown(summarize(AL_SCF), AL_SCF.name)
    assert "- Programa: PWSCF 7.3.1\n" in text
    assert "|" not in text and "**" not in text
    assert "\n  - " in text  # the children of a row, nested
    assert "\n\n\n" not in text


def test_a_table_between_lists_keeps_its_blank_lines():
    matrix = SummaryRow("M", "1 × 2", children=(SummaryRow("1", "3.0 4.0"),), matrix=True)
    section = SummarySection("S", (SummaryRow("a", "b\nc"), matrix, SummaryRow("d", "e")))
    text = summary_markdown(OutputSummary(None, (section,)), "x")
    assert text == (
        "# Resumo de x\n\n## S\n\n- a: b c\n\n**M**\n\n| i \\ j | 1 | 2 |\n|---|---|---|\n"
        "| 1 | 3.0 | 4.0 |\n\n- d: e\n"
    )


def test_it_is_saved_beside_the_output_and_never_over_a_file(tmp_path):
    folder = copy_fixture("qe71_ilite_thermo", tmp_path)
    mine = folder / "scf-thermo_resumo.md"
    mine.write_text("my notes\n")
    second = save_summary(folder / "scf-thermo.out")
    third = save_summary(folder / "scf-thermo.out")
    assert (second.name, third.name) == ("scf-thermo_resumo_2.md", "scf-thermo_resumo_3.md")
    assert mine.read_text() == "my notes\n"
    assert second.read_text(encoding="utf-8").startswith("# Resumo de scf-thermo.out\n")
