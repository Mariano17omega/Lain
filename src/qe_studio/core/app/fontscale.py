"""Font scale (``ui.font_scale``, spec 19 R2): pixel sizes and QSS text, without Qt.

Only fonts, and the heights that hold text, follow the scale; paddings, icons and dialog widths
do not.
"""

from __future__ import annotations

import re

MIN_SCALE = 0.8
MAX_SCALE = 1.6
MIN_FONT_PX = 8  # a smaller font is unreadable, whatever the scale
# Heights of QSS rules that would clip text on a bigger font: `${token}` → px at scale 1.
# A rule with a border adds it on top: `head_h` + 1 px is the 38 px header of spec 128.
SIZE_BASE = {
    "row_h": 26,  # a row of the trees
    "bar_h": 30,  # the plot's tool bar
    "head_h": 37,  # a panel's header
    "tab_h": 26,  # a workspace tab, without its padding
    "acc_h": 29,  # the header of a collapsible section: its tool button adds 5 px
    "btn_h": 28,  # a button
    "btn_sm_h": 24,  # a small one
    "seg_h": 22,  # an option of a segmented control
    "chip_h": 22,  # a value's chip and the "+" field beside it: their border adds 2 px
}
_FONT_SIZE = re.compile(r"(font-size:\s*)(\d+)px")


def clamp_scale(scale: float) -> float:
    return min(MAX_SCALE, max(MIN_SCALE, float(scale)))


def scale_px(px: float, scale: float, minimum: int = 0) -> int:
    """``px`` times ``scale``, rounded to a whole pixel and not below ``minimum``."""
    return max(minimum, round(px * scale))


def scale_qss(text: str, scale: float) -> str:
    """Every ``font-size: Npx`` of ``text`` scaled (whole px, at least ``MIN_FONT_PX``)."""
    if scale == 1.0:
        return text
    return _FONT_SIZE.sub(lambda m: f"{m[1]}{scale_px(int(m[2]), scale, MIN_FONT_PX)}px", text)


def size_tokens(scale: float) -> dict[str, str]:
    """The QSS tokens of ``SIZE_BASE`` at ``scale`` (``row_h`` → ``"22px"``…)."""
    return {name: f"{scale_px(px, scale)}px" for name, px in SIZE_BASE.items()}
