"""Wannier90 (BoltzWann) (spec 111): SCF, NSCF on the full mesh, pw2wannier90.x, wannier90.x and postw90.x.

The folder is the user's protocol (the run of ``wannier90.qsub``, in this order):

1. ``scf_<prefix>.in``: the SCF itself.
2. ``nscf_<prefix>.in``: the SCF with ``calculation = 'nscf'`` on every point of the mesh, written out
   (``K_POINTS crystal``, the list of Wannier90's ``kmesh.pl``), with ``nosym`` and ``noinv`` so pw.x
   keeps them all, ``nbnd`` bands and ``diago_full_acc`` (the empty bands Wannier90 uses converged as
   well as the occupied ones). Occupations stay as the SCF has them, but tetrahedra, which pw.x accepts
   only with an automatic mesh.
3. ``wannier90.x -pp <seed>.win``: writes ``<seed>.nnkp`` (which k-points are neighbours).
4. ``<seed>.pw2wan.in``: pw2wannier90.x writes the overlaps and projections from the NSCF.
5. ``wannier90.x <seed>.win``: the Wannier functions; then ``postw90.x <seed>.win``: BoltzWann's transport.

``<seed>.win`` comes from the user's template, where only the keys their protocol sets change (``win.py``,
``seed.win.j2``), with enough iterations for wannier90.x to converge (spec 126). The optional bands and
PDOS folders (spec 112, ``wannier90_folders.py``) fill the gap edges the windows start from, the band path
and ``num_wann``; with a folder, ``geracao.md`` says what was taken from where. The initial projections
are random, SCDM (spec 126, ``wannier90_scdm.py``) or the orbitals of the PDOS (spec 142,
``wannier90_orbitals.py``): SCDM writes ``auto_projections`` in the ``.win`` and its four keys in the
``pw2wan.in``, μ and σ from the PDOS folder when Vitale's rule holds; the orbitals add a line per species
after ``random`` and make ``num_wann`` their sum. ``num_bands`` is not on their list but must equal the NSCF's ``nbnd``: pw2wannier90.x
passes every band of the NSCF and, with no ``exclude_bands``, wannier90.x stops on any other value. The
seed is the SCF's ``prefix`` as a file name; the ``.win`` has no "Nome do arquivo" field, since the
``.nnkp``, ``.mmn``, ``.amn``, ``.wout`` and ``.wpout`` are all named after it.

Only one spin channel: an ``nspin = 2`` SCF would need pw2wannier90.x and Wannier90 once per channel, and a
noncollinear one ``spinors`` in the ``.win``; both are refused in step 1.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from ....i18n import _
from ...qe.input_edit import InputEditor
from ..edits import (
    ensure_disk_io,
    ensure_smearing,
    is_true,
    put_number,
    put_string,
    put_true,
)
from ..kpath import KMesh, KPath
from ..render import render
from ..scf_info import ScfInfo
from ..surface.report import decimal
from ..unit import UNIT_OUTDIR
from ..wannier.geometry import BULK, direction_notes, periodicity, periodicity_notes
from ..wannier.kmesh import qe_card
from ..wannier.kpath import CELL_DIFFERS, cell_differs, path_from_bands
from ..wannier.num_wann import bands_top_checks, count_wannier, window_checks
from ..wannier.orbitals import PdosProjections
from ..wannier.win import UNLABELLED, parse_boltz_kmesh, unlabelled_points, win_values
from ..wannier.windows import (
    ENERGY_KEYS,
    NO_FERMI,
    Windows,
    edge_notes,
    order_problems,
    tail_problems,
    windows,
)
from .base import CalcType, FormField, PlannedFile, Work
from .files import InputFile, pw_input, unit_stem
from .scf import KEY as SCF_KEY
from .scf import scf_input
from .wannier90_fields import (
    BOLTZ_2D_DIR,
    BOLTZ_KMESH,
    FILL,
    KPATH,
    MESH,
    NBND,
    NSCF,
    NUM_WANN,
    PDOS_DIR,
    PROJECTIONS,
    PW2WAN,
    RANDOM,
    SHIFT_IGNORED,
    WIN,
    energy_labels,
    nscf_fields,
    num_wann_label,
    win_fields,
)
from .wannier90_folders import TYPED, Filled, edges_of, fermi_of, filled, report
from .wannier90_orbitals import (
    orbital_checks,
    pdos_orbitals,
    projection_data,
    report_block,
)
from .wannier90_orbitals import report_lines as orbital_lines
from .wannier90_scdm import projections, pw2wan_values, report_lines

WIN_TEMPLATE = "qe/wannier90/seed.win.j2"
PW2WAN_TEMPLATE = "qe/wannier90/pw2wan.in.j2"
WIN_SUFFIX = ".win"

SPIN_REFUSED = _(
    "O tipo Wannier90 não trata spin polarizado (nspin = 2): o pw2wannier90.x roda uma vez por canal"
)
NONCOLLINEAR_REFUSED = _(
    "O tipo Wannier90 não trata cálculos não colineares (noncolin = .true.): o .win precisaria de "
    "spinors = true"
)
NO_STRUCTURE = _("O tipo Wannier90 precisa da estrutura do SCF: {reason}")
BAD_KMESH = _("kmesh do BoltzWann inválido: {value} (use 1 ou 3 inteiros positivos)")
TOO_MANY_WANN = _("num_wann não pode passar de num_bands ({n})")
TOO_FEW_WANN = _("num_wann deve ser ao menos 1")
COUNTED = _("contado na pasta de PDOS ({name}), janela externa de {low} a {high} eV")
SUMMED = _("soma das projeções da pasta de PDOS ({name}), janela externa de {low} a {high} eV")
PATH_FROM_BANDS = _("caminho da pasta de bandas ({name})")
ODD_ELECTRONS = _(
    "O SCF base tem {n} elétrons com nspin = 1: um número ímpar põe o E_F numa banda plana de "
    "spin não pareado, e o BoltzWann veria um metal falso. Confira com um SCF polarizado"
)


def seed_of(scf: ScfInfo) -> str:
    """The seedname of every Wannier90 file: the SCF's ``prefix`` as a file name."""
    return unit_stem(scf.prefix)


