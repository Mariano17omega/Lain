"""The "Gráficos" tab of a large project never holds the GUI (spec 135, performance)."""

from __future__ import annotations

import shutil
import time

import pytest
from PyQt6.QtCore import QTimer

from qe_studio.ui.widgets.plot.gallery import GalleryPanel
from test_gallery_ui import seed_demo

FOLDERS = 50
TICK_MS = 5
STALL_BUDGET = 0.2  # s: the longest the event loop may go without a tick
ALL_BUDGET = 20.0  # s: until every container is there


@pytest.mark.perf
def test_opening_the_tab_of_50_folders(qtbot, main_window, demo_project):
    seed_demo(demo_project)  # before the copies: every folder has a figure to list
    for i in range(FOLDERS - 4):
        shutil.copytree(demo_project / "03_bands", demo_project / f"bands_{i:02d}")
    gallery = main_window.gallery
    assert isinstance(gallery.panel, GalleryPanel)
    stalls = [0.0]
    last = time.perf_counter()

    def tick() -> None:
        nonlocal last
        now = time.perf_counter()
        stalls.append(now - last)
        last = now

    timer = QTimer()
    timer.setInterval(TICK_MS)
    timer.timeout.connect(tick)
    timer.start()
    start = last = time.perf_counter()
    gallery.show_tab()
    qtbot.waitUntil(
        lambda: not gallery.scanning and len(gallery.panel.cards) == FOLDERS, timeout=40_000
    )
    seconds = time.perf_counter() - start
    timer.stop()
    print(
        f"\ngallery of {FOLDERS} folders: {seconds:.2f} s, worst stall {max(stalls) * 1000:.0f} ms"
    )
    assert max(stalls) < STALL_BUDGET
    assert seconds < ALL_BUDGET
