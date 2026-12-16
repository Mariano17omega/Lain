"""``core/plotting/changes.py`` (spec 132 R3): which fields differ from the default, as the panel
shows them, and putting them back."""

from dataclasses import dataclass, field

from qe_studio.core.calculations.params import CommonParams, ParamField
from qe_studio.core.plotting.changes import changed_fields, restore_fields
from qe_studio.core.plotting.session import PlotSession


@dataclass
class Params(CommonParams):
    emin: float = -5.0
    reference: str = "fermi"
    ymax: float | None = None
    color: str = "#E41A1C"
    hidden: list[str] = field(default_factory=list)
    colors: dict[str, str] = field(default_factory=dict)


class Module:
    def series_colors(self, dataset, params, style):
        return {name: params.colors.get(name, "#112233") for name in ("s", "p")}


class Result:
    module = Module()


FIELDS = [
    ParamField("emin", "E min", "energy", "float"),
    ParamField("reference", "Referência", "energy", "choice", refreshes=True),
    ParamField("ymax", "y max", "energy", "float", optional=True),
    ParamField("color", "Cor", "style", "color"),
    ParamField("title", "Título", "figure", "text"),
    ParamField("hidden", "Séries", "style", "series", colors="colors"),
]
AUTO = {"title": "Bandas", "ymax": 3.0}


def session() -> PlotSession:
    return PlotSession(Result(), None, Params())  # type: ignore[arg-type]


def changed(s: PlotSession) -> set[str]:
    return changed_fields(s, FIELDS, AUTO)


def test_a_value_shown_as_the_default_is_not_a_change():
    s = session()
    s.params.emin = -5.0000001
    s.params.color = "#e41a1c"
    s.params.title = "Bandas"  # the automatic title, which "" shows
    s.params.colors = {"s": "#112233"}  # the color the series already had
    s.params.hidden = ["gone"]  # a series the list does not show
    assert changed(s) == set()


def test_changes_by_kind():
    s = session()
    s.params.emin = -4.99
    s.params.ymax = 3.0  # "auto" unchecked, even at the automatic number
    s.params.color = "#000000"
    s.params.title = "Outro"
    s.params.hidden.append("p")
    assert changed(s) == {"emin", "ymax", "color", "title", "hidden"}


def test_restore_puts_back_only_the_given_fields():
    s = session()
    s.params.reference, s.params.emin = "absolute", 1.2
    s.params.colors["s"] = "#ff0000"
    s.params.color = "#000000"
    energy = [f for f in FIELDS if f.section == "energy"]
    assert restore_fields(s, energy, AUTO) == ["emin", "reference"]
    assert (s.params.emin, s.params.reference) == (-5.0, "fermi")
    assert changed(s) == {"color", "hidden"}
    restore_fields(s, FIELDS, AUTO)
    assert s.params == s.defaults and s.params.colors is not s.defaults.colors