class Wannier90Type(CalcType):
    id: ClassVar[str] = "wannier90"
    label: ClassVar[str] = _("Wannier90 (BoltzWann)")
    badge: ClassVar[str] = "W90"
    badge_style: ClassVar[str] = "w90"
    summary: ClassVar[str] = _("Transporte e funções de Wannier")
    folder_prefix: ClassVar[str] = "Wannier90"
    script_stem: ClassVar[str] = "wannier90"
    script_template: ClassVar[str] = "qsub/wannier90.qsub.j2"
    input_templates: ClassVar[tuple[str, ...]] = (WIN_TEMPLATE, PW2WAN_TEMPLATE)

    def input_files(
        self, scf: ScfInfo, name: str = "", scfs: tuple[ScfInfo, ...] = ()
    ) -> list[InputFile]:
        seed = seed_of(scf)
        return [
            scf_input(scf),
            pw_input(NSCF, "nscf", scf, "NSCF"),
            InputFile(PW2WAN, f"{seed}.pw2wan.in", "pw2wannier90"),
            InputFile(WIN, f"{seed}{WIN_SUFFIX}", "Wannier90", fixed=True),
        ]

    def check_scf(self, scf: ScfInfo) -> str | None:
        if scf.spin:
            return SPIN_REFUSED
        if is_true(scf.value("system", "noncolin")):
            return NONCOLLINEAR_REFUSED
        if scf.crystal is None:
            return NO_STRUCTURE.format(reason=scf.structure_problem)
        return None

    def input_fields(self, scf: ScfInfo) -> list[FormField]:
        return [*nscf_fields(scf), *win_fields(scf)]

    def field_data(self, field_id: str, scf: ScfInfo, values: Mapping[str, Any]) -> Any:
        """The choices of the projections that are off for the PDOS folder chosen (spec 142 R4)."""
        if field_id == PROJECTIONS:
            return projection_data(values.get(PDOS_DIR))
        return super().field_data(field_id, scf, values)

    def script_values(self, work: Work) -> dict[str, Any]:
        return {
            "pw_runs": [work.run(SCF_KEY), work.run(NSCF)],
            "pw2wan": work.run(PW2WAN),
            "seed": seed_of(work.scf),
        }

    def inputs(self, work: Work) -> list[PlannedFile]:
        """The four inputs, always (an empty field leaves its value empty and an error), and
        ``geracao.md`` when a folder is filled."""
        scf_editor = work.editor()
        scf_name = work.name(SCF_KEY)
        work.notes.extend(f"{scf_name}: {note}" for note in ensure_disk_io(scf_editor))
        if _odd(work.scf.scf_electrons):
            work.notes.append(ODD_ELECTRONS.format(n=round(work.scf.scf_electrons or 0)))
        mesh = _mesh(work)
        nscf_editor = _nscf(work, mesh)
        found = filled(work.values)
        values, energies, num_wann, orbitals = _win(work, mesh, found)
        chosen = projections(work, found.pdos)  # after the energies: its fields close the tab
        values["auto_projections"] = chosen.scdm
        pw2wan = render(
            PW2WAN_TEMPLATE,
            {
                "outdir": UNIT_OUTDIR,
                "prefix": work.scf.prefix,
                "seedname": seed_of(work.scf),
                "scdm": pw2wan_values(chosen),
            },
        )
        files = [
            work.pw_file(SCF_KEY, scf_editor),
            work.pw_file(NSCF, nscf_editor),
            work.planned(PW2WAN, "qe_input", pw2wan),
            work.planned(WIN, "qe_input", render(WIN_TEMPLATE, values)),
        ]
        if found.any_folder or chosen.choice != RANDOM:
            lines = [*report_lines(chosen), *orbital_lines(orbitals, num_wann)]
            files.append(report(found, energies, num_wann, (), lines, report_block(orbitals)))
        return files


