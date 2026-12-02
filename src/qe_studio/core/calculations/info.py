"""Calculation types without a plot module of their own: thermo_pw, Wannier90 (whose figures are the
modules of ``wannier90/module.py``, opened by "Gerar gráfico", spec 114) and the informational CALC
tag."""

from __future__ import annotations

from typing import ClassVar

from ...i18n import _
from ..sniff import FileKind, FileSniff
from .base import CalculationModule, FileRole, output_of
from .params import CommonParams


def _any_output(s: FileSniff) -> bool:
    return s.is_output


class ThermoPwModule(CalculationModule[None, CommonParams]):
    kind: ClassVar[str] = "thermo_pw"
    badge: ClassVar[str] = "TPW"
    display_name: ClassVar[str] = _("Thermo_pw")
    description: ClassVar[str] = _("Constantes elásticas e propriedades térmicas do thermo_pw")
    roles: ClassVar[tuple[FileRole, ...]] = (
        FileRole(
            "thermo_in",
            _("Entrada do thermo_pw (thermo_control)"),
            output_of(FileKind.THERMO_IN),
            anchor=True,
        ),
        FileRole(
            "thermo_out", _("Saída do thermo_pw"), output_of(FileKind.THERMO_OUT), anchor=True
        ),
        FileRole("pw_in", _("Entrada do pw.x lida pelo thermo_pw"), output_of(FileKind.PW_IN)),
    )


class Wannier90Module(CalculationModule[None, CommonParams]):
    kind: ClassVar[str] = "wannier90"
    badge: ClassVar[str] = "W90"
    display_name: ClassVar[str] = _("Wannier90")
    description: ClassVar[str] = _("Wannier90 e BoltzWann (transporte)")
    # Never a plot itself: "Gerar gráfico" opens its figures (spec 114), in this order.
    plottable: ClassVar[bool] = True
    selectable: ClassVar[bool] = False
    grid_cell: ClassVar[bool] = False
    figures: ClassVar[tuple[str, ...]] = (
        "w90_bands",
        "w90_dos",
        "w90_seebeck",
        "w90_sigma",
        "w90_sigma_s",
        "w90_k",
        "w90_kappa_e",
        "w90_pf",
        "w90_zte",
        "w90_kappa_l",
        "w90_zt",
    )
    roles: ClassVar[tuple[FileRole, ...]] = (
        FileRole("win", _("Entrada do Wannier90 (.win)"), output_of(FileKind.W90_WIN), anchor=True),
        FileRole("wout", _("Saída do wannier90.x"), output_of(FileKind.W90_OUT)),
        FileRole("wpout", _("Saída do postw90.x"), output_of(FileKind.POSTW90_OUT)),
        FileRole(
            "boltz",
            _("Dados do BoltzWann"),
            output_of(FileKind.BOLTZ_DATA),
            multiple=True,
            anchor=True,
        ),
        # The E_F the BoltzWann chemical potentials are measured from (spec 113): NSCF, then SCF.
        FileRole(
            "nscf_out", _("Saída NSCF (pw.x)"), output_of(FileKind.PW_OUT, "nscf"), ("nscf*.out",)
        ),
        FileRole(
            "scf_out", _("Saída SCF (pw.x)"), output_of(FileKind.PW_OUT, "scf"), ("scf*.out",)
        ),
    )


class CalcModule(CalculationModule[None, CommonParams]):
    kind: ClassVar[str] = "calc"
    badge: ClassVar[str] = "CALC"
    badge_token: ClassVar[str | None] = "calc"
    display_name: ClassVar[str] = _("Cálculo QE")
    description: ClassVar[str] = _("Saída do QE sem tipo plotável")
    fallback: ClassVar[bool] = True
    roles: ClassVar[tuple[FileRole, ...]] = (
        FileRole("output", _("Saída do Quantum ESPRESSO"), _any_output, multiple=True, anchor=True),
    )
