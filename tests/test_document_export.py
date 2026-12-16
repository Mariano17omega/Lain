"""The export of a project (spec 146 R2–R8): what is written, where, and what a failure leaves."""

import re
import shutil
from datetime import date
from pathlib import Path

import pytest

from document_helpers import (
    MAKES_A_PDF,
    add_notes,
    add_wannier,
    fake_latex,
    ilite_project,
    needs_latex,
    run_export,
    selection,
    services,
    snapshot,
)
from qe_studio.core import cancel
from qe_studio.core.calculations.base import LoadError
from qe_studio.core.plotting.document import export, images
from qe_studio.core.plotting.document.drawing import Services
from qe_studio.core.plotting.document.export import NOTE_LIMIT, Outcome
from qe_studio.core.plotting.document.outline import FigureKey
from qe_studio.core.plotting.document.selection import Selection, TextKind
from qe_studio.core.plotting.document.target import check_target, publish
from qe_studio.core.plotting.plot_file import write_plot_file
from qe_studio.core.plotting.session import build_session, load_plot


@pytest.fixture
def root(tmp_path) -> Path:
    folder = tmp_path / "raiz"
    folder.mkdir()
    return folder


@pytest.fixture
def project(root) -> Path:
    found = ilite_project(root)
    add_notes(found)
    return found


@pytest.fixture
def state(tmp_path, root) -> Services:
    return services(root, tmp_path / "state")


@pytest.fixture
def chosen(project, state) -> Selection:
    """Everything the project has."""
    found = selection(project, state)
    found.set_all(True)
    return found


@pytest.fixture
def destination(tmp_path) -> Path:
    folder = tmp_path / "documentos"
    folder.mkdir()
    return folder


@pytest.fixture
def latex(tmp_path, monkeypatch) -> Path:
    """A ``pdflatex`` that always works."""
    program = fake_latex(tmp_path / "bin")
    monkeypatch.setattr(export, "find_latex", lambda: program)
    return program


def use_latex(monkeypatch, tmp_path, body: str) -> None:
    program = fake_latex(tmp_path / "bin", body)
    monkeypatch.setattr(export, "find_latex", lambda: program)


