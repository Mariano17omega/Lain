"""Spec 146 R1, R2, R6: the "Exportar projeto" window, with a ``pdflatex`` that is a script."""

import logging
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QMessageBox

from document_helpers import add_notes, fake_latex, ilite_project, snapshot
from grid_helpers import show_folder
from qe_studio.core.config import LoadedConfig, parse_config
from qe_studio.core.plotting.document import export
from qe_studio.core.plotting.document.outline import FigureKey
from qe_studio.core.plotting.document.selection import TextKind
from qe_studio.ui import shutdown
from qe_studio.ui.dialogs.project_export import ReplaceChoice, replace, tree
from qe_studio.ui.tools import project_export_controller as controller_module
from qe_studio.ui.tools.project_export_controller import CANCELLED, SETTING

WAIT = 20_000
CHECKED, UNCHECKED = Qt.CheckState.Checked, Qt.CheckState.Unchecked
PARTIAL = Qt.CheckState.PartiallyChecked


@pytest.fixture
def project(tmp_path) -> Path:
    found = ilite_project(tmp_path / "raiz")
    add_notes(found)
    (tmp_path / "raiz/outro/vazia").mkdir(parents=True)
    return found


@pytest.fixture
def destination(tmp_path) -> Path:
    folder = tmp_path / "documentos"
    folder.mkdir()
    return folder


@pytest.fixture
def latex(tmp_path, monkeypatch) -> Path:
    return use_latex(monkeypatch, fake_latex(tmp_path / "bin"))


def use_latex(monkeypatch, program: Path | None) -> Path | None:
    for module in (export, controller_module):
        monkeypatch.setattr(module, "find_latex", lambda: program)
    return program


@pytest.fixture
def window(qtbot, project, window_factory, latex):
    config = parse_config({"paths": {"local_root": str(project.parent)}})
    made = window_factory(LoadedConfig(config, None))
    qtbot.waitUntil(lambda: "ilita" in made.project.names, timeout=WAIT)
    return made


def opened(qtbot, window, destination: Path | None = None):
    controller = window.project_export
    with qtbot.waitSignal(controller.read, timeout=WAIT):
        window._actions["project.export"].trigger()
    dialog = controller.dialog
    assert dialog is not None
    if destination is not None:
        with qtbot.waitSignal(controller.checked, timeout=WAIT):
            dialog.choices.folder_chosen.emit(destination)
    return dialog


def exported(qtbot, window, dialog):
    with qtbot.waitSignal(window.project_export.finished, timeout=WAIT) as done:
        qtbot.mouseClick(dialog.export_button, Qt.MouseButton.LeftButton)
    return done.args[0]


def row(dialog, *path: str):
    """The row at ``path`` (the texts of the first column, from the project down)."""
    found = dialog.choices.tree.topLevelItem(0)
    assert found.text(0) == path[0]
    for name in path[1:]:
        found = next(
            found.child(i) for i in range(found.childCount()) if found.child(i).text(0) == name
        )
    return found


def check(dialog, *path: str, column: int = tree.NAME, on: bool = True) -> None:
    row(dialog, *path).setCheckState(column, CHECKED if on else UNCHECKED)


def shown(dialog) -> list[str]:
    """The lines of the last page."""
    page = dialog.outcome
    labels = [page.lines.itemAt(i).widget() for i in range(page.lines.count())]
    return [page.title.text(), *(label.text() for label in labels if label is not None)]


BULK_BANDS = ("ilita", "Bulk", "1_bands", "Estrutura de bandas")
PDOS = ("ilita", "Bulk", "2_PDOS", "Densidade de estados projetada")
O1_BANDS = ("ilita", "Surfaces", "001", "O1", "1_bands", "Estrutura de bandas")


# -- the window ------------------------------------------------------------------------------------
def test_the_action_is_off_without_projects(qtbot, window_factory, tmp_path):
    (tmp_path / "vazia").mkdir()
    config = parse_config({"paths": {"local_root": str(tmp_path / "vazia")}})
    window = window_factory(LoadedConfig(config, None))
    with qtbot.waitSignal(window.project.listed, timeout=WAIT):
        window.project.reload()
    action = window._actions["project.export"]
    assert not action.isEnabled() and action.toolTip() == "Não há projetos para exportar"


def test_it_opens_once_on_the_selected_project(qtbot, window):
    window.project.switch("ilita")
    dialog = opened(qtbot, window)
    assert not dialog.isModal()
    assert dialog.choices.projects.currentText() == "ilita"
    window._actions["project.export"].trigger()
    assert window.project_export.dialog is dialog


