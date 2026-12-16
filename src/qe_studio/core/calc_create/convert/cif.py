"""The CIF "Converter CIF para input do pw.x" starts from (spec 145 R2, R3): its cell, every atom of
it, and what was lost in making each site one atom.

ASE parses the file and gives the symmetry operations; the occupancies are summed here, site by site
of the expanded cell. ASE keeps them by the sites as listed, so two species written on equivalent
positions would become the first one listed, with nothing said.
"""

from __future__ import annotations

import io
import logging
import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ....i18n import _, ngettext
from ...cancel import Cancelled, check
from ...sniff import INPUT_READ_LIMIT

log = logging.getLogger(__name__)

__all__ = ["CifSource", "cif_source_of", "read_cif"]

SAME_SITE = 0.01  # Å: closer than this are the species of one site
ALTERNATIVE = 0.5  # Å: closer than this are two positions of one atom, and nothing is converted
FULL = 0.995  # a total occupancy below this is a partly empty site
OVERFULL = 1.005  # an element above this was listed twice, not split
_SYMOPS = (
    "_space_group_symop_operation_xyz",
    "_space_group_symop.operation_xyz",
    "_symmetry_equiv_pos_as_xyz",
)
_NUMBERS = ("_space_group.it_number", "_space_group_it_number", "_symmetry_int_tables_number")
_NAMES = ("_space_group_name_h-m_alt", "_symmetry_space_group_name_h-m")
_HALL = ("_space_group_name_hall", "_symmetry_space_group_name_hall")


class _Refused(Exception):
    """Why the CIF cannot be converted, as a translated sentence."""


@dataclass(frozen=True)
class CifSource:
    """A CIF as read from the disk. ``problem`` says why it cannot be converted ("" when it can);
    the structure after it is the CIF's cell with one atom per site, set only when it can."""

    path: Path
    data: bytes = field(repr=False)
    encoding: str = "utf-8"  # of the input written from it
    text: str = field(default="", repr=False)  # nothing to show before the preview
    problem: str = ""
    cell: np.ndarray | None = field(default=None, repr=False)  # rows a1 a2 a3 in Å
    symbols: tuple[str, ...] = ()
    frac: np.ndarray | None = field(default=None, repr=False)
    cellpar: tuple[float, ...] = ()  # a, b, c (Å), alpha, beta, gamma (degrees)
    spacegroup: str = ""
    warnings: tuple[str, ...] = ()

    def output(self, suffix: str) -> Path:
        """``a/Ilite.cif`` → ``a/Ilite.in``; an input converted from a CIF takes no suffix."""
        return self.path.with_suffix(".in")

    def facts(self) -> list[tuple[str, str]]:
        """What was read, for the window: ``(label, value)``."""
        if self.cell is None:
            return []
        from ase import Atoms

        a, b, c, alpha, beta, gamma = (f"{value:.6g}" for value in self.cellpar)
        return [
            (_("Fórmula"), Atoms(list(self.symbols)).get_chemical_formula()),
            (_("Grupo espacial do CIF"), self.spacegroup),
            (_("Célula"), f"a = {a}, b = {b}, c = {c} Å\nα = {alpha}°, β = {beta}°, γ = {gamma}°"),
            (_("Átomos na célula do CIF"), str(len(self.symbols))),
        ]


@dataclass
class _Listed:
    """An atom as the symmetry makes it from one line of the CIF's site list."""

    symbol: str
    label: str
    occupancy: float
    frac: np.ndarray


@dataclass
class _Site:
    """One position of the cell, with the occupancy of each element on it, in the listed order."""

    label: str
    frac: np.ndarray
    species: dict[str, float]

    @property
    def symbol(self) -> str:
        return max(self.species, key=lambda element: self.species[element])  # first of a tie


def _tag(block: Any, names: tuple[str, ...]) -> Any:
    """The first of ``names`` the block fills; ``?`` and ``.`` are CIF's "not given"."""
    for name in names:
        value = block.get(name)
        if value is not None and value not in ("?", "."):
            return value
    return None


def _has_atoms(block: Any) -> bool:
    try:
        return bool(block.has_structure())
    except Exception:  # noqa: BLE001 - a structure ASE cannot read: reading it says why
        return True


def _first_structure(data: bytes) -> tuple[Any, int]:
    """The first block with atoms, and how many there are."""
    from ase.io.cif import parse_cif  # slow to import

    blocks = [block for block in parse_cif(io.BytesIO(data)) if _has_atoms(block)]
    if not blocks:
        raise _Refused(_("O CIF não tem átomos"))
    return blocks[0], len(blocks)


