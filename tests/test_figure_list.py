"""The order the one tab of a calculation with several figures walks them (spec 134 R1, R3)."""

from qe_studio.core.calculations import REGISTRY, module_for
from qe_studio.core.plotting.figure_list import FigureList

WANNIER = module_for("wannier90")
NO_THERMO = {kind: "precisa do thermo_pw" for kind in ("w90_kappa_l", "w90_zt", "w90_zt_t")}


def test_the_groups_of_every_module_hold_exactly_its_figures():
    for module in REGISTRY:
        order = FigureList.of(module).order()
        assert sorted(order) == sorted(module.figures), module.kind


def test_wannier90_has_four_groups_in_the_order_of_the_spec():
    figures = FigureList.of(WANNIER)
    assert [len(kinds) for _name, kinds in figures.groups] == [2, 7, 7, 3]
    assert figures.order()[:2] == ("w90_bands", "w90_dos")
    assert figures.order()[-3:] == ("w90_kappa_l", "w90_zt", "w90_zt_t")
    assert figures.group_of("w90_pf_t") == figures.groups[2][0]


def test_a_module_without_groups_has_one_without_a_name():
    figures = FigureList.of(module_for("bands"))
    assert figures.groups == (("", ()),) and figures.first() is None and figures.last() is None


def test_step_follows_the_groups_goes_around_and_skips_what_cannot_open():
    figures = FigureList.of(WANNIER, NO_THERMO)
    assert figures.step("w90_zte", 1) == "w90_seebeck_t"
    assert figures.step("w90_seebeck_t", -1) == "w90_zte"
    assert figures.step("w90_zte_t", 1) == "w90_bands"  # past the unavailable group
    assert figures.step("w90_bands", -1) == "w90_zte_t"
    assert figures.step("w90_kappa_l", 1) == "w90_bands"  # from one that cannot open any more
    assert (figures.first(), figures.last()) == ("w90_bands", "w90_zte_t")


def test_a_group_has_a_reason_only_when_none_of_it_can_open():
    figures = FigureList.of(WANNIER, NO_THERMO)
    assert figures.group_reason(figures.groups[3][1]) == "precisa do thermo_pw"
    assert figures.group_reason(figures.groups[0][1]) == ""
    partly = FigureList.of(WANNIER, {"w90_kappa_l": "x"})
    assert partly.group_reason(partly.groups[3][1]) == ""


def test_a_new_tab_opens_on_the_figure_last_seen_else_the_first():
    figures = FigureList.of(WANNIER)
    kinds = ["w90_pf_t", "w90_dos", "w90_zt"]
    assert figures.opening(kinds, "w90_zt") == "w90_zt"
    assert figures.opening(kinds, "w90_bands") == "w90_dos"  # not among those being generated
    assert figures.opening(kinds, None) == "w90_dos"
    assert figures.opening([], "w90_dos") is None
