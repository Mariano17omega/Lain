"""How κ_L of the Slack model is computed, for the exported document (spec 146 R8): the blocks of the
κ_L figure and of the ZT total. The equations are the ones of ``core/analysis/slack.py``, ``bulk.py``
and, for a 2D layer, ``layer2d.py``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ....i18n import _
from ..figure_text import MethodBlock
from .kappa_slack import figure_kappa

if TYPE_CHECKING:
    from .data import WannierDataset
    from .params import WannierParams

__all__ = ["kappa_blocks", "kappa_l_method"]

Blocks = tuple[MethodBlock, ...]

SLACK = MethodBlock(
    _("o modelo de Slack"),
    _(
        """A condutividade térmica da rede, $\\kappa_L$, é estimada pelo modelo de Slack [@slack1979; @morelli2006; @toher2014], com o prefator de Julian [@julian1965]:

[[slack]]
[[slack-prefactor]]

$\\bar M$ é a massa atômica média, $\\delta$ a raiz cúbica do volume por átomo, $n$ o número de átomos da célula primitiva e $\\gamma$ o parâmetro de Grüneisen. Com $\\bar M$ em unidades de massa atômica e $\\delta$ em Å, o prefator vale $2.43 \\times 10^{-6}$ dividido por $1 - 0.514/\\gamma + 0.228/\\gamma^2$, e $\\kappa_L$ sai em W/(m·K)."""
    ),
    (
        (
            "slack",
            r"\kappa_L(T) = A(\gamma)\, \frac{\bar M\, \delta\, n^{1/3}\, \theta_a^3}{\gamma^2\, T}",
        ),
        (
            "slack-prefactor",
            r"A(\gamma) = \frac{0.849 \cdot 3\sqrt[3]{4}}"
            r"{20\pi^3 \left(1 - 0.514/\gamma + 0.228/\gamma^2\right)} "
            r"\left(\frac{k_B}{\hbar}\right)^3",
        ),
    ),
)
DEBYE = MethodBlock(
    _("as temperaturas de Debye"),
    _(
        """A temperatura de Debye acústica, $\\theta_a$, só conta os modos acústicos, que levam a maior parte do calor. Ela vem da temperatura de Debye $\\theta_D$, calculada com a velocidade média do som $v_a$ e o volume por átomo $V_{\\mathrm{at}}$:

[[debye]]"""
    ),
    (
        (
            "debye",
            r"\theta_D = \frac{2\pi\hbar}{k_B} \left(\frac{3}{4\pi V_{\mathrm{at}}}\right)^{1/3} v_a, "
            r"\qquad \theta_a = \frac{\theta_D}{n^{1/3}}",
        ),
    ),
)
GRUNEISEN = MethodBlock(
    _("o parâmetro de Grüneisen"),
    _(
        """O parâmetro de Grüneisen mede a anarmonicidade da rede e é estimado pela razão de Poisson $\\nu$ [@belomestnykh2004], o que só vale para $-1 < \\nu < 2/3$:

[[gruneisen]]"""
    ),
    (("gruneisen", r"\gamma = \frac{3}{2}\, \frac{1 + \nu}{2 - 3\nu}"),),
)
BULK = MethodBlock(
    _("os dados do bulk"),
    _(
        """A massa, o volume e a célula primitiva são os da estrutura do bulk; as velocidades do som e a razão de Poisson (média de Voigt-Reuss-Hill) vêm das constantes elásticas calculadas pelo `thermo_pw`."""
    ),
)
DIRECTIONAL = MethodBlock(
    _("a velocidade média direcional"),
    _(
        """$v_a$ é a velocidade média de Debye que o `thermo_pw` imprime, a média sobre todas as direções do cristal dos três modos acústicos, obtidos do tensor elástico inteiro:

[[velocity-directional]]"""
    ),
    (
        (
            "velocity-directional",
            r"v_a = \left[\frac{1}{3} \sum_{s=1}^{3} \int \frac{d\Omega}{4\pi}\, "
            r"\frac{1}{v_s^3(\Omega)}\right]^{-1/3}",
        ),
    ),
)
MEAN_VELOCITY = MethodBlock(
    _("a velocidade média do som"),
    _(
        """$v_a$ é a média da velocidade longitudinal, $v_L$, e da transversal, $v_T$, contada duas vezes porque há dois modos transversais [@anderson1963]:

[[velocity-mean]]"""
    ),
    (
        (
            "velocity-mean",
            r"v_a = \left[\frac{1}{3} \left(\frac{1}{v_L^3} + \frac{2}{v_T^3}\right)\right]^{-1/3}",
        ),
    ),
)
HILL = MethodBlock(
    _("as velocidades de Hill"),
    _(
        """$v_L$ e $v_T$ são as de um agregado isotrópico, calculadas com os módulos de Voigt-Reuss-Hill."""
    ),
)
LAYER = MethodBlock(
    _("as constantes 2D da camada"),
    _(
        """O material é uma camada, e as constantes elásticas do `thermo_pw` estão diluídas pelo vácuo da célula. Multiplicadas pela altura $h$ da célula na direção normal, elas viram constantes 2D, $C^{\\mathrm{2D}} = h\\,C$, que não dependem do vácuo."""
    ),
)
LAYER_BULK = MethodBlock(
    _("as constantes 2D a partir do bulk"),
    _(
        """O material é uma superfície, tratada como uma fatia do bulk com a espessura $t$. As constantes elásticas $C$ do `thermo_pw` do bulk no plano da superfície viram constantes 2D:

