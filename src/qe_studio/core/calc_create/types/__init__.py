"""The calculation types of "Criar cálculo" (spec 25 R3): a module per type plus this registry.

A new type is a module with a ``CalcType`` subclass (and its templates) registered here.
"""

from __future__ import annotations

from .ads_energy import AdsEnergyType
from .adsorption import AdsorptionType
from .bandas import BandasType
from .base import (
    DEFAULT_MODE,
    MODES,
    CalcPlan,
    CalcType,
    FormField,
    Mode,
    PlannedFile,
    field_problems,
    resolve,
    shown_fields,
    visible_fields,
)
from .charge import ChargeType
from .charge_diff import ChargeDiffType
from .convergence import ConvergenceType
from .files import InputFile
from .pdos import PdosType
from .relax import RelaxType
from .scf import ScfType
from .slab import SlabType
from .supercell import SupercellType
from .table import FieldTable
from .thermo_pw import ThermoPwType
from .wannier90 import Wannier90Type

__all__ = [
    "DEFAULT_MODE",
    "MODES",
    "REGISTRY",
    "CalcPlan",
    "CalcType",
    "FieldTable",
    "FormField",
    "InputFile",
    "Mode",
    "PlannedFile",
    "by_id",
    "field_problems",
    "resolve",
    "shown_fields",
    "visible_fields",
]

REGISTRY: tuple[CalcType, ...] = (
    ScfType(),
    ConvergenceType(),
    RelaxType(),
    ThermoPwType(),
    BandasType(),
    PdosType(),
    Wannier90Type(),
    ChargeType(),
    ChargeDiffType(),
    SlabType(),
    SupercellType(),
    AdsorptionType(),
    AdsEnergyType(),
)


def by_id(type_id: str) -> CalcType:
    """The registered type ``type_id``; KeyError when there is none."""
    for calc_type in REGISTRY:
        if calc_type.id == type_id:
            return calc_type
    raise KeyError(type_id)