def _cell(block: Any) -> tuple[np.ndarray, tuple[float, ...]]:
    cellpar = block.get_cellpar()
    if cellpar is None:
        raise _Refused(_("O CIF não tem a célula (a, b, c, alpha, beta, gamma)"))
    cell = np.asarray(block.get_cell().array, float)
    if not abs(np.linalg.det(cell)) > 1e-3:
        raise _Refused(_("A célula do CIF tem volume nulo"))
    return cell, tuple(float(value) for value in cellpar)


def _group(block: Any) -> tuple[Any, str, list[str]]:
    """The space group to expand the sites with, its name for the window and the notes."""
    from ase.spacegroup import Spacegroup
    from ase.spacegroup.spacegroup import spacegroup_from_data

    number, name = _tag(block, _NUMBERS), _tag(block, _NAMES)
    symops = _tag(block, _SYMOPS)
    notes = []
    if symops is not None:
        # The CIF's own operations and nothing from a table (P1 adds none): a tabulated group would
        # add its inversion at its own origin.
        ops = [symops] if isinstance(symops, str) else list(symops)
        group = spacegroup_from_data(no=1, setting=1, sitesym=ops, subtrans=[(0.0, 0.0, 0.0)])
    else:
        if number is None and name is None and _tag(block, _HALL) is not None:
            raise _Refused(
                _("O CIF não dá as operações de simetria nem o grupo pelo número ou símbolo H-M")
            )
        group = block.get_spacegroup(True)
        if group.no != 1:
            notes.append(
                _(
                    "O CIF não lista as operações de simetria: usada a primeira escolha do grupo "
                    "{group}. Confira a estrutura."
                ).format(group=group.symbol)
            )
        number = number if number is not None else group.no
    if name is None and number is not None:
        name = Spacegroup(int(number)).symbol
    if name is None:
        shown = _("não informado")
    else:
        shown = f"{name} (nº {number})" if number is not None else str(name)
    return group, shown, notes


def _occupancies(block: Any, count: int) -> list[float]:
    values = block.get("_atom_site_occupancy")
    if values is None:
        return [1.0] * count
    values = values if isinstance(values, list) else [values]
    return [float(value) if isinstance(value, int | float) else 1.0 for value in values]


def _expand(block: Any, group: Any) -> list[_Listed]:
    """Every atom of the cell, line by line of the site list."""
    asymmetric = block.get_unsymmetrized_structure()
    positions = asymmetric.get_scaled_positions(wrap=False)
    labels = block.get("_atom_site_label")
    if not isinstance(labels, list) or len(labels) != len(positions):
        labels = asymmetric.get_chemical_symbols()
    listed = []
    for symbol, label, occupancy, position in zip(
        asymmetric.get_chemical_symbols(),
        labels,
        _occupancies(block, len(positions)),
        positions,
        strict=True,
    ):
        check()
        if occupancy <= 0:
            continue
        orbit, _kinds = group.equivalent_sites([position], onduplicates="keep")
        listed += [_Listed(symbol, str(label), occupancy, frac) for frac in orbit]
    if not listed:
        raise _Refused(_("O CIF não tem átomos"))
    return listed


