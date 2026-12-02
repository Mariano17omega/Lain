"""The eleven figures of a Wannier90 + BoltzWann run (spec 114 R1): one module (one ``kind``) per
figure, so each has its tab, its ``<kind>.plot``, its export and its panel.

None is detected on its own (no anchor role): the ``wannier90`` module of the detection lists them in
``figures`` and "Gerar gráfico" opens them (``detection.figure_result``). They share the files of that
module and one dataset, ``load_wannier`` (spec 113), loaded once for all of them: ``load_cached`` is
that function's own cache, not one entry per figure.

The base is ``figure_base.WannierFigure``; the figures are in ``transport_figures`` (against μ − E_F,
and κ_L) and ``window_figures`` (the bands and the DOS).
"""

from __future__ import annotations

from .figure_base import WannierFigure
from .transport_figures import (
    KappaEFigure,
    KappaLFigure,
    KFigure,
    PfFigure,
    SeebeckFigure,
    SigmaFigure,
    SigmaSFigure,
    ZteFigure,
    ZtFigure,
)
from .window_figures import BandsFigure, DosFigure

__all__ = ["FIGURES", "WannierFigure"]

FIGURES: tuple[WannierFigure, ...] = (
    BandsFigure(),
    DosFigure(),
    SeebeckFigure(),
    SigmaFigure(),
    SigmaSFigure(),
    KFigure(),
    KappaEFigure(),
    PfFigure(),
    ZteFigure(),
    KappaLFigure(),
    ZtFigure(),
)
