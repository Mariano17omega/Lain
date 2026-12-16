"""K-points of the generated inputs (spec 25 R5): a band path as ``K_POINTS crystal_b`` and a manual
mesh as ``K_POINTS automatic``.

The band path is typed by the user (spec 27-2) as the lines of the card itself (spec 150):
``parse_path`` reads them and ``format_path`` writes them. Two checks use the SCF's cell: ``collapsed_segments``
finds the segments bands.x would draw with no extent on its x axis (it takes a step more than 5× the
previous one for a jump between disconnected segments) and ``distribute`` sets the points of each
segment from its length, which keeps the steps even.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace

import numpy as np

from ...i18n import _
from ..qe.bands_x import path_coordinates

__all__ = [
    "DEFAULT_NPTS",
    "MAX_NPTS",
    "CollapsedSegment",
    "KMesh",
    "KPath",
    "KPoint",
    "ParsedPath",
    "PointLine",
    "SegmentProgress",
    "collapse_note",
    "collapsed_segments",
    "distribute",
    "format_path",
    "parse_path",
    "repeat_note",
    "repeated_points",
    "segment_progress",
    "to_card",
]

DEFAULT_NPTS = 20
MAX_NPTS = 1000  # per point: a stray zero would make a huge card
COLLAPSE_LIMIT = 0.5  # a segment that advances less than this share of its length is collapsed


@dataclass(frozen=True)
class KMesh:
    """A Monkhorst–Pack mesh: ``n1 n2 n3`` and the shifts ``s1 s2 s3`` (0 or 1)."""

    n: tuple[int, int, int]
    shift: tuple[int, int, int] = (0, 0, 0)

    @property
    def count(self) -> int:
        return self.n[0] * self.n[1] * self.n[2]

    def problems(self) -> list[str]:
        out = []
        if min(self.n) < 1:
            out.append(_("a rede de k-points precisa de n1, n2, n3 ≥ 1"))
        if any(s not in (0, 1) for s in self.shift):
            out.append(_("os deslocamentos da rede são 0 ou 1"))
        return out

    def card(self) -> tuple[str, list[str]]:
        """Option and body of ``K_POINTS automatic``."""
        return "automatic", [" ".join(str(v) for v in (*self.n, *self.shift))]

    @classmethod
    def parse(cls, text: str) -> KMesh | None:
        """``8 8 8`` or ``8 8 8 0 0 0`` (the body line of an automatic card); None otherwise."""
        try:
            values = [int(token) for token in text.split()]
        except ValueError:
            return None
        if len(values) not in (3, 6):
            return None
        n = (values[0], values[1], values[2])
        shift = (values[3], values[4], values[5]) if len(values) == 6 else (0, 0, 0)
        return cls(n, shift)


@dataclass(frozen=True)
class KPoint:
    label: str  # as it goes in the card's comment ("Gamma", "X"); may be empty
    frac: tuple[float, float, float]  # in units of the input's reciprocal vectors
    npts: int = DEFAULT_NPTS  # points to the next one


@dataclass(frozen=True)
class KPath:
    points: tuple[KPoint, ...]
    # Index i: the path jumps from point i to i + 1 (``X|U``), so point i weighs 1.
    breaks: frozenset[int] = frozenset()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()  # the lines of the typed text that could not be read

    def weights(self) -> list[int]:
        last = len(self.points) - 1
        return [
            1 if i == last or i in self.breaks else max(int(point.npts), 1)
            for i, point in enumerate(self.points)
        ]

    def problems(self) -> list[str]:
        if self.errors:
            return list(self.errors)
        if len(self.points) < 2:
            return [_("Defina ao menos 2 pontos do caminho")]
        return []


def _coordinate(value: float) -> str:
    return f"{value + 0.0: .8f}"  # + 0.0: no "-0.00000000"


def to_card(path: KPath) -> tuple[str, list[str]]:
    """Option and body of ``K_POINTS crystal_b``: the count, then ``f1 f2 f3 weight ! label``."""
    return "crystal_b", [str(len(path.points)), *_rows(path, path.weights())]


def _rows(path: KPath, weights: list[int]) -> list[str]:
    """One ``f1 f2 f3 weight ! label`` line per point."""
    rows = []
    for point, weight in zip(path.points, weights, strict=True):
        row = " ".join(_coordinate(v) for v in point.frac) + f" {weight:4d}"
        rows.append(f"{row}  ! {point.label}" if point.label.strip() else row)
    return rows


# -- the path as text ---------------------------------------------------------------------------------
@dataclass(frozen=True)
class PointLine:
    """Where a point was read: the text line (from 0) and the span of its number of points, with the
    blanks before it (rewriting that span keeps the column)."""

    line: int
    weight: tuple[int, int]


@dataclass(frozen=True)
class ParsedPath:
    path: KPath  # its ``errors`` name the lines of ``invalid``
    lines: tuple[PointLine, ...]  # one per point of ``path``
    invalid: tuple[int, ...] = ()  # the lines (from 0) that are not a point nor something to skip


class _LineError(ValueError):
    pass


def _number(token: str) -> float:
    """A finite number, with a decimal comma or a Fortran ``d`` exponent."""
    text = token.replace(",", ".").replace("d", "e").replace("D", "e")
    try:
        value = float(text) if "_" not in text else math.nan  # Python reads 1_0 as 10
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise _LineError(_("Valor inválido: {value}").format(value=token))
    return value


def _weight(token: str) -> int:
    """A whole number of points, also as the real pw.x reads (``20.0``)."""
    try:
        value = _number(token)
    except _LineError:
        value = math.nan
    if not (value.is_integer() and 0 <= value <= MAX_NPTS):
        raise _LineError(
            _("o número de pontos é um inteiro de 0 a {max}, não {value}").format(
                max=MAX_NPTS, value=token
            )
        )
    return int(value)


def _check_header(data: str) -> None:
    """A pasted ``K_POINTS`` line: only ``crystal_b`` has the coordinates of this text."""
    mode = re.sub(r"[{}()]", " ", data.strip()[len("K_POINTS") :]).split()
    if [word.lower() for word in mode] != ["crystal_b"]:
        raise _LineError(_("só K_POINTS crystal_b (coordenadas na base recíproca)"))


def parse_path(text: str) -> ParsedPath:
    """The band path typed as the lines of ``K_POINTS crystal_b``: ``k1 k2 k3 points [! label]``
    (``#`` too). Blank and comment lines are skipped, and so are the header and the count of a card
    pasted from an input. 0 or 1 point to the next one is a break. Never raises: a line that cannot
    be read is in ``path.errors``."""
    points: list[KPoint] = []
    lines: list[PointLine] = []
    weights: list[int] = []
    errors: list[str] = []
    invalid: list[int] = []
    counted = False
    for number, line in enumerate(text.split("\n")):
        marker = re.search(r"[!#]", line)
        data = line[: marker.start()] if marker else line
        tokens = list(re.finditer(r"\S+", data))
        if not tokens:
            continue
        try:
            if not points and tokens[0].group().upper().startswith("K_POINTS"):
                _check_header(data)
                continue
            if not points and not counted and len(tokens) == 1 and tokens[0].group().isdigit():
                counted = True
                continue
            if len(tokens) != 4:
                raise _LineError(
                    _("escreva k1 k2 k3 e o número de pontos; o rótulo vem depois de !")
                )
            frac = (
                _number(tokens[0].group()),
                _number(tokens[1].group()),
                _number(tokens[2].group()),
            )
            weight = _weight(tokens[3].group())
        except _LineError as exc:
            errors.append(_("Linha {n}: {error}").format(n=number + 1, error=exc))
            invalid.append(number)
            continue
        label = line[marker.end() :].strip() if marker else ""
        points.append(KPoint(label, frac, max(weight, 1)))
        lines.append(PointLine(number, (tokens[2].end(), tokens[3].end())))
        weights.append(weight)
    breaks = frozenset(i for i, weight in enumerate(weights[:-1]) if weight <= 1)
    path = KPath(tuple(points), breaks, errors=tuple(errors))
    return ParsedPath(path, tuple(lines), tuple(invalid))


def format_path(path: KPath) -> str:
    """``path`` as the text ``parse_path`` reads: the lines of its card, without the count. The last
    line keeps a number of at least 2 (the card writes 1, which pw.x ignores there), so that a point
    typed after it does not make a break."""
    weights = path.weights()
    if weights:
        npts = int(path.points[-1].npts)
        weights[-1] = min(npts, MAX_NPTS) if npts >= 2 else DEFAULT_NPTS
    return "\n".join(_rows(path, weights))


# -- the x axis of bands.x ----------------------------------------------------------------------------
@dataclass(frozen=True)
class SegmentProgress:
    """What bands.x does with the segment from vertex ``a`` to ``b``: its real length and how far
    the x axis advances over it (both in Å⁻¹)."""

    a: int
    b: int
    real: float
    advance: float


@dataclass(frozen=True)
class CollapsedSegment:
    a: int  # vertex the segment starts at (the editor marks its row)
    b: int
    lost: float  # share of its length that does not reach the x axis (0–1)


def _reciprocal(cell) -> np.ndarray | None:
    """Rows b1 b2 b3 in Å⁻¹ (with 2π) of ``cell`` (rows a1 a2 a3 in Å); None for a singular cell."""
    try:
        rec = 2 * np.pi * np.linalg.inv(np.asarray(cell, dtype=float)).T
    except (np.linalg.LinAlgError, ValueError, TypeError):
        return None
    return rec if rec.shape == (3, 3) and np.all(np.isfinite(rec)) else None


def _expand(path: KPath, rec: np.ndarray) -> tuple[np.ndarray, list[int]]:
    """The k points pw.x makes of the card (Cartesian, Å⁻¹) and where each vertex lands in them:
    ``weight`` steps from a vertex to the next, none after a break, the last vertex once."""
    frac = np.array([point.frac for point in path.points], dtype=float)
    weights = path.weights()
    pieces, index, count = [], [], 0
    for i, weight in enumerate(weights):
        index.append(count)
        if i == len(weights) - 1:
            pieces.append(frac[i : i + 1])
            count += 1
        else:
            t = (np.arange(weight) / weight)[:, None]
            pieces.append(frac[i] + t * (frac[i + 1] - frac[i]))
            count += weight
    return np.concatenate(pieces) @ rec, index


def segment_progress(path: KPath, cell) -> list[SegmentProgress]:
    """Real length and x advance of every segment bands.x sees (``bands_x.path_coordinates`` over the
    points pw.x makes). Never raises: fewer than 2 points, a singular cell or no steps give ``[]``."""
    rec = _reciprocal(cell)
    if rec is None or len(path.points) < 2:
        return []
    kcart, index = _expand(path, rec)
    if not np.all(np.isfinite(kcart)):
        return []
    steps = np.linalg.norm(np.diff(kcart, axis=0), axis=1)
    x = path_coordinates(kcart)
    weights = path.weights()
    out = []
    for a in range(len(path.points) - 1):
        if a in path.breaks or weights[a] < 2:  # a jump: not a segment
            continue
        real = float(steps[index[a] : index[a + 1]].sum())
        if real > 0:
            out.append(SegmentProgress(a, a + 1, real, float(x[index[a + 1]] - x[index[a]])))
    return out


def collapsed_segments(path: KPath, cell) -> list[CollapsedSegment]:
    """The segments that bands.x draws with less than half of their length on the x axis: a step
    more than 5× the previous one is taken for a jump and does not advance it."""
    return [
        CollapsedSegment(seg.a, seg.b, 1 - seg.advance / seg.real)
        for seg in segment_progress(path, cell)
        if seg.advance < COLLAPSE_LIMIT * seg.real
    ]


def _name(path: KPath, index: int) -> str:
    label = path.points[index].label.strip()
    if not label:
        return _("ponto {n}").format(n=index + 1)
    return "Γ" if label.lower() == "gamma" else label


def collapse_note(path: KPath, segment: CollapsedSegment) -> str:
    """The warning of a collapsed segment (plan note and row tooltip)."""
    return _(
        "Segmento {name}→{name_2} colapsa no eixo x do bands.x (passo maior que 5× o anterior): aumente os pontos do segmento anterior, reduza os deste ou use ‘Distribuir pelo comprimento’"
    ).format(name=_name(path, segment.a), name_2=_name(path, segment.b))


def repeated_points(path: KPath) -> list[int]:
    """The indexes ``i`` of the points equal to the next one, also across a break (``X|X``). pw.x then
    makes two equal consecutive k-points, and bands.x stops at the first of them and leaves its
    ``.gnu`` empty (``QE:PP/src/bands.f90:537-541``, L-05)."""
    return [
        i
        for i, (a, b) in enumerate(zip(path.points, path.points[1:], strict=False))
        if np.allclose(a.frac, b.frac, atol=1e-8)
    ]


def repeat_note(path: KPath, index: int) -> str:
    """The warning of a repeated point (plan note and row tooltip)."""
    return _(
        "Os pontos {name} e {name_2} do caminho são iguais: o pw.x gera k-points repetidos e o bands.x deixa o .gnu vazio; use o ponto uma vez só"
    ).format(name=_name(path, index), name_2=_name(path, index + 1))


def distribute(path: KPath, cell, density: float, min_pts: int = 2) -> KPath:
    """``path`` with the points of each segment set from its length: ``round(Å⁻¹ · density)``, at
    least ``min_pts``, at most ``MAX_NPTS``. The last point and the ones before a break do not count
    (weight 1 in the card) and keep their value; the rest of the path is untouched. A singular cell or
    a density that is not positive gives ``path`` back."""
    rec = _reciprocal(cell)
    if rec is None or not density > 0 or not np.isfinite(density):
        return path
    points = list(path.points)
    for i in range(len(points) - 1):
        if i in path.breaks:
            continue
        delta = (np.asarray(points[i + 1].frac) - np.asarray(points[i].frac)) @ rec
        length = float(np.linalg.norm(delta))
        if np.isfinite(length):
            npts = min(max(min_pts, 1, round(length * density)), MAX_NPTS)
            points[i] = replace(points[i], npts=npts)
    return replace(path, points=tuple(points))
