"""The thumbnail of a figure is the image the user exported into ``plots/``."""

from __future__ import annotations

import os
from io import BytesIO
from pathlib import Path

from PIL import Image

from qe_studio.core.calculations import module_for
from qe_studio.core.plotting.exported import exported_thumbnail, figure_thumbnail
from qe_studio.core.plotting.gallery import (
    FigureEntry,
    FigureGroup,
    FolderFigures,
    exported_only,
)
from qe_studio.core.plotting.saved import exported_images, has_export
from qe_studio.core.plotting.thumbs import FigureState, Thumb
from test_gallery_ui import card_of, settled, show_gallery


def image(path: Path, size=(1200, 800), color=(200, 30, 30)) -> Path:
    path.parent.mkdir(exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


def dated(path: Path, offset: float) -> None:
    now = path.stat().st_mtime + offset
    os.utime(path, (now, now))


def size_of(png: bytes) -> tuple[int, int]:
    return Image.open(BytesIO(png)).size


def test_the_newest_png_of_the_kind_is_found(tmp_path):
    old = image(tmp_path / "plots" / "proj-bands.png")
    new = image(tmp_path / "plots" / "proj-bands_2.png")
    dated(old, -50)
    image(tmp_path / "plots" / "proj-pdos.png")  # another figure
    image(tmp_path / "plots" / "proj-3d.png")  # a print of the 3D window
    (tmp_path / "plots" / "proj-bands.svg").write_text("<svg/>")
    assert exported_images(tmp_path, ("bands",)) == [old, new]
    assert exported_images(tmp_path / "nope", ("bands",)) == []


def test_the_image_is_reduced_and_marked_stale_by_a_newer_data_file(tmp_path):
    export = image(tmp_path / "plots" / "proj-bands.png")
    data = tmp_path / "bands.out"
    data.write_text("x")
    dated(data, -100)
    module = module_for("bands")
    thumb = exported_thumbnail(tmp_path, module, [data])
    assert thumb is not None and thumb.state is FigureState.GENERATED and thumb.png
    width, height = size_of(thumb.png)
    assert width <= 240 and height <= 180
    dated(data, +200)  # the data changed after the export
    stale = exported_thumbnail(tmp_path, module, [data])
    assert stale is not None and stale.state is FigureState.STALE
    export.write_bytes(b"not a png")
    assert exported_thumbnail(tmp_path, module, [data]) is None


def test_without_an_export_the_cache_answers(tmp_path):
    thumb = figure_thumbnail(tmp_path, module_for("bands"), [])
    assert thumb.state is FigureState.NONE


def test_relax_finds_its_panel_exports(tmp_path):
    image(tmp_path / "plots" / "proj-relax_energia.png")
    assert exported_images(tmp_path, module_for("relax").export_stems())


def test_an_export_of_any_format_counts_and_a_csv_or_settings_do_not(tmp_path):
    plots = tmp_path / "plots"
    plots.mkdir()
    for name in ("proj-bands.csv", "bands.plot", "grid_bands.png", "proj-w90_bands.svg"):
        (plots / name).write_text("x")
    assert not has_export(tmp_path, ("bands",))
    assert has_export(tmp_path, ("w90_bands",))
    (plots / "proj-bands_2.pdf").write_text("x")
    assert has_export(tmp_path, ("bands",))
    assert not has_export(tmp_path / "nope", ("bands",))


def test_only_the_exported_figures_stay_and_the_groups_keep_their_places(tmp_path):
    def entry(kind, exported, state=FigureState.NONE):
        return FigureEntry(kind, kind, kind, Thumb(state), exported=exported)

    groups = (
        FigureGroup("first", (entry("a", False),)),
        FigureGroup("second", (entry("b", True), entry("c", False))),
        FigureGroup("third", (entry("d", True, FigureState.UNAVAILABLE),), "needs a folder"),
    )
    data = FolderFigures(tmp_path, groups, {}, (), frozenset())
    shown = exported_only(data)
    assert shown is not None
    assert [[e.kind for e in g.figures] for g in shown.groups] == [[], ["b"], []]
    assert [g.name for g in shown.groups] == ["first", "second", "third"]
    assert not any(g.reason for g in shown.groups)
    assert exported_only(FolderFigures(tmp_path, groups[:1], {}, (), frozenset())) is None


def test_the_tab_shows_the_exported_image_without_a_click(qtbot, main_window, demo_project):
    folder = demo_project / "03_bands"
    image(folder / "plots" / "project-03_bands-bands.png")
    gallery = show_gallery(qtbot, main_window)
    entry = next(e for e in gallery.folders[folder].figures() if e.kind == "bands")
    assert entry.thumb.state in (FigureState.GENERATED, FigureState.STALE) and entry.thumb.png
    card = card_of(main_window, folder)
    assert card.data.figures()[0].thumb.png or card.data == gallery.folders[folder]


def test_an_export_refreshes_the_thumbnail(qtbot, main_window, demo_project):
    folder = demo_project / "03_bands"
    gallery = show_gallery(qtbot, main_window)
    before = next(e for e in gallery.folders[folder].figures() if e.kind == "bands")
    assert before.thumb.state is FigureState.NONE
    image(folder / "plots" / "project-03_bands-bands.png")
    main_window.plot_workflow.export_finished.emit(
        [folder / "plots" / "project-03_bands-bands.png"]
    )
    qtbot.waitUntil(
        lambda: (
            next(e for e in gallery.folders[folder].figures() if e.kind == "bands").thumb.png
            is not None
        ),
        timeout=10000,
    )
    settled(qtbot, main_window)
