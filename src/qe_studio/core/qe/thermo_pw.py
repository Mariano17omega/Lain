"""The elastic constants of a thermo_pw output and the files it writes beside it (spec 110 R1).

The output is read by label, never by position: the layout changes between versions of thermo_pw (6.8
and the one for QE 7.1 print no "Pugh Ratio" nor "Longitudinal modulus"). The labels are the ``WRITE``
of ``print_elastic_constants``, ``print_elastic_compliances``, ``print_macro_elasticity`` and
``print_sound_velocities`` (``lib/elastic_const.f90``) and of ``lib/debye_module.f90``. A later block of
a kind replaces the earlier one (``mur_lc_elastic_constants`` prints several).

``output_el_cons.dat`` (``write_elastic``) holds C_ij in kbar and S_ij in 1/kbar; the output prints
S_ij in 1/Mbar. The thermal file of the Debye model is in Ry per cell (and per K).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from ...i18n import _
from .. import cancel
from .units import number as qe_number

Matrix6 = tuple[tuple[float, ...], ...]  # six rows of six values

THERMAL_FILE = "therm_files/output_therm.dat_debye.g1"  # thermo_pw's default ``fl_therm``
J_PER_RY = 1312749.8  # of that file's header: Ry/cell → J/(N mol)

_NUMBER = r"(-?\d+(?:\.\d*)?(?:[EeDd][+-]?\d+)?)"
_DECIMAL = re.compile(r"-?\d+\.\d+")  # f12.5 columns may touch: never split on spaces
_MATRIX_ROW = re.compile(r"^\s*([1-6])(?=[\s-])(.*)$")
_VERSION = re.compile(r"Program THERMO_PW v\.\s*(\S+)")
_PRESSURE = re.compile(rf"Estimated pressure(?:\s*\(kbar\))?\s*{_NUMBER}")
_UNSTABLE = "The system is unstable"
_DENSITY = re.compile(rf"Density of this solid\s*{_NUMBER}\s*kg/m\^3")
_SOUND_HEADER = "Voigt-Reuss-Hill average; sound velocities"
_MATRIX_HEADERS = {"Elastic constants C_ij (kbar)": "elastic", "Elastic compliances": "compliances"}
_BLOCKS = {
    "Voigt approximation:": "voigt",
    "Reuss approximation:": "reuss",
    "Voigt-Reuss-Hill average of the two": "hill",
}
_MODULI = tuple(
    (name, needle, re.compile(rf"{needle}\s*{symbol}\s*=\s*{_NUMBER}"))
    for name, needle, symbol in (
        ("bulk", "Bulk modulus", "B"),
        ("young", "Young modulus", "E"),
        ("shear", "Shear modulus", "G"),
        ("poisson", "Poisson Ratio", "n"),
        ("pugh", "Pugh Ratio", "r"),
        ("longitudinal", "Longitudinal modulus", "L"),
    )
)
_VELOCITIES = tuple(
    (name, needle, re.compile(rf"{needle}\s*=\s*{_NUMBER}\s*m/s"))
    for name, needle in (("vp", "V_P"), ("vb", "V_B"), ("vg", "V_G"))
)
_SCALARS = tuple(
    (name, needle, re.compile(pattern))
    for name, needle, pattern in (
        ("atoms_per_cell", "number of atoms/cell", r"number of atoms/cell\s*=\s*(\d+)"),
        (
            "debye_approx",
            "approximate Debye temperature",
            rf"approximate Debye temperature is\s*{_NUMBER}",
        ),
        (
            "debye_velocity",
            "Average Debye sound velocity",
            rf"Average Debye sound velocity\s*=\s*{_NUMBER}",
        ),
        ("debye", "Debye temperature =", rf"^\s*Debye temperature =\s*{_NUMBER}"),
    )
)


@dataclass(frozen=True)
class Moduli:
    """One approximation of the macroscopic elasticity; the moduli in kbar."""

    bulk: float
    young: float
    shear: float
    poisson: float
    pugh: float | None = None  # G/B, not printed by every version
    longitudinal: float | None = None  # only in the Hill average


@dataclass(frozen=True)
class SoundVelocities:
    """m/s; None for the one thermo_pw calls unstable."""

    vp: float | None = None
    vb: float | None = None
    vg: float | None = None


@dataclass(frozen=True)
class ThermoOutput:
    version: str | None = None
    frozen_ions: bool = False  # of the elastic constants kept
    pressure_kbar: float | None = None
    elastic: Matrix6 | None = None  # C_ij, kbar
    compliances: Matrix6 | None = None  # S_ij, 1/Mbar
    voigt: Moduli | None = None
    reuss: Moduli | None = None
    hill: Moduli | None = None
    sound: SoundVelocities | None = None  # of the Hill average
    unstable: tuple[str, ...] = ()  # thermo_pw's own sentences
    debye_approx: float | None = None  # K, from B, G and ν
    debye: float | None = None  # K, from the average sound velocity
    debye_velocity: float | None = None  # m/s
    atoms_per_cell: int | None = None
    density: float | None = None  # kg/m³, "Density of this solid": of the unstrained cell
    job_done: bool = False
    # 1-based line of each value: "elastic", "elastic.1"…"elastic.6", "hill.bulk", "sound.vp",
    # "unstable.0", "debye"…
    lines: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class DebyeThermal:
    """The thermodynamics of the Debye model: energies in Ry/cell, entropy and Cv in Ry/cell/K."""

    zero_point_ry: float
    zero_point_kj: float  # kJ/(N mol), N the formula units of the cell
    debye_temperature: float  # K
    temperature: tuple[float, ...]
    energy: tuple[float, ...]
    free_energy: tuple[float, ...]
    entropy: tuple[float, ...]
    cv: tuple[float, ...]


class ThermoReader:
    """Feed it the lines of a thermo_pw output in order, then call ``finish()``."""

    def __init__(self) -> None:
        self._values: dict[str, object] = {}
        self._lines: dict[str, int] = {}
        self._blocks: dict[str, dict[str, float]] = {}  # "voigt" → {"bulk": …}
        self._block: str | None = None  # the moduli block being read
        self._sound: dict[str, float] | None = None
        self._unstable: dict[str, int] = {}  # sentence → line
        self._matrix: tuple[str, int, list[tuple[tuple[float, ...], int]]] | None = None
        self._frozen: int | None = None  # "Frozen ions" waiting for its C_ij
        self._pressure: tuple[float, int] | None = None

    def feed(self, line: str, number: int) -> None:
        if self._matrix is not None and self._feed_matrix(line, number):
            return
        if "Elastic co" in line and self._start_matrix(line, number):
            return
        if "Frozen ions" in line:
            self._frozen = number
        elif "Estimated pressure" in line and (match := _PRESSURE.search(line)):
            self._pressure = (qe_number(match.group(1)), number)
        elif self._start_block(line):
            return
        elif _SOUND_HEADER in line:
            self._block, self._sound, self._unstable = None, {}, {}
        elif _UNSTABLE in line:
            self._unstable[line.strip()] = number
        elif "-----" in line:
            self._block = None
        elif "not available" in line and "Debye" in line:
            self._drop("debye_approx" if "approximate" in line else "debye_velocity")
        elif "Density of this solid" in line and (match := _DENSITY.search(line)):
            self._set("density", qe_number(match.group(1)), number)  # no "=" in its line
        elif "JOB DONE" in line:
            self._set("job_done", True, number)
        elif "THERMO_PW v" in line and (match := _VERSION.search(line)):
            self._set("version", match.group(1), number)
        elif "=" in line or " is " in line:
            self._feed_value(line, number)

    def _set(self, key: str, value: object, line: int) -> None:
        self._values[key] = value
        self._lines[key] = line

    def _drop(self, key: str) -> None:
        self._values.pop(key, None)
        self._lines.pop(key, None)

    def _start_matrix(self, line: str, number: int) -> bool:
        for header, kind in _MATRIX_HEADERS.items():
            if header in line:
                self._matrix = (kind, number, [])
                return True
        return False

    def _feed_matrix(self, line: str, number: int) -> bool:
        """True when the line belongs to the matrix being read; anything else ends it."""
        assert self._matrix is not None
        kind, header, rows = self._matrix
        if not line.strip() or "i j=" in line:
            return True
        match = _MATRIX_ROW.match(line)
        values = _DECIMAL.findall(match.group(2)) if match else []
        if match is None or int(match.group(1)) != len(rows) + 1 or len(values) != 6:
            self._matrix = None  # cut or overflowed: the earlier complete one stays
            return False
        rows.append((tuple(float(value) for value in values), number))
        if len(rows) == 6:
            self._matrix = None
            self._commit(kind, header, rows)
        return True

    def _commit(self, kind: str, header: int, rows: list[tuple[tuple[float, ...], int]]) -> None:
        self._set(kind, tuple(values for values, _line in rows), header)
        for index, (_values, line) in enumerate(rows, 1):
            self._lines[f"{kind}.{index}"] = line
        if kind == "elastic":  # what was announced above it belongs to this matrix
            self._drop("frozen_ions")
            self._values.pop("pressure_kbar", None)
            self._lines.pop("pressure", None)
            if self._frozen is not None:
                self._set("frozen_ions", True, self._frozen)
            if self._pressure is not None:
                self._values["pressure_kbar"], self._lines["pressure"] = self._pressure
        self._frozen = self._pressure = None

    def _start_block(self, line: str) -> bool:
        if "approximation" not in line:
            return False
        for header, kind in _BLOCKS.items():
            if header in line:
                self._block, self._blocks[kind] = kind, {}
                for name, _needle, _pattern in _MODULI:
                    self._lines.pop(f"{kind}.{name}", None)
                return True
        return False

    def _feed_value(self, line: str, number: int) -> None:
        if self._block is not None:
            for name, needle, pattern in _MODULI:
                if needle in line and (match := pattern.search(line)):
                    self._blocks[self._block][name] = qe_number(match.group(1))
                    self._lines[f"{self._block}.{name}"] = number
                    return
        for name, needle, pattern in _VELOCITIES:
            if needle in line and (match := pattern.search(line)):
                if self._sound is None:
                    self._sound = {}
                self._sound[name] = qe_number(match.group(1))
                self._lines[f"sound.{name}"] = number
                return
        for name, needle, pattern in _SCALARS:
            if needle in line and (match := pattern.search(line)):
                text = match.group(1)
                value = int(text) if name == "atoms_per_cell" else qe_number(text)
                self._set(name, value, number)
                return

    def _moduli(self, kind: str) -> Moduli | None:
        """None for a block not printed or cut before its four moduli."""
        found = self._blocks.get(kind, {})
        if not {"bulk", "young", "shear", "poisson"} <= found.keys():
            return None
        return Moduli(**found)

    def finish(self) -> ThermoOutput:
        lines = dict(self._lines)
        lines |= {f"unstable.{i}": line for i, line in enumerate(self._unstable.values())}
        return ThermoOutput(
            **self._values,  # type: ignore[arg-type]
            voigt=self._moduli("voigt"),
            reuss=self._moduli("reuss"),
            hill=self._moduli("hill"),
            sound=None if self._sound is None else SoundVelocities(**self._sound),
            unstable=tuple(self._unstable),
            lines=lines,
        )


def parse_thermo_output(lines: Iterable[str]) -> ThermoOutput:
    """One pass over the lines of a thermo_pw output; what it does not print stays None."""
    reader = ThermoReader()
    for number, line in enumerate(cancel.checked(lines), 1):
        reader.feed(line, number)
    return reader.finish()


def _matrix(values: list[float]) -> Matrix6:
    return tuple(tuple(values[start : start + 6]) for start in range(0, 36, 6))


def read_elastic_file(path: Path) -> tuple[Matrix6, Matrix6]:
    """C_ij (kbar) and S_ij (1/kbar) of ``output_el_cons.dat`` (``write_elastic``: each row wraps
    after four values). Raises ``OSError``, or ``ValueError`` for another format."""
    tokens = Path(path).read_text(encoding="utf-8", errors="replace").split()
    try:
        values = [qe_number(token) for token in tokens]
    except ValueError:
        values = []
    if len(values) != 72:
        message = _("{name}: esperadas duas matrizes 6×6 de números")
        raise ValueError(message.format(name=Path(path).name))
    return _matrix(values[:36]), _matrix(values[36:])


_ZERO_POINT = re.compile(rf"Zero point energy:\s*{_NUMBER}\s*Ry/cell,\s*{_NUMBER}\s*kJ/\(N\s*mol\)")
_THERMAL_DEBYE = re.compile(rf"Debye temperature=\s*{_NUMBER}\s*K")


def read_debye_thermal(path: Path) -> DebyeThermal:
    """The file ``THERMAL_FILE``: a commented header, then ``T, energy, free energy, entropy, Cv``.
    Raises ``OSError``, or ``ValueError`` for another format."""
    header: list[str] = []
    rows: list[list[float]] = []
    bad = _("{name}: não é a tabela térmica do modelo de Debye").format(name=Path(path).name)
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in cancel.checked(handle):
            if line.lstrip().startswith("#"):
                header.append(line)
            elif line.strip():
                try:
                    row = [qe_number(token) for token in line.split()]
                except ValueError:
                    raise ValueError(bad) from None
                if len(row) != 5:
                    raise ValueError(bad)
                rows.append(row)
    text = "".join(header)
    zero, debye = _ZERO_POINT.search(text), _THERMAL_DEBYE.search(text)
    if zero is None or debye is None or not rows:
        raise ValueError(bad)
    columns = tuple(tuple(column) for column in zip(*rows, strict=True))
    return DebyeThermal(
        qe_number(zero.group(1)), qe_number(zero.group(2)), qe_number(debye.group(1)), *columns
    )