def test_in_all_projects_it_opens_on_the_project_of_the_open_folder(qtbot, window, project):
    show_folder(qtbot, window, project.parent / "outro")
    dialog = opened(qtbot, window)
    assert dialog.choices.projects.currentText() == "outro"
    assert dialog.choices.status.text() == "Nenhuma figura nem nota neste projeto"
    assert not dialog.export_button.isEnabled()
    with qtbot.waitSignal(window.project_export.read, timeout=WAIT):
        dialog.choices.projects.textActivated.emit("ilita")
    assert row(dialog, "ilita").childCount() == 2


def test_the_tree_shows_folders_notes_and_figures(qtbot, window):
    dialog = opened(qtbot, window)
    figure = row(dialog, *BULK_BANDS)
    assert figure.text(tree.STATE) == "não gerada"
    assert figure.checkState(tree.NAME) is UNCHECKED  # nothing was generated yet
    assert figure.data(tree.METHOD, Qt.ItemDataRole.CheckStateRole) is None
    assert row(dialog, "ilita", "Bulk", "Notas").checkState(tree.NAME) is CHECKED
    assert dialog.summary.text() == "2 notas"


def test_checking_a_folder_and_one_of_its_figures(qtbot, window):
    dialog = opened(qtbot, window)
    check(dialog, "ilita", "Bulk")
    assert row(dialog, *PDOS).checkState(tree.NAME) is CHECKED
    assert row(dialog, "ilita").checkState(tree.NAME) is PARTIAL
    check(dialog, *PDOS, on=False)
    assert row(dialog, "ilita", "Bulk").checkState(tree.NAME) is PARTIAL
    assert dialog.summary.text() == "1 figura · 2 notas"
    qtbot.mouseClick(dialog.choices.check_all, Qt.MouseButton.LeftButton)
    assert row(dialog, "ilita").checkState(tree.NAME) is CHECKED
    qtbot.mouseClick(dialog.choices.uncheck_all, Qt.MouseButton.LeftButton)
    assert dialog.summary.text() == "" and dialog.choices.missing


def test_the_texts_start_in_the_first_of_each_type(qtbot, window):
    dialog = opened(qtbot, window)
    qtbot.mouseClick(dialog.choices.check_all, Qt.MouseButton.LeftButton)
    for column in (tree.DESCRIPTION, tree.METHOD):
        assert row(dialog, *BULK_BANDS).checkState(column) is CHECKED
        assert row(dialog, *O1_BANDS).checkState(column) is UNCHECKED
    boxes = dialog.choices.texts
    assert boxes[TextKind.METHOD].checkState() is PARTIAL
    boxes[TextKind.METHOD].click()  # a box in between turns them all on
    assert row(dialog, *O1_BANDS).checkState(tree.METHOD) is CHECKED
    assert row(dialog, *O1_BANDS).checkState(tree.DESCRIPTION) is UNCHECKED
    boxes[TextKind.METHOD].click()
    assert row(dialog, *BULK_BANDS).checkState(tree.METHOD) is UNCHECKED
    check(dialog, *O1_BANDS, column=tree.METHOD)
    assert boxes[TextKind.METHOD].checkState() is PARTIAL


def test_the_notes_box(qtbot, window):
    dialog = opened(qtbot, window)
    dialog.choices.notes.click()
    assert row(dialog, "ilita", "Bulk", "Notas").checkState(tree.NAME) is UNCHECKED
    assert row(dialog, *BULK_BANDS).checkState(tree.NAME) is UNCHECKED


# -- the destination -------------------------------------------------------------------------------
def test_the_destination_is_remembered_and_a_folder_of_the_simulations_is_refused(
    qtbot, window, project, destination
):
    dialog = opened(qtbot, window)
    assert dialog.export_button.toolTip() == "Escolha onde salvar"
    with qtbot.waitSignal(window.project_export.checked, timeout=WAIT):
        dialog.choices.folder_chosen.emit(project / "Bulk")
    assert "fora das simulações" in dialog.choices.folder_problem.text()
    assert not dialog.export_button.isEnabled()
    assert window.settings.value(SETTING, "") == ""
    with qtbot.waitSignal(window.project_export.checked, timeout=WAIT):
        dialog.choices.folder_chosen.emit(destination)
    assert dialog.export_button.isEnabled() and not dialog.choices.folder_problem.isVisible()
    dialog.close()
    controller = window.project_export
    with qtbot.waitSignal(controller.checked, timeout=WAIT):
        window._actions["project.export"].trigger()
    assert controller.dialog.choices.folder.text() == str(destination)


