"""The "Arquivos" section of the tuning panel: what the plot read, and how to change it."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtWidgets import QLabel, QPushButton, QSizePolicy

from ....core.calculations import source_label
from ....core.plotting.session import PlotSession
from ....i18n import _
from ..common import set_variant
from .param_widgets import Section


def has_files(session: PlotSession) -> bool:
    """Whether the section has anything to show: a grid has neither files nor a mapping."""
    module, result = session.module, session.result
    files = any(result.files.get(r.id) for r in module.roles)
    return bool(module.selectable or files or result.sources or module.sources_label)


def fill_files_section(
    section: Section,
    session: PlotSession,
    on_sources: Callable[[], object],
    on_remap: Callable[[], object],
) -> None:
    result = session.result
    for role in session.module.roles:
        paths = result.files.get(role.id)
        if not paths:
            continue
        text = paths[0].name if len(paths) == 1 else _("{n} arquivos").format(n=len(paths))
        method = result.methods.get(role.id)
        tip = "\n".join(str(p) for p in paths[:20])
        detected = _("(detectado por {method})").format(method=method.label) if method else ""
        _add_file(section, role.label, text, f"{tip}\n{detected}" if method else tip)
    for key, path in (result.sources or {}).items():  # the other folders it reads (spec 114)
        _add_file(section, source_label(key), path.name, str(path))
    if session.module.sources_label:
        sources = QPushButton(session.module.sources_label)
        sources.clicked.connect(on_sources)
        section.add_full(sources)
    if session.module.selectable:  # a figure of several folders has no mapping of its own
        remap = QPushButton(_("Remapear arquivos…"))
        remap.clicked.connect(on_remap)
        section.add_full(remap)


def _add_file(section: Section, label: str, text: str, tooltip: str) -> None:
    value = set_variant(QLabel(text), "readout")
    value.setMinimumWidth(0)
    value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    value.setToolTip(tooltip)
    section.add_full(set_variant(QLabel(label), "fieldLabel"))
    section.add_full(value)
