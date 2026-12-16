"""CIFs written for the tests of the CIF conversion (spec 145). Invented cells and positions, shaped
like the disordered clay the user converts: a database's own file is not copied into the repository."""

from pathlib import Path

CELL = """\
_cell_length_a 5.2
_cell_length_b 9.0
_cell_length_c 10.2
_cell_angle_alpha 90
_cell_angle_beta 101
_cell_angle_gamma 90
"""

SITES = """\
loop_
_atom_site_label
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
"""


def cif(rows: str, symops: tuple[str, ...] = ("x,y,z",), head: str = "", cell: str = CELL) -> str:
    operations = "".join(f"'{op}'\n" for op in symops)
    loop = f"loop_\n_symmetry_equiv_pos_as_xyz\n{operations}" if symops else ""
    return f"data_test\n{head}{cell}{loop}{SITES}{rows}"


C2M = (
    "x,y,z",
    "1/2+x,1/2+y,z",
    "x,-y,z",
    "1/2+x,1/2-y,z",
    "-x,y,-z",
    "1/2-x,1/2+y,-z",
    "-x,-y,-z",
    "1/2-x,1/2-y,-z",
)
INVERSION = ("x,y,z", "-x,-y,-z")

# Two mixed sites (4 and 8 atoms in the cell), a partly empty one (2) and three elements of the
# formula without a position: 26 atoms, 13 in the primitive cell.
DISORDERED = cif(
    """\
Al1 0.000 0.333 0.500 0.66
Mg1 0.000 0.333 0.500 0.34
Si1 0.080 0.170 0.230 0.83
Al2 0.080 0.170 0.230 0.17
K 0.000 0.500 0.000 0.63
O1 0.020 0.000 0.150 1.0
O2 0.300 0.230 0.150 1.0
""",
    C2M,
    head="_chemical_formula_sum 'Al2 Ca0.02 H4 K0.6 Mg0.3 Na0.02 O12 On Si3'\n"
    "_symmetry_space_group_name_H-M 'C 1 2/m 1'\n_space_group_IT_number 12\n",
)

ORDERED = cif("Na1 0.0 0.0 0.0 1.0\nCl1 0.5 0.5 0.5 1\n", INVERSION)
# One oxygen in two places 0.3 Å apart.
ALTERNATIVE = cif("Si1 0.0 0.0 0.0 1\nO1 0.250 0.250 0.250 0.5\nO2 0.250 0.283 0.250 0.5\n")
# Two species on positions the symmetry makes one, written as two: ASE alone would take the first.
EQUIVALENT = cif("Al1 0.1 0.2 0.3 0.3\nMg1 0.9 0.8 0.7 0.7\n", INVERSION)


def write(folder: Path, text: str, name: str = "mineral.cif") -> Path:
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path