def test_without_latex_it_says_so_before(qtbot, window, destination, monkeypatch):
    use_latex(monkeypatch, None)
    dialog = opened(qtbot, window, destination)
    assert dialog.choices.no_latex.isVisible()
    outcome = exported(qtbot, window, dialog)
    assert outcome.no_latex
    assert "LaTeX não encontrado: o PDF não foi criado." in shown(dialog)
    assert not dialog.pdf_button.isVisible() and dialog.folder_button.isVisible()


# -- the export ------------------------------------------------------------------------------------
def test_a_whole_export(qtbot, window, project, destination, monkeypatch, caplog):
    dialog = opened(qtbot, window, destination)
    qtbot.mouseClick(dialog.choices.check_all, Qt.MouseButton.LeftButton)
    before = snapshot(project)
    with caplog.at_level(logging.INFO):
        outcome = exported(qtbot, window, dialog)
    assert snapshot(project) == before
    assert sorted(path.name for path in destination.iterdir()) == ["ilita"]
    assert outcome.pdf == destination / "ilita/ilita.pdf"
    lines = shown(dialog)
    assert lines[0] == f"Projeto exportado em {destination / 'ilita'}"
    assert any(line.startswith("Bulk/notes.md: saiu como texto") for line in lines)
    said = [r.getMessage() for r in caplog.records if "export" in r.getMessage()]
    assert any("action: export project ilita to" in line for line in said)

    opened_urls = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened_urls.append(url))
    qtbot.mouseClick(dialog.pdf_button, Qt.MouseButton.LeftButton)
    qtbot.mouseClick(dialog.folder_button, Qt.MouseButton.LeftButton)
    assert [url.toLocalFile() for url in opened_urls] == [
        str(destination / "ilita/ilita.pdf"),
        str(destination / "ilita"),
    ]
    qtbot.mouseClick(dialog.back_button, Qt.MouseButton.LeftButton)
    assert dialog.pages.currentWidget() is dialog.choices
    assert row(dialog, *PDOS).checkState(tree.NAME) is CHECKED  # what was checked stays


def test_the_edits_of_an_open_plot_are_exported(qtbot, window, project, destination):
    """The tab's session goes with the request: what the user sees is what comes out."""
    folder = project / "Surfaces/001/O1/1_bands"
    with qtbot.waitSignal(window.plot_workflow.plot_ready, timeout=WAIT) as ready:
        window.plot_workflow.generate(folder, auto_export=False)
    ready.args[0].params.figure_width = 3.0
    dialog = opened(qtbot, window, destination)
    qtbot.mouseClick(dialog.choices.uncheck_all, Qt.MouseButton.LeftButton)
    check(dialog, *O1_BANDS)
    exported(qtbot, window, dialog)
    image = destination / "ilita/Imagens/Surfaces-001-O1-1_bands-bands.pdf"
    assert b"/MediaBox [ 0 0 216 " in image.read_bytes()


@pytest.mark.parametrize("choice", ReplaceChoice)
def test_the_question_when_the_folder_exists(qtbot, window, destination, monkeypatch, choice):
    (destination / "ilita").mkdir()
    (destination / "ilita/main.tex").write_text("meu")
    asked = []

    def ask(_parent, folder, other):
        asked.append((folder.name, other.name))
        return choice

    monkeypatch.setattr(controller_module, "ask_replace", ask)
    dialog = opened(qtbot, window, destination)
    if choice is ReplaceChoice.CANCEL:
        qtbot.mouseClick(dialog.export_button, Qt.MouseButton.LeftButton)
        qtbot.waitUntil(lambda: asked != [], timeout=WAIT)
        assert dialog.pages.currentWidget() is dialog.choices
    else:
        exported(qtbot, window, dialog)
    assert asked == [("ilita", "ilita_2")]
    names = sorted(path.name for path in destination.iterdir())
    assert names == (["ilita", "ilita_2"] if choice is ReplaceChoice.OTHER else ["ilita"])
    kept = (destination / "ilita/main.tex").read_text() == "meu"
    assert kept is (choice is not ReplaceChoice.REPLACE)


