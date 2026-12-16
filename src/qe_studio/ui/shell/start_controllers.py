"""The controllers of the Help menu and of what the window says before anything is open, built
together (``main_window.py`` has no room for a line each). Apart from the package's ``__init__``,
which is imported before the language is installed."""

from __future__ import annotations

from .empty_hint import EmptyHintController
from .help_controller import HelpController
from .welcome_controller import WelcomeController


def start_controllers(window) -> tuple[HelpController, WelcomeController, EmptyHintController]:
    return (
        HelpController.for_window(window),
        WelcomeController.for_window(window),
        EmptyHintController.for_window(window),
    )
