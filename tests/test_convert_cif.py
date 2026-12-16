"""Spec 145: a CIF into a pw.x input, its structure, its warnings and what is left to fill."""

from pathlib import Path

import numpy as np
import pytest
from ase import Atoms
from ase.neighborlist import neighbor_list

from cif_helpers import (
    ALTERNATIVE,
    CELL,
    DISORDERED,
    EQUIVALENT,
    INVERSION,
    ORDERED,
    cif,
    write,
)
from qe_studio.core.calc_create.convert import (
    ConvertError,
    preview_cif,
    read_cif,
    save,
)
from qe_studio.core.qe.input_edit import InputEditor
from qe_studio.core.qe.input_semantics import check_input
from qe_studio.core.qe.lattice import Crystal, crystal_from_editor
from qe_studio.core.sniff import FileKind, sniff
from qe_studio.core.structure3d.cif import write_cif

from conftest import FIXTURES

ILITE_CIF = Path(__file__).parents[1] / "Documentation/LUCCI/Ilite_Methylmercury/Bulk/Ilite.cif"
SI = """\
data_si
_symmetry_Int_Tables_number 227
"""


def converted(tmp_path: Path, text: str, **options):
    source = read_cif(write(tmp_path, text))
    assert not source.problem, source.problem
    preview = preview_cif(source, **options)
    assert not preview.problem, preview.problem
    return source, preview


def crystal(text: str) -> Crystal:
    return crystal_from_editor(InputEditor.from_text(text))


def filled(text: str) -> str:
    """The input as the user completes it."""
    text = text.replace("pseudo_dir = '???'", "pseudo_dir = './'")
    text = text.replace("ecutwfc = ???", "ecutwfc = 60").replace("ecutrho = ???", "ecutrho = 480")
    text = text.replace("K_POINTS automatic\n???", "K_POINTS automatic\n4 4 4 0 0 0")
    return text.replace("???", "pseudo.UPF")


def neighbours(found: Crystal) -> set[tuple]:
    """Each atom's element and its distances up to 4 Å: the same for a crystal on any cell."""
    atoms = Atoms(
        numbers=np.ones(len(found.labels)),
        cell=found.cell,
        scaled_positions=found.frac,
        pbc=True,
    )
    first, distance = neighbor_list("id", atoms, 4.0)
    return {
        (label, tuple(np.round(np.sort(distance[first == i]), 5)))
        for i, label in enumerate(found.labels)
    }


def test_a_disordered_cif_takes_the_majority_and_says_what_was_lost(tmp_path):
    source, preview = converted(tmp_path, DISORDERED)
    assert list(preview.notes) == [
        "4 sítios com mais de uma espécie: usada a majoritária (Al 0.66 / Mg 0.34 → Al)",
        "8 sítios com mais de uma espécie: usada a majoritária (Si 0.83 / Al 0.17 → Si)",
        "2 sítios com ocupação parcial usados como cheios (K 0.63)",
        "O CIF declara Ca, H, Na, mas não dá a posição deles: adicione-os à mão",
    ]
    facts = dict(source.facts())
    assert facts["Fórmula"] == "Al4K2O12Si8"
    assert facts["Grupo espacial do CIF"] == "C 1 2/m 1 (nº 12)"
    assert facts["Átomos na célula do CIF"] == "26"
    found = crystal(preview.text)
    assert len(found.labels) == 26 and list(dict.fromkeys(found.labels)) == ["Al", "Si", "K", "O"]


def test_an_ordered_cif_has_no_warning(tmp_path):
    source, preview = converted(tmp_path, ORDERED)
    assert source.warnings == () and preview.notes == ()
    assert crystal(preview.text).labels == ("Na", "Cl")


def test_species_on_equivalent_positions_are_one_site(tmp_path):
    source, preview = converted(tmp_path, EQUIVALENT)
    assert source.symbols == ("Mg", "Mg")
    assert preview.notes == (
        "2 sítios com mais de uma espécie: usada a majoritária (Al 0.3 / Mg 0.7 → Mg)",
    )


def test_the_primitive_cell_keeps_the_distances(tmp_path):
    source, whole = converted(tmp_path, DISORDERED)
    primitive = preview_cif(source, primitive_cell=True)
    one, two = crystal(whole.text), crystal(primitive.text)
    assert len(two.labels) == 13
    assert neighbours(one) == neighbours(two)
    assert primitive.notes == whole.notes  # about the CIF, whatever the cell


def test_two_positions_of_one_atom_are_not_converted(tmp_path):
    source = read_cif(write(tmp_path, ALTERNATIVE))
    assert source.problem.startswith("Átomos O1 (nº 2) e O2 (nº 3) a 0.30 Å")
    preview = preview_cif(source)
    assert not preview.can_save
    with pytest.raises(ConvertError):
        save(preview)


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("not a cif at all\n", "Não foi possível ler o CIF"),
        ("data_empty\n" + CELL, "O CIF não tem átomos"),
        (cif("Na1 0 0 0 1\n", cell=""), "O CIF não tem a célula"),
        (cif("Xx1 0 0 0 1\n"), "Não foi possível ler o CIF"),
        (cif("Na1 0 0 0 0\n"), "O CIF não tem átomos"),
        (
            cif("Na1 0 0 0 1\n", (), head="_symmetry_space_group_name_Hall '-P 1'\n"),
            "O CIF não dá as operações de simetria",
        ),
    ],
)
def test_what_cannot_be_read_says_why(tmp_path, text, reason):
    source = read_cif(write(tmp_path, text))
    assert source.problem.startswith(reason), source.problem
    assert source.facts() == [] and not preview_cif(source).can_save


