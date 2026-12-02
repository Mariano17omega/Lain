"""The tools of the context menu that open a window of their own or write files (spec 78.5).

- ``calc_create_controller``: the "Criar cálculo" button, action and window (spec 26).
- ``derive_controller``: "Gerar SCF convergido", inputs derived from a finished run (spec 24 R5).
- ``structure3d_controller``: "Visualização 3D", a window per request (spec 43).
- ``adsorption_energy_controller``: "Calcular adsorção…" (spec 78).
- ``summary_export_controller``: "Salvar resumo" of a thermo_pw output (spec 110).

Their windows are in ``ui/dialogs`` and ``ui/widgets/structure3d``. ``tool_controllers`` builds the
ones the main window only creates (``main_window.py`` has no room for a line each).
"""

from __future__ import annotations

from .adsorption_energy_controller import AdsorptionEnergyController
from .structure3d_controller import Structure3DController
from .summary_export_controller import SummaryExportController


def tool_controllers(
    window,
) -> tuple[Structure3DController, AdsorptionEnergyController, SummaryExportController]:
    return (
        Structure3DController.for_window(window),
        AdsorptionEnergyController.for_window(window),
        SummaryExportController.for_window(window),
    )