def _odd(electrons: float | None) -> bool:
    """Whether the SCF's output counts an odd number of electrons (the ``nspin = 1`` the type accepts
    pairs them two by two)."""
    return (
        electrons is not None
        and abs(electrons - round(electrons)) < 1e-3
        and round(electrons) % 2 == 1
    )


def _mesh(work: Work) -> KMesh | None:
    """The mesh of the NSCF and of the ``.win``, None when it is missing or unusable (an error)."""
    mesh: KMesh | None = work.values[MESH]
    if mesh is None:
        return None
    problems = mesh.problems()
    if problems:
        for problem in problems:
            work.problem(MESH, problem)
        return None
    if any(mesh.shift):
        work.advise(MESH, SHIFT_IGNORED)
    return mesh


def _nscf(work: Work, mesh: KMesh | None) -> InputEditor:
    """The NSCF: the SCF on every point of the mesh, written out, with the bands Wannier90 gets."""
    editor = work.editor()
    name = work.name(NSCF)
    put_string(editor, "control", "calculation", "nscf")
    # Every k-point of the list must stay: pw.x would otherwise fold it by symmetry (nosym) and by
    # time reversal (noinv), and Wannier90 needs the whole mesh.
    put_true(editor, "system", "nosym")
    put_true(editor, "system", "noinv")
    if work.values[NBND] is not None:
        put_number(editor, "system", NBND, work.values[NBND])
    # The empty bands go into the Wannier functions: converge them as tightly as the occupied ones.
    put_true(editor, "electrons", "diago_full_acc")
    occupations = (editor.get("system", "occupations") or "").strip().lower()
    if occupations.startswith("tetrahedra"):
        # pw.x refuses tetrahedra with a list of k-points ("tetrahedra need automatic k-point grid",
        # QE:PW/src/setup.f90:598), and this list is explicit.
        work.notes.extend(f"{name}: {note}" for note in ensure_smearing(editor))
    if mesh is not None:
        editor.replace_card("K_POINTS", *qe_card(mesh))
    work.notes.extend(f"{name}: {note}" for note in ensure_disk_io(editor, "pw2wannier90.x"))
    return editor


def _boltz_2d_dir(work: Work) -> str:
    """The value chosen and the warnings of the structure: the slab does not fit BoltzWann's 2D
    treatment (the value is not ``no``), or the value is not the slab's own direction."""
    value = work.values[BOLTZ_2D_DIR] or "no"
    crystal = work.scf.crystal
    found = periodicity(crystal) if crystal is not None else BULK
    if value != "no":
        for note in periodicity_notes(found):
            work.advise(BOLTZ_2D_DIR, note)
    for note in direction_notes(found, value):
        work.advise(BOLTZ_2D_DIR, note)
    return value


def _boltz_kmesh(work: Work) -> str:
    typed = work.values[BOLTZ_KMESH]
    kmesh = parse_boltz_kmesh(typed)
    if kmesh is None:
        work.problem(BOLTZ_KMESH, BAD_KMESH.format(value=typed or ""))
        return typed or ""
    return kmesh


def _warn(work: Work, found: Filled, warnings: list[tuple[str, str]]) -> None:
    """Each (field, warning) under its field, and in ``geracao.md``."""
    for field_id, text in warnings:
        work.advise(field_id, text)
        found.warnings.append(text)


def _energies(work: Work, found: Filled) -> Windows:
    """The six energies in force: typed, or by the rules from the gap edges (the bands folder, the
    PDOS folder or the SCF's output); the computed ones go to ``work.auto`` (the window shows them),
    an energy nothing gives is asked for, and the checks become errors and warnings."""
    scf = work.scf
    _warn(work, found, [*fermi_of(scf, found), *edges_of(scf, found)])
    typed = {key: work.values[key] for key in ENERGY_KEYS}
    if found.edges is None and any(value is None for value in typed.values()):
        work.notes.append(NO_FERMI)
    found_windows = windows(found.edges, typed=typed)
    values = found_windows.by_key()
    for key in found_windows.rules:
        work.auto[key] = values[key]
    labels = energy_labels(scf)
    for key in ENERGY_KEYS:
        if values[key] is None:
            work.problem(key, FILL.format(label=labels[key]))
    for key, text in order_problems(values):
        work.problem(key, text)
    notes = edge_notes(found.edges, found_windows) if found.from_scf else []
    for key, text in [*tail_problems(values), *notes]:
        work.advise(key, text)
    return found_windows


