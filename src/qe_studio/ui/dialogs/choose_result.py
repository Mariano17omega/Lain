"""Several plottable kinds in one folder (e.g. BANDS + PDOS): which one "Gerar gráfico" plots."""

from __future__ import annotations

from PyQt6.QtWidgets import QInputDialog, QWidget

from ...core.calculations import DetectionResult
from ...i18n import _


def choose_result(parent: QWidget, results: list[DetectionResult]) -> DetectionResult | None:
    """Ask which result to plot; None when the user cancels."""
    labels = [r.module.display_name for r in results]
    label, ok = QInputDialog.getItem(
        parent, _("Gerar gráfico"), _("Tipo de cálculo:"), labels, 0, False
    )
    return results[labels.index(label)] if ok else None
