"""Parameters of the convergence test figure and the fields of its panel."""

from __future__ import annotations

from dataclasses import dataclass, field

from ....i18n import _
from ..params import COMMON_FIELDS, CommonParams, ParamField, style_field

SECTION = "convergence"
TOLERANCE_MIN = 1e-6  # Ry; the energies have 8 decimals


@dataclass
class ConvergenceParams(CommonParams):
    show_legend: bool = True  # the legend says where the energy converged
    tolerance: float = 0.001  # Ry, of the total energy
    show_line: bool = True
    show_delta: bool = True
    xmin: float | None = None
    xmax: float | None = None
    energy_color: str = field(default="#38bdf8", metadata={"kind": "color"})
    delta_color: str = field(default="#10b981", metadata={"kind": "color"})
    threshold_color: str = field(default="#f43f5e", metadata={"kind": "color"})


def convergence_fields(by_mesh: bool) -> list[ParamField]:
    cutoff = {"minimum": 0, "maximum": 1e4, "step": 5, "decimals": 2, "optional": True}
    return [
        ParamField(
            "tolerance",
            _("Tolerância |ΔE| (Ry)"),
            SECTION,
            "float",
            minimum=TOLERANCE_MIN,
            maximum=10,
            step=0.0005,
            decimals=6,
            tooltip=_(
                "Diferença de energia total entre um ponto e o anterior. O teste convergiu no "
                "primeiro ponto a partir do qual todas as diferenças seguintes cabem nela."
            ),
        ),
        ParamField("show_line", _("Linha de convergência"), SECTION, "bool"),
        ParamField("show_delta", _("Painel |ΔE|"), SECTION, "bool"),
        # On the axis of the meshes the limits are places in a list: only the toolbar sets them.
        *(
            []
            if by_mesh
            else [
                ParamField("xmin", _("ecutwfc mín. (Ry)"), "x_axis", "float", **cutoff),
                ParamField("xmax", _("ecutwfc máx. (Ry)"), "x_axis", "float", **cutoff),
            ]
        ),
        style_field(),
        ParamField("energy_color", _("Cor energia"), "style", "color"),
        ParamField("delta_color", _("Cor |ΔE|"), "style", "color"),
        ParamField("threshold_color", _("Cor da linha"), "style", "color"),
        *COMMON_FIELDS,
    ]