def _sites(listed: list[_Listed], cell: np.ndarray) -> list[_Site]:
    """``listed`` with the atoms of one position together. Refused when two positions are too close
    to be two atoms."""
    from ase import Atoms
    from ase.neighborlist import neighbor_list

    atoms = Atoms(
        numbers=np.ones(len(listed), int),
        cell=cell,
        scaled_positions=[atom.frac for atom in listed],
        pbc=True,
    )
    first, second, distance = neighbor_list("ijd", atoms, ALTERNATIVE)
    parent = list(range(len(listed)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j, d in zip(first, second, distance, strict=True):
        if d < SAME_SITE:
            a, b = root(int(i)), root(int(j))
            parent[max(a, b)] = min(a, b)  # the site keeps the place of the first listed
    members: dict[int, list[_Listed]] = {}
    for i, atom in enumerate(listed):
        members.setdefault(root(i), []).append(atom)
    near = [
        (float(d), root(int(i)), root(int(j)))
        for i, j, d in zip(first, second, distance, strict=True)
        if d >= SAME_SITE
    ]
    sites, number = [], {}
    for key, atoms_there in members.items():
        species: dict[str, float] = {}
        largest: dict[str, float] = {}
        for atom in atoms_there:
            species[atom.symbol] = species.get(atom.symbol, 0.0) + atom.occupancy
            largest[atom.symbol] = max(largest.get(atom.symbol, 0.0), atom.occupancy)
        for element, total in species.items():
            if total > OVERFULL:
                species[element] = largest[element]
        number[key] = len(sites) + 1
        sites.append(_Site(atoms_there[0].label, atoms_there[0].frac, species))
    if near:
        d, i, j = min(near)
        name = _("{label} (nº {number})")
        a, b = (name.format(label=listed[k].label, number=number[k]) for k in (i, j))
        raise _Refused(
            _("Átomos {a} e {b} a {d} Å: o CIF tem posições alternativas do mesmo átomo").format(
                a=a, b=b, d=f"{d:.2f}"
            )
        )
    return sites


def _parts(species: tuple[tuple[str, float], ...], separator: str) -> str:
    return separator.join(f"{element} {occupancy:g}" for element, occupancy in species)


def _missing(block: Any, sites: list[_Site]) -> list[str]:
    """The elements of the CIF's formula that no site has."""
    from ase.data import atomic_numbers

    formula = block.get("_chemical_formula_sum")
    if not isinstance(formula, str):
        return []
    declared = set()
    for word in re.findall(r"[A-Z][a-z]?", formula):
        element = word if word in atomic_numbers else word[0]  # "On" of H2On is O and n
        element = "H" if element == "D" else element
        if element in atomic_numbers:
            declared.add(element)
    present = {element for site in sites for element in site.species}
    return sorted(declared - present)


def _warnings(block: Any, sites: list[_Site]) -> list[str]:
    """R3: what one atom per site does not say."""
    mixed: dict[tuple[tuple[str, float], ...], list[_Site]] = {}
    partial: dict[tuple[tuple[str, float], ...], list[_Site]] = {}
    for site in sites:
        species = tuple((element, round(value, 4)) for element, value in site.species.items())
        if len(species) > 1:
            mixed.setdefault(species, []).append(site)
        if sum(site.species.values()) < FULL:
            partial.setdefault(species, []).append(site)
    found = []
    for species, there in mixed.items():
        text = ngettext(
            "{n} sítio com mais de uma espécie: usada a majoritária ({parts} → {element})",
            "{n} sítios com mais de uma espécie: usada a majoritária ({parts} → {element})",
            len(there),
        )
        found.append(
            text.format(n=len(there), parts=_parts(species, " / "), element=there[0].symbol)
        )
    if partial:
        count = sum(len(there) for there in partial.values())
        text = ngettext(
            "{n} sítio com ocupação parcial usado como cheio ({parts})",
            "{n} sítios com ocupação parcial usados como cheios ({parts})",
            count,
        )
        parts = ", ".join(_parts(species, " + ") for species in partial)
        found.append(text.format(n=count, parts=parts))
    missing = _missing(block, sites)
    if missing:
        text = _("O CIF declara {elements}, mas não dá a posição deles: adicione-os à mão")
        found.append(text.format(elements=", ".join(missing)))
    return found


def _read(path: Path, data: bytes) -> CifSource:
    block, count = _first_structure(data)
    cell, cellpar = _cell(block)
    group, spacegroup, notes = _group(block)
    sites = _sites(_expand(block, group), cell)
    if count > 1:
        text = _("O CIF tem {n} estruturas: usada a primeira (data_{name})")
        notes.insert(0, text.format(n=count, name=block.name))
    return CifSource(
        path,
        data,
        cell=cell,
        symbols=tuple(site.symbol for site in sites),
        frac=np.array([site.frac for site in sites]),
        cellpar=cellpar,
        spacegroup=spacegroup,
        warnings=(*notes, *_warnings(block, sites)),
    )


def cif_source_of(path: Path, data: bytes) -> CifSource:
    """``read_cif`` without the disk."""
    if len(data) > INPUT_READ_LIMIT:
        problem = _("{name} passa de 2 MB: grande demais para um CIF").format(name=path.name)
        return CifSource(path, data, problem=problem)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return _read(path, data)
    except Cancelled:
        raise
    except _Refused as exc:
        return CifSource(path, data, problem=str(exc))
    except Exception as exc:  # noqa: BLE001 - ASE raises whatever its parser meets
        log.info("file: the CIF %s cannot be read: %r", path, exc)
        problem = _("Não foi possível ler o CIF: {exc}").format(exc=exc)
        return CifSource(path, data, problem=problem)


def read_cif(path: Path) -> CifSource:
    """``path`` as the conversion reads it. Raises ``OSError`` only. Workers only."""
    path = Path(path)
    with open(path, "rb") as handle:
        return cif_source_of(path, handle.read(INPUT_READ_LIMIT + 1))
