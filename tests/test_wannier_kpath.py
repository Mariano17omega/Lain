"""Spec 112 R3: the ``.win``'s band path from a bands folder, the very points of its ``bands.in``."""

import dataclasses

import numpy as np
import pytest

from qe_studio.core.calc_create.kpath import KPath
from qe_studio.core.calc_create.wannier.kpath import (
    GENERATED_LABELS,
    NO_PATH,
    cell_differs,
    path_from_bands,
)
from qe_studio.core.calc_create.wannier.sources import read_bands_folder
from qe_studio.core.calc_create.wannier.win import path_rows
from qe_studio.core.qe.pw_input import KPointsCard
from test_calc_wannier90 import PATH

from conftest import FIXTURES


@pytest.fixture(scope="module")
def surface():
    return read_bands_folder(FIXTURES / "qe71_ilite_bands")


@pytest.fixture(scope="module")
def bulk():
    return read_bands_folder(FIXTURES / "qe71_ilite_bulk_bands")


def win_block(name: str) -> list[str]:
    """The non-empty rows of a ``begin name`` … ``end name`` block of the user's ``.win``."""
    text = (FIXTURES / "qe71_ilite_wannier" / "ilite.win").read_text()
    body = text.split(f"begin {name}")[1].split(f"end {name}")[0]
    return [line for line in body.splitlines() if line.strip()]


def test_the_surface_path_is_the_users(surface):
    path, notes = path_from_bands(surface)
    assert notes == [] and path is not None
    assert [(p.label, p.frac) for p in path.points] == [(p.label, p.frac) for p in PATH.points]
    assert path.weights() == [20, 20, 20, 20, 1]
    assert path_rows(path) == win_block("kpoint_path")


def test_the_bulk_list_gives_the_high_symmetry_points_of_bands_x(bulk):
    path, notes = path_from_bands(bulk)
    assert path is not None and notes == [GENERATED_LABELS]
    assert len(path.points) == 11 and sum(path.weights()[:-1]) == 404  # 405 points
    labels = [p.label for p in path.points]
    assert labels == ["G", "K2", "K3", "K4", "G", "K6", "K7", "K8", "K9", "K10", "G"]
    # The coordinates are the list's own (exact), not the 4 decimals bands.x prints.
    card = bulk.card
    rows = {tuple(np.round(row, 10)) for row in np.asarray(card.points)}
    assert all(tuple(np.round(p.frac, 10)) in rows for p in path.points)
    assert path.points[1].frac == (0.0, 0.5, 0.0) and path.points[2].frac == (0.0, 0.5, 0.5)


def test_the_labels_typed_in_lain_win(surface, bulk):
    typed = ("Γ", "Y", "C", "Z", "Gamma", "A", "E", "Y", "C", "B", "G")
    path, notes = path_from_bands(dataclasses.replace(bulk, labels=typed))
    assert notes == [] and [p.label for p in path.points] == [
        "G",
        "Y",
        "C",
        "Z",
        "G",
        "A",
        "E",
        "Y",
        "C",
        "B",
        "G",
    ]
    # Fewer typed than points: the card's labels fill the rest (the surface's bands.in has them)...
    renamed = dataclasses.replace(surface, labels=("G", "Y"))
    assert [p.label for p in path_from_bands(renamed)[0].points] == ["G", "Y", "C2", "Y2", "G"]
    # ... and without them a label is generated, which is said.
    short, notes = path_from_bands(dataclasses.replace(bulk, labels=typed[:10]))
    assert short.points[-1].label == "G" and notes == [GENERATED_LABELS]


def test_a_tpiba_path_is_converted_with_the_cell(surface):
    card = surface.card
    reciprocal = np.linalg.inv(surface.cell).T * surface.alat  # 2π/alat
    tpiba = KPointsCard("tpiba_b", np.asarray(card.points) @ reciprocal, card.weights, card.labels)
    path, __ = path_from_bands(dataclasses.replace(surface, card=tpiba))
    assert np.allclose([p.frac for p in path.points], [p.frac for p in PATH.points], atol=1e-9)


def test_a_card_that_is_no_path_gives_none(surface):
    mesh = KPointsCard("automatic", np.zeros((1, 3)), np.ones(1))
    assert path_from_bands(dataclasses.replace(surface, card=mesh)) == (None, [NO_PATH])
    assert path_from_bands(dataclasses.replace(surface, card=None)) == (None, [NO_PATH])


def test_a_break_of_the_card_stays_a_break(surface):
    card = surface.card
    weights = np.array([20, 1, 20, 20, 1])
    broken = KPointsCard(card.mode, card.points, weights, card.labels)
    path, __ = path_from_bands(dataclasses.replace(surface, card=broken))
    assert isinstance(path, KPath) and path.breaks == frozenset({1})
    assert len(path_rows(path)) == 3  # Z → C2 is a jump, not a line


def test_another_cell_is_said(surface):
    assert not cell_differs(surface, surface.cell)
    assert cell_differs(surface, surface.cell * 1.01)
    assert not cell_differs(surface, None)
