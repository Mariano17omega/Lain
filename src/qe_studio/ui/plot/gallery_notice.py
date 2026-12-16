"""What the "Gráficos" tab says about its view (spec 143 R2): why it is empty, and the folder it
shows."""

from __future__ import annotations

from pathlib import Path

from ...core.plotting.gallery import scope_name
from ...i18n import _


def empty_notice(*, searching: bool, scope: Path, root: Path) -> str:
    """The text of a tab with no container."""
    if searching:
        return _("Procurando gráficos…")
    if scope == root:
        return _("Nenhum gráfico exportado no projeto.")
    return _("Nenhum gráfico exportado nesta pasta nem nas subpastas.")


def scope_line(scope: Path, root: Path) -> str:
    return _("Em: {pasta}").format(pasta=scope_name(scope, root) or _("todo o projeto"))
