"""The window's notices and busy toast (spec 130): what the status bar used to show."""

from __future__ import annotations


def told_texts(window) -> list[str]:
    """Texts of the notice on screen, then of the ones waiting."""
    return [notice.text for notice in window.toast.pending()]


def told(window) -> str:
    """The latest notice still on screen or waiting ("" when none is)."""
    texts = told_texts(window)
    return texts[-1] if texts else ""


def told_level(window) -> str:
    """The level of ``told``'s notice ("" when none)."""
    pending = window.toast.pending()
    return pending[-1].level if pending else ""


def clear_told(window) -> None:
    """Drop every notice (what ``status.set_message("")`` did to the bar)."""
    window.toast.clear()


def busy_text(window) -> str:
    """The label of the busy toast ("" when nothing runs)."""
    return window.busy_toast.text


def busy_shown(window) -> bool:
    return not window.busy_toast.isHidden()