def names(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


def source(outcome: Outcome) -> str:
    assert outcome.folder is not None
    return (outcome.folder / "main.tex").read_text(encoding="utf-8")


# -- what is created -------------------------------------------------------------------------------
def test_only_the_three_things_and_nothing_in_the_project(
    project, chosen, state, destination, latex
):
    before = snapshot(project)
    outcome = run_export(chosen, state, destination / "ilita")
    assert outcome == Outcome(
        destination / "ilita",
        destination / "ilita/ilita.pdf",
        as_text=outcome.as_text,
    )
    assert names(destination) == ["ilita"]
    assert names(destination / "ilita") == ["Imagens", "ilita.pdf", "main.tex"]
    assert names(destination / "ilita/Imagens") == [
        "Bulk-1_bands-bands.pdf",
        "Bulk-2_PDOS-pdos.pdf",
        "Surfaces-001-O1-1_bands-bands.pdf",
        "Surfaces-001-O2-2_relax-relax.pdf",
        "Surfaces-001-celula.png",
    ]
    assert snapshot(project) == before


def test_the_paths_are_relative(chosen, state, destination, latex):
    tex = source(run_export(chosen, state, destination / "ilita"))
    assert re.findall(r"\\plotfigure\{([^}]*)\}", tex)[0] == "Imagens/Bulk-1_bands-bands.pdf"
    assert str(destination) not in tex


def test_captions_name_the_figure_its_formula_and_its_folder(chosen, state, destination, latex):
    tex = source(run_export(chosen, state, destination / "ilita")).replace(r"\allowbreak{}", "")
    assert r"{Estrutura de bandas de Al (Surfaces/001/O1/1\_bands)}" in tex
    assert r"{Densidade de estados projetada de Al8Si16K4O48H3CHg (Bulk/2\_PDOS)}" in tex
    assert r"{Estrutura de bandas (Bulk/1\_bands)}" in tex  # its output says no formula


def test_descriptions_and_methods_only_where_checked(chosen, state, destination, latex):
    tex = source(run_export(chosen, state, destination / "a"))
    assert tex.count(r"\figureheading{Descrição}") == 3  # bands, PDOS and relax: once each
    assert tex.count(r"\figureheading{Método}") == 3
    assert tex.count(r"\begin{thebibliography}") == 1
    for kind in TextKind:
        chosen.set_all_texts(kind, False)
    tex = source(run_export(chosen, state, destination / "b"))
    assert r"\figureheading{D" not in tex and r"\figureheading{M" not in tex
    assert "thebibliography" not in tex and r"\cite" not in tex


def test_a_note_comes_before_the_figures_of_its_folder(project, state, destination, latex):
    shutil.copy(project / "Bulk/notes.md", project / "Bulk/1_bands/notes.md")
    found = selection(project, state)
    found.set_all(True)
    tex = source(run_export(found, state, destination / "ilita"))
    title, note = tex.index(r"\section{1\_"), tex.index("Custo de 50", tex.index(r"\section{1\_"))
    assert title < note < tex.index(r"\plotfigure{")


def test_only_notes_make_a_document(project, chosen, state, destination, latex):
    chosen.set_all(False)
    chosen.set_all_notes(True)
    outcome = run_export(chosen, state, destination / "ilita")
    assert names(destination / "ilita") == ["Imagens", "ilita.pdf", "main.tex"]
    assert r"\plotfigure{" not in source(outcome).split(r"\begin{document}")[1]


def test_the_saved_settings_of_the_figure_are_used(project, chosen, state, destination, latex):
    key = FigureKey(project / "Surfaces/001/O1/1_bands", "bands")
    result, dataset = load_plot(_target(key, state), state.sniff)
    session, _w = build_session(
        result, dataset, state.config, (None, []), state.memory, stores=state.stores
    )
    session.params.figure_width = 3.0
    write_plot_file(key.folder, "bands", session.params)
    chosen.set_all(False)
    chosen.set_figure(key, True)
    run_export(chosen, state, destination / "a")
    image = (destination / "a/Imagens/Surfaces-001-O1-1_bands-bands.pdf").read_bytes()
    assert b"/MediaBox [ 0 0 216 " in image  # 3 in at 72 pt

    session.params.figure_width = 5.0  # an open tab, its edit not written yet
    open_now = Services(
        state.config, state.sniff, state.memory, state.stores, {key: session.copy()}
    )
    run_export(chosen, open_now, destination / "b")
    image = (destination / "b/Imagens/Surfaces-001-O1-1_bands-bands.pdf").read_bytes()
    assert b"/MediaBox [ 0 0 360 " in image


def _target(key: FigureKey, state: Services):
    from qe_studio.core.detection import FolderTarget

    return FolderTarget(key.folder, key.kind, state.sniff, state.memory)


def test_two_folders_that_differ_only_in_signs_keep_two_images(tmp_path):
    folder = images.ImageFolder(tmp_path / "work", tmp_path)
    found = [
        folder.new(tmp_path / name, "bands", ".pdf") for name in ("50%", "50&", "50_", "ÁB", "ab")
    ]
    assert found == [
        "Imagens/50-bands.pdf",
        "Imagens/50-bands_2.pdf",
        "Imagens/50-bands_3.pdf",
        "Imagens/AB-bands.pdf",
        "Imagens/ab-bands_2.pdf",
    ]


# -- the destination -------------------------------------------------------------------------------
def test_a_destination_inside_the_simulations_is_refused(root, project, tmp_path):
    inside = "Escolha uma pasta fora das simulações: ilita/ ali seria o próprio projeto."
    assert check_target(root, project, root).error == inside
    assert check_target(project / "Bulk", project, root).error == inside
    (tmp_path / "atalho").symlink_to(project)
    assert check_target(tmp_path / "atalho", project, root).error == inside


def test_a_folder_that_is_the_root_or_holds_it_is_refused(tmp_path):
    root = tmp_path / "ilita/runs"
    project = root / "ilita"
    project.mkdir(parents=True)
    assert check_target(tmp_path, project, root).error  # ``ilita/`` there holds every simulation


def test_a_free_destination_and_a_taken_one(root, project, destination):
    assert check_target(destination, project, root).folder == destination / "ilita"
    (destination / "ilita").mkdir()
    (destination / "ilita_2").write_text("")
    target = check_target(destination, project, root)
    assert (target.exists, target.other) == (True, destination / "ilita_3")


def test_a_missing_or_closed_destination(root, project, destination):
    assert "não encontrada" in check_target(destination / "x", project, root).error
    destination.chmod(0o500)
    try:
        assert "Sem permissão" in check_target(destination, project, root).error
    finally:
        destination.chmod(0o700)


def test_replacing_keeps_the_other_files(chosen, state, destination, latex):
    old = destination / "ilita"
    (old / "Imagens").mkdir(parents=True)
    for name in ("minhas contas.txt", "main.tex", "Imagens/foto.png", "ilita.pdf"):
        (old / name).write_text("meu")
    run_export(chosen, state, old, replace=True)
    assert (old / "minhas contas.txt").read_text() == "meu"
    assert (old / "Imagens/foto.png").read_text() == "meu"
    assert (old / "main.tex").read_text().startswith(r"\documentclass")
    assert (old / "ilita.pdf").read_bytes().startswith(b"%PDF")
    assert names(destination) == ["ilita"]


def test_the_second_folder_leaves_the_first_alone(chosen, state, destination, latex):
    (destination / "ilita").mkdir()
    (destination / "ilita/main.tex").write_text("meu")
    outcome = run_export(chosen, state, destination / "ilita_2")
    assert outcome.pdf == destination / "ilita_2/ilita.pdf"
    assert (destination / "ilita/main.tex").read_text() == "meu"


def test_a_folder_that_appeared_meanwhile_is_not_replaced(tmp_path, destination):
    (tmp_path / "a").write_text("novo")
    (destination / "p").mkdir()  # empty: ``rename`` alone would take its place
    assert publish({"a": tmp_path / "a"}, destination / "p", replace=False) == destination / "p_2"
    assert names(destination / "p") == []


def test_a_copy_that_fails_leaves_the_destination_as_it_was(tmp_path, destination):
    (tmp_path / "a").write_text("novo")
    (destination / "p").mkdir()
    (destination / "p/a").write_text("velho")
    files = {"a": tmp_path / "a", "b": tmp_path / "missing"}
    with pytest.raises(OSError, match="missing"):
        publish(files, destination / "p", replace=True)
    with pytest.raises(OSError, match="missing"):
        publish(files, destination / "q", replace=False)
    assert names(destination) == ["p"] and (destination / "p/a").read_text() == "velho"


# -- progress, failures and cancellation -----------------------------------------------------------
def test_the_progress(chosen, state, destination, latex):
    said = []
    run_export(chosen, state, destination / "ilita", report=lambda *step: said.append(step))
    assert said == [
        ("Desenhando 1 de 4…", 0, 4),
        ("Desenhando 2 de 4…", 1, 4),
        ("Desenhando 3 de 4…", 2, 4),
        ("Desenhando 4 de 4…", 3, 4),
        ("Gerando o PDF…", 0, 0),
    ]


def test_a_broken_figure_is_reported_and_the_others_come_out(
    project, chosen, state, destination, latex
):
    for path in (project / "Bulk/2_PDOS").rglob("*pdos_atm*"):
        path.write_text("lixo")
    (project / "Surfaces/001/O2/2_relax").rename(project / "Surfaces/001/O2/sumiu")
    outcome = run_export(chosen, state, destination / "ilita")
    where = [problem.where for problem in outcome.left_out]
    assert where == [
        "Densidade de estados projetada (Bulk/2_PDOS)",
        "Otimização estrutural (Surfaces/001/O2/2_relax)",
    ]
    assert all(problem.reason for problem in outcome.left_out)
    tex = source(outcome)
    assert tex.count(r"\plotfigure{Imagens") == 2
    assert "2_relax" not in tex.replace(r"\_", "_")  # no title without content


def test_nothing_is_created_when_no_figure_can_be_drawn(
    chosen, state, destination, latex, monkeypatch
):
    def broken(*_args):
        raise LoadError("sem dados")

    monkeypatch.setattr(export, "draw_figure", broken)
    outcome = run_export(chosen, state, destination / "ilita")
    assert outcome.folder is None and {p.reason for p in outcome.left_out} == {"sem dados"}
    assert names(destination) == []


@pytest.mark.parametrize("step", [0, 2, 4])  # the first figure, one in the middle, the PDF
def test_cancelling_leaves_nothing(chosen, state, destination, latex, step, tmp_path, monkeypatch):
    monkeypatch.setattr(export.tempfile, "tempdir", str(tmp_path / "temp"))
    (tmp_path / "temp").mkdir()

    class Token:
        cancelled = False

    steps = []

    def report(*said):
        steps.append(said)
        Token.cancelled = len(steps) > step

    with cancel.bind(Token()), pytest.raises(cancel.Cancelled):
        run_export(chosen, state, destination / "ilita", report=report)
    assert names(destination) == [] and names(tmp_path / "temp") == []


def test_without_latex(chosen, state, destination, monkeypatch):
    monkeypatch.setattr(export, "find_latex", lambda: None)
    outcome = run_export(chosen, state, destination / "ilita")
    assert outcome.no_latex and outcome.pdf is None and outcome.latex_error is None
    assert names(destination / "ilita") == ["Imagens", "main.tex"]


def test_when_latex_fails_the_source_and_its_log_stay(
    chosen, state, destination, monkeypatch, tmp_path
):
    use_latex(monkeypatch, tmp_path, "echo './main.tex:3: Boom.'; echo tudo > main.log; exit 1")
    outcome = run_export(chosen, state, destination / "ilita")
    assert outcome.latex_error is not None
    assert (outcome.latex_error.text, outcome.latex_error.line) == ("Boom.", 3)
    assert outcome.pdf is None and not outcome.old_pdf
    assert names(destination / "ilita") == ["Imagens", "main.log", "main.tex"]
    assert "$E_g" in source(outcome)  # the notes were not to blame: they stay as they are


def test_the_pdf_of_the_previous_export_is_named_as_such(chosen, state, destination, monkeypatch):
    monkeypatch.setattr(export, "find_latex", lambda: None)
    (destination / "ilita").mkdir()
    (destination / "ilita/ilita.pdf").write_text("velho")
    outcome = run_export(chosen, state, destination / "ilita", replace=True)
    assert outcome.old_pdf and outcome.pdf == destination / "ilita/ilita.pdf"
    assert outcome.pdf.read_text() == "velho"


# -- the notes -------------------------------------------------------------------------------------
def test_what_came_out_as_text_is_reported(chosen, state, destination, latex):
    outcome = run_export(chosen, state, destination / "ilita")
    (problem,) = outcome.as_text
    assert problem.where == "Bulk/notes.md"
    assert r"$\frac{a$" in problem.reason and r"\input" in problem.reason


def test_a_formula_that_stops_latex_goes_as_text_in_its_note_only(
    project, state, destination, monkeypatch, tmp_path
):
    """``x^a^b`` passes the check of the names and stops LaTeX: that note is written again."""
    (project / "Bulk/notes.md").write_text("potência $x^a^b$ e $y^2$", encoding="utf-8")
    body = (
        "line=$(grep -n 'x^a^b' main.tex | grep -v texttt | cut -d: -f1); "
        'if [ -n "$line" ]; then echo "./main.tex:$line: Double superscript."; exit 1; fi; '
        + MAKES_A_PDF
    )
    use_latex(monkeypatch, tmp_path, body)
    found = selection(project, state)
    found.set_all(True)
    outcome = run_export(found, state, destination / "ilita")
    assert outcome.latex_error is None and outcome.pdf is not None
    assert [(p.where, p.reason) for p in outcome.as_text] == [
        ("Bulk/notes.md", "saiu como texto: $x^a^b$; $y^2$")
    ]
    assert "$E_g = E_c - E_v$" in source(outcome)  # the other note keeps its formulas


def test_notes_that_cannot_be_read_are_left_out(project, state, destination, latex, tmp_path):
    (tmp_path / "segredo.md").write_text("fora do projeto")
    (project / "Bulk/notes.md").unlink()
    (project / "Bulk/notes.md").symlink_to(tmp_path / "segredo.md")
    (project / "Surfaces/001/notes.md").write_text("x" * (NOTE_LIMIT + 1))
    found = selection(project, state)
    found.set_all(True)
    outcome = run_export(found, state, destination / "ilita")
    assert [(p.where, p.reason) for p in outcome.left_out] == [
        ("Bulk/notes.md", "é um link para fora do projeto"),
        ("Surfaces/001/notes.md", "passa de 1 MB"),
    ]
    assert "fora do projeto" not in source(outcome)


def test_the_pictures_of_a_note_come_from_the_project_and_are_checked(tmp_path):
    from PIL import Image

    project = tmp_path / "p"
    (project / "a").mkdir(parents=True)
    Image.new("RGB", (4, 4)).save(project / "a/uma foto.jpg")
    Image.new("RGB", (4, 4)).save(tmp_path / "fora.png")
    (project / "cortada.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 40)
    (project / "doc.pdf").write_bytes(b"%PDF-1.5 x")
    folder = images.ImageFolder(tmp_path / "work", project)
    assert folder.copy(project / "a", "uma%20foto.jpg") == "Imagens/a-uma_foto.jpg"
    assert folder.copy(project, "a/uma foto.jpg") == "Imagens/a-uma_foto.jpg"  # once
    assert folder.copy(project / "a", "../doc.pdf") == "Imagens/a-doc.pdf"
    for address in (
        "../fora.png",
        "../../fora.png",
        str(tmp_path / "fora.png"),
        "cortada.png",
        "nada.png",
        "http://x/y.png",
        "data:image/png;base64,AA",
        "x\x00.png",
        "",
        ".",
    ):
        assert folder.copy(project, address) is None, address


# -- the real thing --------------------------------------------------------------------------------
@needs_latex
def test_a_whole_project_compiles(project, state, destination):
    add_wannier(project)
    strange = project / "50%_Al & O#1/a/b/c/d/e/f/g"
    strange.parent.mkdir(parents=True)
    (project / "Bulk/1_bands").rename(strange)
    found = selection(project, state)
    found.set_all(True)
    for kind in TextKind:
        found.set_all_texts(kind, True)
    outcome = run_export(found, state, destination / "ilita")
    assert outcome.latex_error is None and outcome.left_out == ()
    assert outcome.pdf is not None and outcome.pdf.stat().st_size > 100_000
    assert names(destination / "ilita") == ["Imagens", "ilita.pdf", "main.tex"]
    tex = source(outcome).replace(r"\allowbreak{}", "")
    assert r"\chapter{50\%\_Al \& O\#1}" in tex and r"\subparagraph{e/f/g}" in tex
    # every reference has its place, and every place is one
    labels = re.findall(r"\\label\{(eq:[^}]+)\}", tex)
    for line in tex.splitlines():
        if line.startswith(r"\plotfigure{"):
            labels += re.findall(r"\{(fig:[^}]+)\}", line)
    assert len(labels) == len(set(labels))
    assert set(re.findall(r"\\(?:eq)?ref\{([^}]+)\}", tex)) <= set(labels)
    cited = {key for keys in re.findall(r"\\cite\{([^}]+)\}", tex) for key in keys.split(",")}
    assert cited == set(re.findall(r"\\bibitem\{([^}]+)\}", tex))


@needs_latex
def test_the_exported_folder_compiles_somewhere_else(chosen, state, destination, tmp_path):
    from qe_studio.core.plotting.document.latex import compile_pdf, find_latex

    run_export(chosen, state, destination / "ilita")
    other = tmp_path / "outro computador"
    shutil.copytree(destination / "ilita", other)
    program = find_latex()
    assert program is not None and compile_pdf(program, other) is None


def test_the_date_of_the_cover(chosen, state, destination, latex):
    from qe_studio.core.plotting.document.export import Request, export_project

    request = Request.of(chosen, destination / "ilita")
    assert request.when == date.today()
    outcome = export_project(request, state, lambda *_a: None)
    assert str(date.today().year) in source(outcome)