def _num_wann(
    work: Work, found: Filled, energies: Windows
) -> tuple[int | None, PdosProjections | None]:
    """``num_wann``: typed, else counted in the PDOS folder on the outer window in force (with the
    orbitals of the PDOS as the projections, the sum of their functions, spec 142); checked against
    ``num_bands`` (= ``nbnd``), as there cannot be more Wannier functions than the bands they are built
    from, and against the PDOS NSCF's bands in the windows (warnings). Also the projections of the PDOS
    when they are the method chosen."""
    num_wann, num_bands = work.values[NUM_WANN], work.values[NBND]
    pdos = found.pdos
    window = (energies.win_min, energies.win_max)
    if pdos is not None and window[0] is not None and window[1] is not None:
        found.count = count_wannier(pdos, (window[0], window[1]))
        _warn(work, found, [(NUM_WANN, note) for note in found.count.notes])
    orbitals = pdos_orbitals(work, found)
    if pdos is not None and found.count is not None and num_wann is None:
        counted = orbitals.functions if orbitals is not None else found.count.num_wann
        if counted > 0:
            num_wann = work.auto[NUM_WANN] = counted
            found.num_wann_source = (SUMMED if orbitals is not None else COUNTED).format(
                name=pdos.path.name,
                low=decimal(window[0] or 0.0, 3),
                high=decimal(window[1] or 0.0, 3),
            )
    if pdos is None and found.bands is not None:  # no NSCF eigenvalues: the top band stands in
        _warn(work, found, bands_top_checks(found.bands.ranges, num_bands, energies.win_max))
    if num_wann is None:
        work.problem(NUM_WANN, FILL.format(label=num_wann_label()))
        return None, orbitals
    found.num_wann_source = found.num_wann_source or TYPED
    if orbitals is not None:
        orbital_checks(work, orbitals, num_wann)
    if num_wann < 1:
        work.problem(NUM_WANN, TOO_FEW_WANN)
    elif num_bands is not None and num_wann > num_bands:
        work.problem(NUM_WANN, TOO_MANY_WANN.format(n=num_bands))
    if pdos is not None:
        _warn(work, found, window_checks(pdos.eigenvalues, energies.by_key(), num_wann))
    return num_wann, orbitals


def _path(work: Work, found: Filled) -> KPath | None:
    """The band path: typed, else the bands folder's (``work.auto``); asked for without either."""
    path: KPath | None = work.values[KPATH]
    if path is not None:
        found.path_source = TYPED
        for problem in path.problems():
            work.problem(KPATH, problem)
        for position in unlabelled_points(path):
            work.advise(KPATH, UNLABELLED.format(n=position))
        return path
    bands = found.bands
    computed, notes = path_from_bands(bands) if bands is not None else (None, [])
    _warn(work, found, [(KPATH, note) for note in notes])
    if bands is None or computed is None:
        for problem in KPath(()).problems():
            work.problem(KPATH, problem)
        return None
    crystal = work.scf.crystal
    if cell_differs(bands, crystal.cell if crystal is not None else None):
        _warn(work, found, [(KPATH, CELL_DIFFERS)])
    work.auto[KPATH] = computed
    found.path_source = PATH_FROM_BANDS.format(name=bands.path.name)
    return computed


def _win(
    work: Work, mesh: KMesh | None, found: Filled
) -> tuple[dict[str, Any], Windows, int | None, PdosProjections | None]:
    """The variables of the ``.win`` template, the energies, ``num_wann`` in force and the projections
    of the PDOS when chosen (the energies first: ``num_wann`` and the orbitals are counted in the outer
    window)."""
    boltz_2d_dir = _boltz_2d_dir(work)
    boltz_kmesh = _boltz_kmesh(work)
    energies = _energies(work, found)
    num_wann, orbitals = _num_wann(work, found, energies)
    values = win_values(
        boltz_2d_dir=boltz_2d_dir,
        boltz_kmesh=boltz_kmesh,
        found=energies,
        num_bands=work.values[NBND],
        num_wann=num_wann,
        crystal=work.scf.crystal,
        path=_path(work, found),
        mesh=mesh,
    )
    values["projection_lines"] = orbitals.lines() if orbitals is not None else []
    return values, energies, num_wann, orbitals
