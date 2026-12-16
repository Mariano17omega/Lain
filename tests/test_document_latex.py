"""Running ``pdflatex`` (spec 146 R2, R6): where it is, how many times, its first error."""

import os
import threading
import time
from pathlib import Path

import pytest

from document_helpers import fake_latex
from qe_studio.core import cancel
from qe_studio.core.plotting.document import latex
from qe_studio.core.plotting.document.latex import MAX_RUNS, compile_pdf, find_latex, first_error


def runs(program: Path) -> list[str]:
    return (program.parent / "calls.txt").read_text().splitlines()


def test_found_on_the_path_first(tmp_path, monkeypatch):
    program = fake_latex(tmp_path / "bin")
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    assert find_latex() == program


def test_found_in_tinytex_without_the_path_of_the_terminal(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    monkeypatch.setattr(latex.sys, "platform", "linux")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    program = fake_latex(tmp_path / ".TinyTeX/bin/x86_64-linux")
    assert find_latex() == program


def test_the_newest_tex_live_wins_and_nothing_is_an_answer(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(latex, "_places", lambda: [(tmp_path / "texlive", "*/bin/*/")])
    assert find_latex() is None
    fake_latex(tmp_path / "texlive/2022/bin/x86_64-linux")
    newest = fake_latex(tmp_path / "texlive/2025/bin/x86_64-linux")
    assert find_latex() == newest


def test_it_runs_until_the_contents_settle(tmp_path):
    body = (
        'n=$(wc -l < "$(dirname "$0")/calls.txt"); '
        "[ $n -lt 3 ] && echo $n > main.toc; printf x > main.pdf"
    )
    program = fake_latex(tmp_path / "bin", body)
    (tmp_path / "work").mkdir()
    assert compile_pdf(program, tmp_path / "work") is None
    assert len(runs(program)) == 3
    assert "-no-shell-escape" in runs(program)[0] and "-halt-on-error" in runs(program)[0]


def test_it_stops_when_they_never_settle(tmp_path):
    body = 'wc -l < "$(dirname "$0")/calls.txt" > main.toc; printf x > main.pdf'
    program = fake_latex(tmp_path / "bin", body)
    assert compile_pdf(program, tmp_path) is None
    assert len(runs(program)) == MAX_RUNS


def test_the_first_error_and_its_line(tmp_path):
    body = "echo './main.tex:42: Undefined control sequence.'; echo 'l.42 \\\\x'; exit 1"
    error = compile_pdf(fake_latex(tmp_path / "bin", body), tmp_path)
    assert error is not None
    assert (error.text, error.line) == ("Undefined control sequence.", 42)


@pytest.mark.parametrize(
    ("output", "text", "line"),
    [
        (
            "./main.tex:7: LaTeX Error: File `x.sty' not found.",
            "LaTeX Error: File `x.sty' not found.",
            7,
        ),
        (
            "./main.aux:3: Missing $ inserted.",
            "Missing $ inserted.",
            None,
        ),  # a line of another file
        ("! Emergency stop.\nmore", "Emergency stop.", None),
        ("only\nwords  \n\n", "words", None),
        ("", "O pdflatex parou sem dizer por quê", None),
    ],
)
def test_reading_the_error(output, text, line):
    error = first_error(output)
    assert (error.text, error.line) == (text, line)


def test_a_program_that_cannot_run_or_takes_too_long(tmp_path, monkeypatch):
    error = compile_pdf(tmp_path / "nothing", tmp_path)
    assert error is not None and not error.ran
    monkeypatch.setattr(latex, "TIMEOUT_S", 0.3)
    error = compile_pdf(fake_latex(tmp_path / "bin", "exec sleep 30"), tmp_path)
    assert error is not None and not error.ran and "0.3 s" in error.text


def test_a_pdf_that_was_not_made_is_an_error(tmp_path):
    assert compile_pdf(fake_latex(tmp_path / "bin", "true"), tmp_path) is not None


def test_cancelling_kills_it(tmp_path):
    class Token:
        cancelled = False

    token, raised = Token(), []
    program = fake_latex(tmp_path / "bin", "echo $$ > pid; exec sleep 30")

    def work():
        with cancel.bind(token):
            try:
                compile_pdf(program, tmp_path)
            except cancel.Cancelled:
                raised.append(True)

    thread = threading.Thread(target=work)
    thread.start()
    deadline = time.monotonic() + 10
    while not ((tmp_path / "pid").exists() and (tmp_path / "pid").read_text().strip()):
        assert time.monotonic() < deadline
        time.sleep(0.02)
    token.cancelled = True
    thread.join(10)
    assert raised == [True]
    with pytest.raises(ProcessLookupError):
        os.kill(int((tmp_path / "pid").read_text()), 0)