[[layer-bulk]]"""
    ),
    (("layer-bulk", r"C^{\mathrm{2D}} = t\, C"),),
)
LAYER_MODULI = MethodBlock(
    _("os módulos da camada 2D"),
    _(
        """Com as constantes 2D do plano da camada:

[[layer-moduli]]
[[layer-poisson]]

A razão de Poisson $\\nu^{\\mathrm{2D}}$ entra no parâmetro de Grüneisen. Essa relação foi deduzida para cristais 3D e não foi verificada para uma camada."""
    ),
    (
        (
            "layer-moduli",
            r"K^{\mathrm{2D}} = \tfrac{1}{4}\left(C_{11}^{\mathrm{2D}} + C_{22}^{\mathrm{2D}} + "
            r"2\,C_{12}^{\mathrm{2D}}\right), \qquad G^{\mathrm{2D}} = C_{66}^{\mathrm{2D}}",
        ),
        (
            "layer-poisson",
            r"\nu^{\mathrm{2D}} = \frac{K^{\mathrm{2D}} - G^{\mathrm{2D}}}"
            r"{K^{\mathrm{2D}} + G^{\mathrm{2D}}}",
        ),
    ),
)
LAYER_VELOCITY = MethodBlock(
    _("as velocidades na camada 2D"),
    _(
        """As velocidades no plano saem desses módulos e da massa da camada por área, $\\rho^{\\mathrm{2D}}$. O modo fora do plano é contado com a velocidade transversal.

[[layer-velocities]]"""
    ),
    (
        (
            "layer-velocities",
            r"v_L = \sqrt{\frac{K^{\mathrm{2D}} + G^{\mathrm{2D}}}{\rho^{\mathrm{2D}}}}, \qquad "
            r"v_T = \sqrt{\frac{G^{\mathrm{2D}}}{\rho^{\mathrm{2D}}}}",
        ),
    ),
)
LAYER_TYPED = MethodBlock(
    _("a espessura dada da camada"),
    _(
        """O volume por átomo da camada é $V_{\\mathrm{at}} = A\\,t/N_{\\mathrm{at}}$, com $A$ a área da célula, $N_{\\mathrm{at}}$ os seus átomos e a espessura $t$ escolhida por quem fez a figura. $\\bar M$ e $n$ também são os da camada."""
    ),
)
LAYER_AUTOMATIC = MethodBlock(
    _("a espessura automática da camada"),
    _(
        """O volume por átomo da camada é $V_{\\mathrm{at}} = A\\,t/N_{\\mathrm{at}}$, com $A$ a área da célula e $N_{\\mathrm{at}}$ os seus átomos. A espessura $t$ é a que os $N$ átomos de elementos do bulk ocupariam com o volume por átomo dele. $\\bar M$ e $n$ também são os da camada.

[[layer-thickness]]"""
    ),
    (("layer-thickness", r"t = \frac{N}{A}\, \frac{V_{\mathrm{bulk}}}{N_{\mathrm{bulk}}}"),),
)
ABOVE_THETA = MethodBlock(
    _("a faixa de validade do modelo de Slack"),
    _(
        """A queda com $1/T$ é a do regime em que os fônons se espalham entre si (Umklapp), que vale acima de $\\theta_a$ [@slack1979; @morelli2006]. Abaixo dela a curva é uma extrapolação, que superestima $\\kappa_L$."""
    ),
)


def kappa_blocks(dataset: WannierDataset, params: WannierParams) -> Blocks:
    """The model as the figure used it (``figure_kappa``); none without κ_L."""
    found = figure_kappa(dataset, params)
    if found is None:
        return ()
    if found.source == "layer":
        typed = params.layer_thickness is not None and params.layer_thickness > 0
        thickness = LAYER_TYPED if typed else LAYER_AUTOMATIC
        from_bulk = dataset.layer is not None and dataset.layer.from_bulk
        moduli = LAYER_BULK if from_bulk else LAYER
        inputs = (moduli, LAYER_MODULI, LAYER_VELOCITY, MEAN_VELOCITY, thickness)
    else:
        directional = found.source == "directional"
        inputs = (BULK, *((DIRECTIONAL,) if directional else (MEAN_VELOCITY, HILL)))
    return (SLACK, DEBYE, GRUNEISEN, *inputs, ABOVE_THETA)


def kappa_l_method(dataset: WannierDataset, params: WannierParams) -> Blocks:
    return kappa_blocks(dataset, params)