@pytest.mark.parametrize(
    ("button", "choice"),
    [
        ("Substituir", ReplaceChoice.REPLACE),
        ("Criar ilita_2", ReplaceChoice.OTHER),
        ("Cancelar", ReplaceChoice.CANCEL),
    ],
)
def test_the_buttons_of_the_question(qtbot, window, destination, monkeypatch, button, choice):
    boxes = []

    def answer(box):
        boxes.append((box.text(), box.defaultButton().text(), box.escapeButton().text()))
        clicked = next(b for b in box.buttons() if b.text() == button)
        monkeypatch.setattr(box, "clickedButton", lambda: clicked, raising=False)
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    folder = destination / "ilita"
    assert replace.ask_replace(window, folder, destination / "ilita_2") is choice
    assert boxes == [(f"A pasta ilita/ já existe em {destination}", "Cancelar", "Cancelar")]


# -- what goes wrong -------------------------------------------------------------------------------
def test_a_figure_and_latex_that_fail_are_said(
    qtbot, window, project, destination, monkeypatch, tmp_path
):
    dialog = opened(qtbot, window, destination)
    qtbot.mouseClick(dialog.choices.check_all, Qt.MouseButton.LeftButton)
    for path in (project / "Bulk/2_PDOS").rglob("*pdos_atm*"):
        path.write_text("lixo")
    use_latex(
        monkeypatch,
        fake_latex(tmp_path / "bad", "echo './main.tex:7: Boom.'; echo > main.log; exit 1"),
    )
    outcome = exported(qtbot, window, dialog)
    assert outcome.pdf is None and (destination / "ilita/main.log").is_file()
    lines = shown(dialog)
    assert "main.tex, linha 7: Boom." in lines
    assert any(line.startswith("Densidade de estados projetada (Bulk/2_PDOS): ") for line in lines)
    assert not dialog.pdf_button.isVisible()


def test_an_export_that_breaks_goes_back_to_the_user(qtbot, window, destination, monkeypatch):
    def broken(*_args):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(controller_module, "export_project", broken)
    dialog = opened(qtbot, window, destination)
    with qtbot.waitSignal(window.project_export.failed, timeout=WAIT):
        qtbot.mouseClick(dialog.export_button, Qt.MouseButton.LeftButton)
    assert shown(dialog)[0] == "O projeto não foi exportado" and "No space left" in shown(dialog)[1]
    assert not dialog.folder_button.isVisible() and not dialog.pdf_button.isVisible()


# -- cancelling ------------------------------------------------------------------------------------
@pytest.fixture
def slow(window, monkeypatch, tmp_path):
    """LaTeX that does not end by itself."""
    return use_latex(monkeypatch, fake_latex(tmp_path / "slow", "echo $$ > pid; exec sleep 60"))


def compiling(qtbot, window, dialog, slow: Path) -> None:
    qtbot.mouseClick(dialog.export_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: (slow.parent / "calls.txt").exists(), timeout=WAIT)
    assert dialog.exporting and dialog.progress.stage.text() == "Gerando o PDF…"


def test_cancelling_goes_back_and_creates_nothing(qtbot, window, destination, slow):
    dialog = opened(qtbot, window, destination)
    compiling(qtbot, window, dialog, slow)
    qtbot.keyClick(dialog, Qt.Key.Key_Escape)  # not this way
    assert dialog.exporting
    qtbot.mouseClick(dialog.cancel_button, Qt.MouseButton.LeftButton)
    assert dialog.notice.text() == CANCELLED and dialog.export_button.isEnabled()
    assert window.project_export.shutdown(5000)
    assert list(destination.iterdir()) == []


def test_closing_the_window_stops_the_export(qtbot, window, destination, slow):
    dialog = opened(qtbot, window, destination)
    compiling(qtbot, window, dialog, slow)
    dialog.close()
    assert window.project_export.dialog is None
    assert window.project_export.shutdown(5000)
    assert list(destination.iterdir()) == []


def test_closing_lain_stops_the_export(qtbot, window, destination, slow):
    dialog = opened(qtbot, window, destination)
    compiling(qtbot, window, dialog, slow)
    assert "exportar projeto" in [step.name for step in shutdown.steps_for(window)]
    window.close()
    assert window.shutdown_report is not None and window.shutdown_report.late == []
    assert list(destination.iterdir()) == []


def test_the_key_of_a_figure_is_the_one_of_its_row(qtbot, window, project):
    dialog = opened(qtbot, window)
    assert row(dialog, *PDOS).figure.key == FigureKey(project / "Bulk/2_PDOS", "pdos")
