"""The sections of a thermo_pw output in the summary (spec 110 R2): elastic constants, compliances,
moduli, sound velocities and Debye.

Values are in thermo_pw's own units and decimals (kbar, 1/Mbar, m/s, K), the Hill moduli also in GPa
(10 kbar = 1 GPa); the thermal rows convert the Debye file's Ry/cell/K to J/(K·N·mol). Numbers keep
the decimal point.
"""

from __future__ import annotations

from ....i18n import _
from ..thermo_pw import J_PER_RY, DebyeThermal, Matrix6, ThermoOutput
from .model import SummaryRow, SummarySection

SAMPLES = range(100, 801, 100)  # K: one thermal row for each, the table's nearest
NEAREST = 2.0  # K: thermo_pw's default table goes in steps of 3 K (1, 4, 7…)


def thermo_sections(
    result: ThermoOutput | None, thermal: DebyeThermal | None
) -> list[SummarySection]:
    """Empty without elastic constants (the run stopped before them). ``thermal``: the Debye file
    beside the output, when it was read."""
    if result is None or result.elastic is None:
        return []
    sections = (
        (_("Constantes elásticas"), _elastic_rows(result)),
        (_("Compliâncias"), _compliance_rows(result)),
        (_("Módulos elásticos (Voigt / Reuss / Hill)"), _moduli_rows(result)),
        (_("Velocidades do som (Hill)"), _sound_rows(result)),
        (_("Debye"), _debye_rows(result, thermal)),
    )
    return [SummarySection(title, tuple(rows)) for title, rows in sections if rows]


def _matrix_row(label: str, matrix: Matrix6, result: ThermoOutput, key: str) -> SummaryRow:
    """Six children ``1: c11 c12 … c16``, in aligned columns."""
    children = tuple(
        SummaryRow(
            str(index),
            " ".join(f"{value:11.5f}" for value in row),
            line=result.lines.get(f"{key}.{index}"),
        )
        for index, row in enumerate(matrix, 1)
    )
    line = result.lines.get(key)
    return SummaryRow(label, "6 × 6", line=line, children=children, matrix=True)


def _elastic_rows(result: ThermoOutput) -> list[SummaryRow]:
    assert result.elastic is not None
    rows = [
        _matrix_row("C_ij (kbar)", result.elastic, result, "elastic"),
        SummaryRow(
            _("Íons"),
            _("congelados") if result.frozen_ions else _("relaxados"),
            line=result.lines.get("frozen_ions"),
        ),
    ]
    if result.pressure_kbar is not None:
        value = f"{result.pressure_kbar:.5f} kbar"
        rows.append(SummaryRow(_("Pressão estimada"), value, line=result.lines.get("pressure")))
    return rows


def _compliance_rows(result: ThermoOutput) -> list[SummaryRow]:
    if result.compliances is None:
        return []
    return [_matrix_row("S_ij (1/Mbar)", result.compliances, result, "compliances")]


def _moduli_rows(result: ThermoOutput) -> list[SummaryRow]:
    blocks = {"voigt": result.voigt, "reuss": result.reuss, "hill": result.hill}
    if not any(blocks.values()):
        return []

    def row(label: str, name: str, unit: str = "") -> SummaryRow | None:
        values = [getattr(block, name) if block else None for block in blocks.values()]
        if all(value is None for value in values):
            return None
        text = " / ".join("—" if value is None else f"{value:.5f}" for value in values)
        if unit:
            text = f"{text} {unit}"
            if (hill := values[-1]) is not None:
                text += f" ({hill / 10:.2f} GPa)"
        # the Hill line, else the first block that prints the value
        line = next(
            (
                found
                for kind in ("hill", "voigt", "reuss")
                if (found := result.lines.get(f"{kind}.{name}")) is not None
            ),
            None,
        )
        return SummaryRow(label, text, line=line)

    rows = [
        row(_("Volumétrico B"), "bulk", "kbar"),
        row(_("Young E"), "young", "kbar"),
        row(_("Cisalhamento G"), "shear", "kbar"),
        row(_("Poisson ν"), "poisson"),
        row(_("Pugh G/B"), "pugh"),
    ]
    if result.hill is not None and (modulus := result.hill.longitudinal) is not None:
        value = f"{modulus:.5f} kbar ({modulus / 10:.2f} GPa)"
        line = result.lines.get("hill.longitudinal")
        rows.append(SummaryRow(_("Longitudinal L"), value, line=line))
    return [found for found in rows if found is not None]


def _sound_rows(result: ThermoOutput) -> list[SummaryRow]:
    rows = []
    if (sound := result.sound) is not None:
        for label, name, value in (
            (_("Compressional V_P"), "vp", sound.vp),
            (_("Volumétrica V_B"), "vb", sound.vb),
            (_("Cisalhamento V_G"), "vg", sound.vg),
        ):
            if value is not None:
                line = result.lines.get(f"sound.{name}")
                rows.append(SummaryRow(label, f"{value:.3f} m/s", line=line))
    rows += [
        SummaryRow(_("Instabilidade"), sentence, "error", result.lines.get(f"unstable.{index}"))
        for index, sentence in enumerate(result.unstable)
    ]
    return rows


def _debye_rows(result: ThermoOutput, thermal: DebyeThermal | None) -> list[SummaryRow]:
    rows = [
        SummaryRow(label, f"{value:.3f} {unit}", line=result.lines.get(key))
        for label, key, value, unit in (
            (_("Temperatura de Debye"), "debye", result.debye, "K"),
            (_("Temperatura de Debye aproximada"), "debye_approx", result.debye_approx, "K"),
            (_("Velocidade média do som"), "debye_velocity", result.debye_velocity, "m/s"),
        )
        if value is not None
    ]
    if thermal is not None:
        rows += _thermal_rows(thermal)
    return rows


def _sampled(temperatures: tuple[float, ...]) -> list[int]:
    """The index of the table's row nearest to each of ``SAMPLES``, when one is near enough."""
    chosen: dict[int, None] = {}
    for target in SAMPLES:
        index = min(range(len(temperatures)), key=lambda i: abs(temperatures[i] - target))
        if abs(temperatures[index] - target) <= NEAREST:
            chosen[index] = None
    return list(chosen)


def _thermal_rows(thermal: DebyeThermal) -> list[SummaryRow]:
    """From the other file: no line to go to. Each row is labelled with the table's own T."""
    zero = _("{ry} Ry/célula · {kj} kJ/(N·mol)").format(
        ry=f"{thermal.zero_point_ry:.5f}", kj=f"{thermal.zero_point_kj:.5f}"
    )
    rows = [SummaryRow(_("Energia de ponto zero"), zero)]
    for index in _sampled(thermal.temperature):
        value = _("Cv {cv} · entropia {entropy} J/(K·N·mol)").format(
            cv=f"{thermal.cv[index] * J_PER_RY:.3f}",
            entropy=f"{thermal.entropy[index] * J_PER_RY:.3f}",
        )
        rows.append(SummaryRow(f"T = {thermal.temperature[index]:g} K", value))
    return rows