def test_a_group_without_its_operations_is_expanded_with_a_note(tmp_path):
    head = "_space_group_IT_number 2\n"
    source, preview = converted(tmp_path, cif("Na1 0.1 0.2 0.3 1\n", (), head=head))
    assert len(source.symbols) == 2
    (note,) = preview.notes
    assert note.startswith("O CIF não lista as operações de simetria") and "P -1" in note


def test_operations_without_a_group_are_enough(tmp_path):
    source, _preview = converted(tmp_path, cif("Na1 0.1 0.2 0.3 1\n", INVERSION))
    assert len(source.symbols) == 2 and source.spacegroup == "não informado"


def test_the_first_of_two_structures(tmp_path):
    second = ORDERED.replace("data_test", "data_other").replace("Na1", "K1")
    source, preview = converted(tmp_path, ORDERED + second)
    assert source.symbols == ("Na", "Cl")
    assert preview.notes == ("O CIF tem 2 estruturas: usada a primeira (data_test)",)


@pytest.mark.parametrize("name", ["qe71_ilite_thermo/scf-base.in", "al_bands/al.scf.in"])
def test_the_cif_of_an_input_converts_back_to_the_same_structure(tmp_path, name):
    path = tmp_path / "start.in"
    path.write_bytes((FIXTURES / name).read_bytes())
    original = crystal(path.read_text(encoding="utf-8"))
    source = read_cif(write_cif(path))
    back = crystal(preview_cif(source).text)
    assert len(back.labels) == len(original.labels)
    # the CIF turns the cell: lengths and angles are what it keeps
    assert np.abs(back.cell @ back.cell.T - original.cell @ original.cell.T).max() < 1e-5
    difference = back.frac - original.frac
    difference -= np.round(difference)
    assert np.linalg.norm(difference @ original.cell, axis=1).max() < 1e-6


def test_the_file_is_a_pw_input_whose_fields_are_marked(tmp_path):
    _source, preview = converted(tmp_path, ORDERED)
    path = save(preview)
    assert path == tmp_path / "mineral.in"
    assert sniff(path).kind is FileKind.PW_IN
    text = path.read_text(encoding="utf-8")
    errors = [issue for issue in check_input(text).issues if issue.severity == "error"]
    assert [issue.message for issue in errors] == ["Valor a preencher"] * text.count("???")
    assert text.count("???") == 6  # pseudo_dir, two cutoffs, two species, the k points
    assert not [i for i in check_input(filled(text)).issues if i.severity == "error"]


def test_a_comment_with_the_mark_is_no_error():
    text = "&CONTROL\n  prefix = 'a' ! ???\n/\n"
    assert not [i for i in check_input(text).issues if i.message == "Valor a preencher"]


def test_converting_twice_writes_two_files(tmp_path):
    source, preview = converted(tmp_path, ORDERED)
    first = save(preview)
    again = preview_cif(source)
    assert again.target == "mineral_2.in"
    assert save(again).name == "mineral_2.in" and first.name == "mineral.in"
    assert source.path.read_text(encoding="utf-8") == ORDERED


def test_the_prefix_and_the_pseudo_dir(tmp_path):
    source = read_cif(write(tmp_path, ORDERED, "il ita é (1).cif"))
    text = preview_cif(source, pseudo_dir="/opt/pseudo's").text
    editor = InputEditor.from_text(text)
    assert editor.get("control", "prefix") == "il_ita____1_"
    assert editor.raw("control", "pseudo_dir") == "'/opt/pseudo''s'"


def test_a_cif_changed_on_disk_is_not_written(tmp_path):
    source, preview = converted(tmp_path, ORDERED)
    source.path.write_text(DISORDERED, encoding="utf-8")
    with pytest.raises(ConvertError, match="mudou no disco"):
        save(preview)
    assert not (tmp_path / "mineral.in").exists()


@pytest.mark.skipif(
    not ILITE_CIF.is_file(), reason="Documentation/LUCCI is git-ignored: only this disk has it"
)
def test_the_users_ilite():
    source = read_cif(ILITE_CIF)
    assert dict(source.facts())["Fórmula"] == "Al4K2O24Si8"
    assert len(source.symbols) == 38 and len(source.warnings) == 4
    assert "Ca, Fe, H, Na" in source.warnings[-1]
    whole, small = (crystal(preview_cif(source, p).text) for p in (False, True))
    assert len(small.labels) == 19 and neighbours(whole) == neighbours(small)
