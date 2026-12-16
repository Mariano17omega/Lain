"""Names and Unicode in LaTeX (spec 146 R3): a folder's name comes out as it is on disk."""

from datetime import date

import pytest

from document_helpers import compiled, needs_latex
from qe_studio.core.plotting.document.formulas import _COMMANDS, checked_formula
from qe_studio.core.plotting.document.tex import Document, long_date
from qe_studio.core.plotting.document.text import (
    MATH,
    SUBSCRIPTS,
    SUPERSCRIPTS,
    declarations,
    latex_path,
    latex_text,
)


def document() -> Document:
    return Document("50%_Al & O#1", date(2026, 12, 12))


@pytest.mark.parametrize(
    ("text", "tex"),
    [
        ("50%_Al & O#1", r"50\%\_Al \& O\#1"),
        ("a\\b{c}$d$^e~f", r"a\textbackslash{}b\{c\}\$d\$\textasciicircum{}e\textasciitilde{}f"),
        ("[O 2s]", "{[}O 2s{]}"),  # after a line break, ``[`` would open its argument
        ("a--b", "a-{}-b"),  # two hyphens, not a dash
        ("a\x00b\tc", "a b c"),
        ("a\u200bb", "ab"),
    ],
)
def test_plain_text(text, tex):
    assert latex_text(text) == tex


def test_a_path_may_break_after_its_signs():
    assert latex_path("a/b_c") == r"a/\allowbreak{}b\_\allowbreak{}c"


def test_only_the_characters_used_are_declared():
    assert declarations("açúcar e ção") == []
    assert declarations("κ e κ") == [r"\DeclareUnicodeCharacter{03BA}{\ensuremath{\kappa}}"]


def test_an_unknown_character_comes_out_as_its_code():
    (line,) = declarations("中")
    assert line == r"\DeclareUnicodeCharacter{4E2D}{[U+4E2D]}"


def test_the_date_is_written_in_words():
    assert long_date(date(2026, 3, 1)) == "1 de março de 2026"


@needs_latex
def test_every_character_and_a_hostile_name_compile(tmp_path):
    doc = document()
    for level in range(8):
        doc.heading(level, "50%_Al & O#1 \\input{x} $ ^ ~ κ_L [a] “b” 中文 😀")
    doc.add(latex_text(" ".join([*MATH, *SUPERSCRIPTS, *SUBSCRIPTS])))
    doc.add(latex_text("M̄ é ã ñ ß Å µ ─│├└ • … – — ´ ¨ ° ª"))
    assert compiled(doc, tmp_path) is None


@needs_latex
def test_every_command_a_formula_may_use_exists(tmp_path):
    """A name in the list that LaTeX does not know would stop the PDF."""
    doc = document()
    names = sorted(_COMMANDS - {"begin", "end", "left", "right", "middle", "hline"})
    body = "\n".join(
        rf"\ifdefined\{name}\else\PackageError{{lain}}{{no {name}}}{{}}\fi" for name in names
    )
    doc.add(body)
    assert compiled(doc, tmp_path) is None


@pytest.mark.parametrize(
    "formula",
    [
        r"E_g = E_c - E_v",
        r"\frac{a}{b}",
        r"\left( \frac{a}{b} \right)",
        r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}",
        r"50\,\%",
        r"\text{máximo em } \mu",
        "κ = 10⁻⁶ Å²",
    ],
)
def test_formulas_of_mathematics_pass(formula):
    assert checked_formula(formula) is not None


@pytest.mark.parametrize(
    "formula",
    [
        r"\input{/etc/passwd}",
        r"\write18{ls}",
        r"\def\a{b}",
        r"\csname input\endcsname",
        r"\catcode`\%=12",
        r"^^5cinput{x}",
        r"\begin{filecontents}{x}\end{filecontents}",
        r"\frac{a",
        r"a}",
        r"\left( a",
        r"\right) a \left(",
        r"a % b",
        r"a & b",
        r"a # b",
        r"\begin{array}{c} a",
        "a\\",
        "中",
        "",
    ],
)
def test_what_is_not_mathematics_or_does_not_close_is_refused(formula):
    assert checked_formula(formula) is None


def test_whole_environments_fit_inside_a_formula():
    found = checked_formula("\\begin{align*}\na &= b \\\\\n\nc &= d\n\\end{align*}")
    assert found == "\\begin{aligned}\na &= b \\\\\nc &= d\n\\end{aligned}"
