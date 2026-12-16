"""The series of a convergence test (spec 147): the values it runs and the base input its script reads.

Lain writes one input and the script (``qsub/convergence.qsub.j2``) makes the others on the cluster, by
changing the numbers of ``ecutwfc`` and ``ecutrho``, or the mesh, in a copy of it. What both compute has
to agree, so this module does what the script's awk does:

- the cutoffs are ``start + i * step`` (never a running sum) up to ``stop``, with ``EDGE`` of tolerance
  for a step such as 0.1, written with ``%.10g`` (``number_text``);
- ``sets_cutoff`` and ``sets_mesh`` say whether the script finds the place to change: one ``key =
  number`` out of a comment, one ``K_POINTS automatic`` with six integers under it. ``write_cutoff`` and
  ``write_mesh`` leave the base in that form whatever the SCF looked like.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ...i18n import _
from ..qe.input_edit import InputEditor
from .edits import put_mesh
from .kpath import KMesh

__all__ = [
    "CUTOFF_KEYS",
    "EcutSeries",
    "mesh_text",
    "number_text",
    "parse_meshes",
    "sets_cutoff",
    "sets_mesh",
    "write_cutoff",
    "write_mesh",
]

CUTOFF_KEYS = ("ecutwfc", "ecutrho")
EDGE = 1e-6  # of a step: 40 + 10 * 0.1 is 41, whatever the rounding
MAX_STEPS = 1e9  # a step next to zero must not overflow the count
LISTED = 3  # the values the summary shows before "…" and the last one
_INTEGER = re.compile(r"-?[0-9]+")
_BLANK = re.compile(r"[ \t\r]*(?:[!#].*)?")
_CARD = re.compile(r"[ \t]*k_points\b")
_AUTOMATIC = re.compile(r"[ \t]*k_points[ \t]*[({]?[ \t]*automatic")
_MESH = re.compile(r"[ \t]*[0-9]+(?:[ \t]+[0-9]+){5}(?:[ \t\r]|$)")


def number_text(value: float) -> str:
    """``value`` as the script writes it (awk's ``%.10g``): ``40``, ``42.5``, ``191.25``."""
    return f"{value:.10g}"


@dataclass(frozen=True)
class EcutSeries:
    """The cutoffs of a test, in Ry, with ``ecutrho = factor * ecutwfc``. The numbers are checked by the
    type (positive, ``start <= stop``) before one is made."""

    start: float
    stop: float
    step: float
    factor: float

    @property
    def count(self) -> int:
        return int(min((self.stop - self.start) / self.step, MAX_STEPS) + EDGE) + 1

    def ecutwfc(self, index: int) -> float:
        return self.start + index * self.step

    def pair(self, index: int) -> tuple[str, str]:
        """``ecutwfc`` and ``ecutrho`` of the run ``index``, as the script writes them."""
        ecutwfc = self.ecutwfc(index)
        return number_text(ecutwfc), number_text(ecutwfc * self.factor)

    def summary(self) -> str:
        """``10 cálculos: 40, 50, 60, …, 130 Ry``."""
        count = self.count
        shown = range(count) if count <= LISTED + 1 else range(LISTED)
        values = [number_text(self.ecutwfc(index)) for index in shown]
        if count > LISTED + 1:
            values += ["…", number_text(self.ecutwfc(count - 1))]
        return _("{count} cálculos: {values} Ry").format(count=count, values=", ".join(values))


def mesh_text(mesh: KMesh) -> str:
    """The body line of ``K_POINTS automatic``: ``2 2 1 0 0 0``."""
    return mesh.card()[1][0]


def _mesh(line: str) -> KMesh | None:
    """The mesh of a line as typed; None when it is not three or six integers (ASCII digits only)."""
    tokens = line.split()
    if len(tokens) not in (3, 6) or not all(_INTEGER.fullmatch(token) for token in tokens):
        return None
    return KMesh.parse(line)


def parse_meshes(text: str) -> tuple[list[KMesh], list[str]]:
    """The meshes of ``text``, one per line in the order typed, and what is wrong with it. A blank line
    is skipped but counted: a problem names the line as the field shows it."""
    meshes: list[KMesh] = []
    problems: list[str] = []
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        mesh = _mesh(line)
        if mesh is None:
            problem = _("Linha {n}: use n1 n2 n3 ou n1 n2 n3 s1 s2 s3").format(n=number)
        elif min(mesh.n) < 1:
            problem = _("Linha {n}: n1, n2 e n3 devem ser ao menos 1").format(n=number)
        elif any(shift not in (0, 1) for shift in mesh.shift):
            problem = _("Linha {n}: os deslocamentos s1, s2 e s3 são 0 ou 1").format(n=number)
        elif mesh in meshes:
            problem = _("Linha {n}: a malha {mesh} está repetida").format(
                n=number, mesh=mesh_text(mesh)
            )
        else:
            meshes.append(mesh)
            continue
        problems.append(problem)
    if len(meshes) < 2 and not problems:
        problems.append(_("Digite ao menos duas malhas de k-points, uma por linha"))
    return meshes, problems


# -- the base input --------------------------------------------------------------------------------
def _code(text: str) -> list[str]:
    """The lines of ``text`` as the script's awk reads a namelist: lowercase, up to the first ``!``."""
    return [line.split("!", 1)[0].lower() for line in text.split("\n")]


def sets_cutoff(text: str, key: str) -> bool:
    """Whether the script can change ``key``: set once in the whole input, with a plain number."""
    assigned = re.compile(rf"(?:^|[ \t,]){key}[ \t]*=")
    number = re.compile(rf"(?:^|[ \t,]){key}[ \t]*=[ \t]*[0-9.][-+0-9.de]*(?=[ \t\r,/]|$)")
    lines = _code(text)
    return (
        sum(len(assigned.findall(line)) for line in lines) == 1
        and sum(len(number.findall(line)) for line in lines) == 1
    )


def sets_mesh(text: str) -> bool:
    """Whether the script can change the mesh: one ``K_POINTS`` card, ``automatic``, with the six
    integers on the first line under it that is neither blank nor a comment."""
    lines = text.lower().split("\n")
    cards = [index for index, line in enumerate(lines) if _CARD.match(line)]
    if len(cards) != 1 or not _AUTOMATIC.match(lines[cards[0]]):
        return False
    body = lines[cards[0] + 1 :]
    first = next((line for line in body if not _BLANK.fullmatch(line)), "")
    return _MESH.match(first) is not None


def write_cutoff(editor: InputEditor, key: str, value: str) -> None:
    """``key = value`` in ``&SYSTEM``, where it stands; an entry the script would not find (repeated,
    with a sign, on the next line) is written again on a line of its own."""
    editor.set("system", key, value)
    if not sets_cutoff(editor.text(), key):
        editor.remove("system", key)
        editor.set("system", key, value)


def write_mesh(editor: InputEditor, mesh: KMesh) -> None:
    """``K_POINTS automatic`` with ``mesh``, in place of whatever card the input has."""
    put_mesh(editor, mesh)
    if not sets_mesh(editor.text()):
        editor.replace_card("K_POINTS", *mesh.card())
