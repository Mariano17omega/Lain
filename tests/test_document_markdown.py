"""The user's ``notes.md`` in LaTeX (spec 146 R7)."""

from datetime import date

from hypothesis import given, settings
from hypothesis import strategies as st

from document_helpers import BROKEN_NOTE, NOTE, compiled, needs_latex
from qe_studio.core.plotting.document.markdown import own_markdown, user_markdown
from qe_studio.core.plotting.document.tex import Document


def no_image(_address: str) -> None:
    return None


def tex_of(source: str) -> str:
    return user_markdown(source, no_image).tex


def test_each_line_of_a_note_stays_a_line():
    tex = tex_of("Funcional: PBE\n[O 2s] fora da janela\n* não é uma lista? é")
    first, second, *_rest = tex.split("\n")
    assert first == "Funcional: PBE\\\\{}"  # the braces: ``[`` would be read as its argument
    assert second.startswith("{[}O 2s{]} fora da janela")


def test_titles_are_bold_text_not_sections():
    tex = tex_of("# Um\n## Dois\n### Três")
    assert r"\notetitle{Um}" in tex and r"\notesubtitle{Dois}" in tex
    assert r"\notesmalltitle{Três}" in tex
    assert "section" not in tex and "chapter" not in tex


def test_lists_tables_code_and_links():
    tex = tex_of(NOTE + "\n[site](https://a.b/c_d?x=1%20#f) e [local](../x.md)\n")
    assert r"\begin{itemize}" in tex and r"\begin{longtable}{lr}" in tex
    assert r"\textbf{Átomo} & \textbf{Carga} \tabularnewline" in tex
    assert r"\begin{notecode}" in tex and r"ecutwfc\ =\ 60\_0" in tex
    assert r"\href{https://a.b/c_d?x=1\%20\#f}{site}" in tex
    assert "e local" in tex  # a file of the disk is no link of the PDF


def test_formulas_go_in_and_money_does_not():
    tex = tex_of("O gap é $E_g$ e custa $5 e $6\n\n$$\nx^2\n$$")
    assert "$E_g$" in tex and r"\$5 e \$6" in tex
    assert "\\[\nx^2\n\\]" in tex


def test_a_refused_formula_is_text_and_is_reported():
    rendered = user_markdown(BROKEN_NOTE, no_image)
    assert rendered.refused == [r"\frac{a", r"\input{/etc/passwd}"]
    assert r"\input" not in rendered.tex
    assert r"\textbackslash{}input" in rendered.tex


def test_every_formula_as_text_when_latex_stopped_there():
    rendered = user_markdown("certo $a^2$ e $$b$$", no_image, formulas=False)
    assert rendered.refused == ["a^2", "b"]
    assert r"\texttt{\$a" in rendered.tex


def test_html_is_text():
    assert tex_of("<b>html</b> <script>x</script>").startswith("<b>html</b> <script>")


def test_a_picture_is_placed_or_named():
    found = user_markdown("![a célula](c.png)\n![](http://x/y.svg)", {"c.png": "Imagens/c.png"}.get)
    assert r"\noteimage{Imagens/c.png}{a célula}" in found.tex
    assert found.missing_images == ["http://x/y.svg"]


def test_the_ready_texts_join_their_lines():
    assert own_markdown("uma\nfrase") == "uma\nfrase\n"


@needs_latex
def test_the_notes_compile(tmp_path):
    doc = Document("Notas", date(2026, 12, 12))
    deep = "\n".join("  " * n + "- nível" for n in range(9))
    for number, text in enumerate(
        (NOTE, BROKEN_NOTE, deep, "1. a\n2. b\n\n7) c", "> a\n> > b", "")
    ):
        doc.heading(0, f"nota {number}")
        doc.add(tex_of(text), str(number))
    assert compiled(doc, tmp_path) is None


@settings(max_examples=60)
@given(st.text(alphabet="ab \n\t#*_`$[]()!<>|-+=\\{}&%^~1.:\"'é", max_size=80))
def test_any_note_becomes_balanced_latex(source):
    """Whatever is typed, the braces close: LaTeX errors stay inside the note that has them."""
    tex = tex_of(source)
    depth = 0
    previous = ""
    for char in tex:
        if previous != "\\":
            depth += (char == "{") - (char == "}")
        previous = "" if previous == "\\" else char
        assert depth >= 0
    assert depth == 0
    assert tex.count("\\begin{") == tex.count("\\end{")
