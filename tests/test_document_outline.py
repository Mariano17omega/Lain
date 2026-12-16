"""The folders of a project as the titles of its document (spec 146 R3), and what of them is exported."""

import os
from pathlib import Path

from document_helpers import add_notes, ilite_project, item, node, services
from qe_studio.core.plotting.document.outline import (
    LAST_LEVEL,
    FigureKey,
    find_notes,
    read_project,
    sections,
)
from qe_studio.core.plotting.thumbs import FigureState

ROOT = Path("/raiz/ilita")


def everything(_key) -> bool:
    return True


def titles(tree) -> list[tuple[int, str]]:
    return [(s.level, s.title) for s in sections(tree, everything, everything)]


def chain(folder: Path, names: list[str], **leaf):
    """A folder in each other, the last one with what ``leaf`` says."""
    if not names:
        return node(folder, **leaf)
    return node(folder, chain(folder / names[0], names[1:], **leaf))


def test_the_folders_of_the_users_example_become_its_levels(tmp_path):
    project = ilite_project(tmp_path)
    state = services(tmp_path, tmp_path / "state")
    tree = read_project(project, [], state.sniff, state.memory)
    assert titles(tree) == [
        (0, "Bulk"),
        (1, "1_bands"),
        (1, "2_PDOS"),
        (0, "Surfaces"),
        (1, "001"),
        (2, "O1"),
        (3, "1_bands"),
        (2, "O2"),
        (3, "2_relax"),
    ]


def test_the_data_folder_of_a_figure_is_not_a_folder_of_the_document(tmp_path):
    project = ilite_project(tmp_path)
    state = services(tmp_path, tmp_path / "state")
    tree = read_project(project, [], state.sniff, state.memory)
    assert (project / "Bulk/2_PDOS/orbitals").is_dir()
    assert not [n for n in tree.walk() if n.name == "orbitals"]


def test_folders_come_in_natural_order(tmp_path):
    state = services(tmp_path, tmp_path / "state")
    for name in ("10_x", "2_PDOS", "1_bands", "Bulk"):
        (tmp_path / "p" / name).mkdir(parents=True)
        (tmp_path / "p" / name / "notes.md").write_text("x", encoding="utf-8")
    tree = read_project(tmp_path / "p", [], state.sniff, state.memory)
    assert [child.name for child in tree.children] == ["1_bands", "2_PDOS", "10_x", "Bulk"]


def test_only_the_exact_name_is_a_note(tmp_path):
    folders = [tmp_path / name for name in ("a", "b", "c", "d")]
    for folder, name in zip(folders, ("notes.md", "Notes.md", "notas.md", "notes.md"), strict=True):
        folder.mkdir()
        (folder / name).mkdir() if folder.name == "d" else (folder / name).write_text("x")
    assert find_notes(folders) == {folders[0]}


def test_a_folder_with_only_a_note_enters(tmp_path):
    project = ilite_project(tmp_path)
    add_notes(project)
    (project / "Ideias").mkdir()
    (project / "Ideias/notes.md").write_text("depois", encoding="utf-8")
    state = services(tmp_path, tmp_path / "state")
    tree = read_project(project, [], state.sniff, state.memory)
    found = {n.name: n for n in tree.walk()}
    assert found["Ideias"].has_note and not found["Ideias"].figures
    assert (0, "Ideias") in titles(tree)


def test_a_link_to_the_cluster_copy_or_a_hidden_folder_gives_nothing(tmp_path):
    project = ilite_project(tmp_path)
    for name in ("tmp_remote", ".lixo", "out"):
        (project / name).mkdir()
        (project / name / "notes.md").write_text("x", encoding="utf-8")
    state = services(tmp_path, tmp_path / "state")
    tree = read_project(project, [], state.sniff, state.memory)
    assert not {"tmp_remote", ".lixo", "out"} & {n.name for n in tree.walk()}


def test_what_is_in_the_project_itself_is_the_first_chapter():
    tree = node(
        ROOT,
        node(ROOT / "Bulk", figures=[item(ROOT / "Bulk", "bands")]),
        figures=[item(ROOT, "scf")],
    )
    assert titles(tree) == [(0, "ilita"), (0, "Bulk")]


def test_a_folder_shows_its_own_before_its_subfolders():
    bulk = ROOT / "Bulk"
    tree = node(
        ROOT,
        node(
            bulk,
            node(bulk / "a", figures=[item(bulk / "a", "bands")]),
            figures=[item(bulk, "scf"), item(bulk, "relax")],
            note=True,
        ),
    )
    first, second = sections(tree, everything, everything)
    assert first.note and [key.kind for key in first.figures] == ["scf", "relax"]
    assert (second.level, second.title) == (1, "a")


def test_below_the_sixth_level_a_title_has_the_rest_of_the_path():
    names = list("abcdefgh")  # eight levels
    tree = chain(ROOT, names, note=True)
    assert titles(tree) == [*((level, names[level]) for level in range(6)), (LAST_LEVEL, "f/g/h")]


def test_only_what_was_chosen_makes_a_title():
    bulk, surface = ROOT / "Bulk", ROOT / "Surfaces"
    tree = node(
        ROOT,
        node(bulk, figures=[item(bulk, "bands")], note=True),
        node(surface, figures=[item(surface, "bands"), item(surface, "pdos")]),
    )
    found = sections(tree, lambda key: key == FigureKey(surface, "pdos"), lambda _folder: False)
    assert [(s.title, [k.kind for k in s.figures]) for s in found] == [("Surfaces", ["pdos"])]


def test_a_figure_that_cannot_open_is_never_in_the_document():
    bulk = ROOT / "Bulk"
    tree = node(ROOT, node(bulk, figures=[item(bulk, "w90_zt", FigureState.UNAVAILABLE)]))
    assert sections(tree, everything, everything) == []


def test_a_project_without_figures_or_notes_is_empty(tmp_path):
    (tmp_path / "p/vazia").mkdir(parents=True)
    state = services(tmp_path, tmp_path / "state")
    assert read_project(tmp_path / "p", [], state.sniff, state.memory).empty


def test_the_project_is_read_without_touching_it(tmp_path):
    project = ilite_project(tmp_path)
    before = {path: os.stat(path).st_mtime_ns for path in project.rglob("*")}
    state = services(tmp_path, tmp_path / "state")
    read_project(project, [], state.sniff, state.memory)
    assert {path: os.stat(path).st_mtime_ns for path in project.rglob("*")} == before
