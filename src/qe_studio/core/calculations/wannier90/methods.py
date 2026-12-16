"""How the Wannier90 figures are made, for the exported document (spec 146 R8): the method of the
bands, the DOS and the transport figures, as blocks (``../figure_text.py``). The lattice conductivity
is in ``methods_kappa.py``.

The equations are the ones the code computes: ``core/analysis/transport.py`` (the tensors, κ_e, PF and
ZT_e), ``transport_direction.py``, ``surface.py``, ``dos_compare.py`` and ``band_match.py``. The
integrals of the transport distribution are BoltzWann's: with ``e > 0`` they give its files digit for
digit (``tests/test_figure_texts.py``), σS with the sign Lain draws, the opposite of the file's.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ....i18n import _
from ...analysis.surface import SURFACE_DIRECTIONS
from ...analysis.transport import NOISE_RATIO, SINGULAR
from ..figure_text import MethodBlock, fill
from .direction import chosen_direction
from .methods_kappa import kappa_blocks

if TYPE_CHECKING:
    from .data import WannierDataset
    from .params import WannierParams
    from .render_mu import Quantity

__all__ = ["dos_method", "transport_method", "w90_bands_method"]

Blocks = tuple[MethodBlock, ...]


def _power(value: float) -> str:
    """``1e-6`` as ``10^{-6}``, for the limits that are powers of ten."""
    mantissa, exponent = f"{value:e}".split("e")
    head = "" if float(mantissa) == 1.0 else f"{float(mantissa):g} \\times "
    return f"{head}10^{{{int(exponent)}}}"


# -- the bands -------------------------------------------------------------------------------------
INTERPOLATION = MethodBlock(
    _("a interpolação de Wannier"),
    _(
        """O Wannier90 guarda o Hamiltoniano no espaço real, entre as funções de Wannier $|\\mathbf{R}n\\rangle$ de cada célula $\\mathbf{R}$. A energia em qualquer ponto k vem de uma soma de Fourier seguida de uma diagonalização [@souza2001; @yates2007; @pizzi2020]:

[[wannier-fourier]]
[[wannier-diagonal]]

A soma é exata nos pontos da malha do NSCF e interpola entre eles; a qualidade depende de quão localizadas são as funções e de quão fina é a malha."""
    ),
    (
        (
            "wannier-fourier",
            r"H_{mn}(\mathbf{k}) = \sum_{\mathbf{R}} e^{i\mathbf{k}\cdot\mathbf{R}} "
            r"\left\langle \mathbf{0}m \middle| \hat H \middle| \mathbf{R}n \right\rangle",
        ),
        (
            "wannier-diagonal",
            r"U^\dagger(\mathbf{k})\, H(\mathbf{k})\, U(\mathbf{k}) = "
            r"\mathrm{diag}\left(\varepsilon_{1\mathbf{k}}, \varepsilon_{2\mathbf{k}}, \dots\right)",
        ),
    ),
)
W90_PATH = MethodBlock(
    _("o caminho comum das duas bandas"),
    _(
        """O Wannier90 mede o caminho em Å$^{-1}$ e o `bands.x`, em unidades de $2\\pi/a$, com $a$ o parâmetro de rede do `pw.x`. O primeiro é convertido para o segundo:

[[w90-path]]

Cada conjunto de bandas é medido a partir do nível de Fermi do seu próprio cálculo."""
    ),
    (("w90-path", r"x = \frac{a}{2\pi}\, x_{\mathrm{W90}}"),),
)
W90_FERMI = MethodBlock(
    _("o nível de Fermi do Wannier90"),
    _(
        """As energias são medidas a partir do nível de Fermi, $E_F$, do cálculo NSCF (ou do SCF) da pasta do Wannier90."""
    ),
)
WINDOWS = MethodBlock(
    _("as janelas de energia"),
    _(
        """As faixas sombreadas são as janelas do desemaranhamento [@souza2001], lidas do arquivo `.win`. Da janela externa saem os estados combinados nas funções de Wannier, e os da janela congelada são mantidos como são no DFT, em cada ponto da malha do NSCF."""
    ),
)


def _gaps() -> MethodBlock:
    from .data import GAP_MIN

    text = _(
        """As faixas cinzas são os gaps do DFT: os intervalos de pelo menos [=minimum] eV que nenhuma banda alcança, nem no caminho do `bands.x` nem na malha do NSCF. A faixa de cada banda vai do seu menor ao seu maior valor."""
    )
    return MethodBlock(_("os gaps do DFT"), fill(text, minimum=f"{GAP_MIN:g}"))


def _marks(whole_path: bool) -> MethodBlock:
    from .data import TOL_SPURIOUS

    title = _("a comparação com o DFT")
    equations = (
        (
            "spurious",
            r"\min_m \left|\varepsilon^{\mathrm{W90}}_{n\mathbf{k}} - "
            r"\varepsilon^{\mathrm{DFT}}_{m\mathbf{k}}\right| > " + f"{TOL_SPURIOUS * 1000:g}"
            r"\ \mathrm{meV}",
        ),
    )
    if whole_path:
        text = _(
            """Em cada ponto k do caminho do DFT, os estados do Wannier90 são comparados com os do ponto mais próximo. Um × marca um estado do Wannier90 sem par no DFT:

[[spurious]]

Um quadrado vazio marca o contrário: um estado do DFT dentro da janela congelada sem nenhum estado do Wannier90 a essa distância."""
        )
    else:
        text = _(
            """Nos pontos de alta simetria, os estados do Wannier90 são comparados com os do DFT. Um × marca um estado do Wannier90 sem par:

[[spurious]]"""
        )
    return MethodBlock(title, text, equations)


def w90_bands_method(dataset: WannierDataset, params: WannierParams) -> Blocks:
    blocks = [INTERPOLATION]
    dft = params.show_dft and dataset.dft is not None and dataset.dft.alat is not None
    if dft:
        blocks.append(W90_PATH)
    if dataset.fermi is not None:
        blocks.append(W90_FERMI)
    blocks += _window_blocks(dataset, params)
    if dataset.path_check is not None and (params.mark_spurious or params.mark_unmatched):
        blocks.append(_marks(whole_path=True))
    elif dataset.path_check is None and dataset.spurious and params.mark_spurious:
        blocks.append(_marks(whole_path=False))
    return tuple(blocks)


def _window_blocks(dataset: WannierDataset, params: WannierParams) -> list[MethodBlock]:
    frozen = params.show_frozen and dataset.frozen_window is not None
    outer = params.show_outer and dataset.outer_window is not None
    gaps = params.shade_gaps and dataset.fermi is not None and dataset.gaps
    return [*([WINDOWS] if frozen or outer else []), *([_gaps()] if gaps else [])]


# -- the DOS ---------------------------------------------------------------------------------------
DOS = MethodBlock(
    _("a DOS do BoltzWann"),
    _(
        """O `postw90.x` soma uma gaussiana em cada energia interpolada, numa malha fina da zona de Brillouin com $N_k$ pontos [@pizzi2014; @yates2007]:

[[boltz-dos]]

$g_s$ é o número de elétrons por estado: 2 num cálculo sem spin."""
    ),
    (
        (
            "boltz-dos",
            r"g(E) = \frac{g_s}{N_k} \sum_{n\mathbf{k}} "
            r"\delta_w\!\left(E - \varepsilon_{n\mathbf{k}}\right), \qquad "
            r"\delta_w(x) = \frac{1}{w\sqrt{\pi}}\, e^{-x^2/w^2}",
        ),
    ),
)
DOS_FIXED = MethodBlock(
    _("o alargamento fixo"),
    _("""A largura $w$ é a mesma para todos os estados (`boltz_dos_smr_fixed_en_width`)."""),
)
DOS_ADAPTIVE = MethodBlock(
    _("o alargamento adaptativo"),
    _(
        """A largura $w$ muda de estado para estado: é proporcional à inclinação da banda naquele ponto k [@yates2007], estreita em bandas planas e larga em bandas dispersas."""
    ),
)
DOS_BROADENED = MethodBlock(
    _("as larguras comparáveis"),
    _(
        """A DOS do `projwfc.x` também usa gaussianas, com a largura `degauss`, em Ry. Para comparar as duas curvas, a do BoltzWann é convolvida com mais uma gaussiana, que a deixa com a mesma largura. Como variâncias se somam numa convolução, o desvio padrão dela é

[[sigmas]]
[[sigma-extra]]

Se a do BoltzWann já é a mais larga, ela fica como está."""
    ),
    (
        (
            "sigmas",
            r"\sigma_{\mathrm{QE}} = \frac{\mathrm{degauss} \times 13.6057\ \mathrm{eV}}{\sqrt 2}, "
            r"\qquad \sigma_{\mathrm{BW}} = \frac{w}{\sqrt 2}",
        ),
        (
            "sigma-extra",
            r"\sigma_{\mathrm{extra}} = "
            r"\sqrt{\sigma_{\mathrm{QE}}^2 - \sigma_{\mathrm{BW}}^2}",
        ),
    ),
)
DOS_GAP = MethodBlock(
    _("a integral dentro de um gap"),
    _(
        """Num gap $[a, b]$ do DFT não deve haver estados. Um teste da interpolação é integrar a DOS nele, fora da cauda de $3\\sigma$ do alargamento em cada borda, com o $\\sigma$ de cada curva:

[[gap-integral]]

O resultado deve ser praticamente zero. Um valor claramente maior indica estados espúrios."""
    ),
    (("gap-integral", r"N_{\mathrm{gap}} = \int_{a + 3\sigma}^{b - 3\sigma} g(E)\, dE"),),
)


def dos_method(dataset: WannierDataset, params: WannierParams) -> Blocks:
    dos = dataset.boltz_dos
    if dos is None:
        return ()
    blocks = [DOS, DOS_ADAPTIVE if dos.smearing is None else DOS_FIXED]
    if params.show_projwfc and dataset.projwfc is not None and dos.smearing is not None:
        blocks.append(DOS_BROADENED)
    if dataset.fermi is not None:
        blocks.append(W90_FERMI)
    blocks += _window_blocks(dataset, params)
    if params.shade_gaps and dataset.fermi is not None and dataset.gaps:
        blocks.append(DOS_GAP)
    return tuple(blocks)


# -- the transport ---------------------------------------------------------------------------------
TDF = MethodBlock(
    _("a distribuição de transporte"),
    _(
        """O BoltzWann resolve a equação de Boltzmann semiclássica para os elétrons [@pizzi2014]. As energias $\\varepsilon_{n\\mathbf{k}}$ e as velocidades $\\mathbf{v}_{n\\mathbf{k}} = \\nabla_{\\mathbf{k}}\\varepsilon_{n\\mathbf{k}}/\\hbar$ vêm da interpolação de Wannier [@yates2007], numa malha fina com $N_k$ pontos, e formam a distribuição de transporte:

[[tdf]]

$V$ é o volume da célula, $g_s$ o número de elétrons por estado (2 sem spin) e $\\tau$ o tempo de relaxação, tomado igual para todos os estados. Essa aproximação ignora que elétrons de energias diferentes são espalhados de formas diferentes."""
    ),
    (
        (
            "tdf",
            r"\Sigma_{ij}(E) = \frac{g_s\,\tau}{N_k V} \sum_{n\mathbf{k}} "
            r"v_{n\mathbf{k}}^{i}\, v_{n\mathbf{k}}^{j}\, "
            r"\delta\!\left(E - \varepsilon_{n\mathbf{k}}\right)",
        ),
    ),
)
SIGMA = MethodBlock(
    _("a condutividade elétrica"),
    _(
        """A condutividade elétrica é a integral dessa distribuição com a derivada da função de Fermi $f(E; \\mu, T)$, que só enxerga os estados a poucos $k_B T$ do potencial químico $\\mu$ ($e > 0$ é a carga elementar):

[[sigma]]"""
    ),
    (
        (
            "sigma",
            r"\sigma_{ij}(\mu, T) = e^2 \int \left(-\frac{\partial f}{\partial E}\right) "
            r"\Sigma_{ij}(E)\, dE",
        ),
    ),
)
SIGMA_S = MethodBlock(
    _("o produto $\\sigma S$"),
    _(
        """O produto $\\sigma S$ pesa cada estado pela distância a $\\mu$. O sinal negativo vem da carga do elétron: estados acima de $\\mu$ contribuem com valores negativos, e estados abaixo, com positivos. O arquivo `_sigmas.dat` traz o sinal contrário, que é invertido aqui para concordar com $S$.

[[sigma-s]]"""
    ),
    (
        (
            "sigma-s",
            r"(\sigma S)_{ij}(\mu, T) = -\frac{e}{T} \int "
            r"\left(-\frac{\partial f}{\partial E}\right) (E - \mu)\, \Sigma_{ij}(E)\, dE",
        ),
    ),
)
SEEBECK = MethodBlock(
    _("o coeficiente Seebeck"),
    _(
        """O tensor Seebeck é a razão entre os dois. O tempo de relaxação aparece em ambos e se cancela, e por isso $S$ não depende dele. Ao contrário dos outros tensores, $S$ não é simétrico.

[[seebeck]]"""
    ),
    (("seebeck", r"S = \sigma^{-1}\, (\sigma S)"),),
)
K = MethodBlock(
    _("o coeficiente $K$"),
    _(
        """O coeficiente $K$ é o calor levado pelos elétrons com o campo elétrico nulo:

[[k]]"""
    ),
    (
        (
            "k",
            r"K_{ij}(\mu, T) = \frac{1}{T} \int \left(-\frac{\partial f}{\partial E}\right) "
            r"(E - \mu)^2\, \Sigma_{ij}(E)\, dE",
        ),
    ),
)
PLANE = MethodBlock(
    _("o bloco do plano"),
    _(
        """A célula tem vácuo numa direção, ao longo da qual não há transporte. Por isso só as componentes do plano são usadas: $S$ vem da inversa do bloco $2 \\times 2$ de $\\sigma$, e as componentes que envolvem a normal são descartadas, em todos os tensores."""
    ),
)
SURFACE = MethodBlock(
    _("a correção de superfície"),
    _(
        """O BoltzWann divide pelo volume da célula inteira, com o vácuo, e o material parece diluído. Para obter o valor do próprio material, as grandezas por volume ($\\sigma$, $\\sigma S$, $K$, $\\kappa_e$ e o fator de potência) são multiplicadas por

[[surface]]

$N$ é o número de átomos da célula de elementos que existem no bulk, e $V_{\\mathrm{bulk}}/N_{\\mathrm{bulk}}$ é o volume por átomo do bulk. Um adsorvato de outro elemento não conta como material. $S$ e $ZT_e$ são razões e não mudam."""
    ),
    (
        (
            "surface",
            r"f = \frac{V_{\mathrm{cel}}}{V_{\mathrm{mat}}}, \qquad "
            r"V_{\mathrm{mat}} = N\, \frac{V_{\mathrm{bulk}}}{N_{\mathrm{bulk}}}",
        ),
    ),
)
NO_CARRIERS = MethodBlock(
    _("os pontos sem portadores"),
    _(
        """Dentro de um gap, a baixa temperatura, a condutividade é nula na precisão do cálculo, e o BoltzWann escreve $S = 0$. O zero da curva ali quer dizer que não há portadores."""
    ),
)
PRODUCT = MethodBlock(
    _("o produto $S^{\\mathsf T}\\sigma S$"),
    _(
        """As grandezas derivadas partem do produto

[[product]]

A transposta importa, porque $S$ não é simétrico. $P_{ii}$ só é igual a $S_{ii}^2\\,\\sigma_{ii}$ quando os dois tensores são diagonais."""
    ),
    (
        (
            "product",
            r"P = S^{\mathsf T} \sigma\, S, \qquad P_{ij} = \sum_{kl} S_{ki}\, \sigma_{kl}\, S_{lj}",
        ),
    ),
)
KAPPA_E = MethodBlock(
    _("a condutividade térmica eletrônica"),
    _(
        """A condutividade térmica eletrônica é a de circuito aberto, sem corrente elétrica, e não sai direto do BoltzWann. Ela é calculada em cada ponto $(\\mu, T)$ a partir de $K$ e $P$ [@pizzi2014]:

[[kappa-e]]"""
    ),
    (("kappa-e", r"\kappa_e = K - T\, S^{\mathsf T} \sigma\, S = K - T P"),),
)
POWER_FACTOR = MethodBlock(
    _("o fator de potência"),
    _(
        """O fator de potência é a diagonal de $P$:

[[power-factor]]

Com essa definição, vale em cada componente a identidade $T\\,\\mathrm{PF}_{ii} + \\kappa_{e,ii} = K_{ii}$."""
    ),
    (("power-factor", r"\mathrm{PF}_{ii} = \left(S^{\mathsf T} \sigma\, S\right)_{ii}"),),
)
ZT_E = MethodBlock(
    _("o $ZT$ eletrônico"),
    _(
        """O $ZT$ eletrônico compara a potência elétrica com o calor levado só pelos elétrons:

[[zt-e]]

O tempo de relaxação e o volume da célula aparecem no numerador e no denominador e se cancelam."""
    ),
    (("zt-e", r"ZT_{e,ii} = \frac{T\,\mathrm{PF}_{ii}}{\kappa_{e,ii}}"),),
)
ZT = MethodBlock(
    _("o $ZT$ total"),
    _(
        """A figura de mérito soma as duas conduções de calor, a dos elétrons e a da rede:

[[zt]]

$\\kappa_L$ é um número só, o mesmo em todas as direções, e não depende de $\\tau$. Por isso, ao contrário de $ZT_e$, o $ZT$ depende do $\\tau$ adotado."""
    ),
    (("zt", r"ZT_{ii} = \frac{T\,\mathrm{PF}_{ii}}{\kappa_{e,ii} + \kappa_L}"),),
)
DIRECTION = MethodBlock(
    _("a projeção numa direção"),
    _(
        """As curvas não são componentes cartesianas: cada tensor $X$ é projetado na direção $\\mathbf{n}$ indicada na figura, com $\\hat{\\mathbf{n}} = \\mathbf{n}/|\\mathbf{n}|$:

[[direction]]

As grandezas derivadas seguem as mesmas equações, com as projeções no lugar das diagonais: $\\mathrm{PF}_n = P_n$ e $\\kappa_{e,n} = K_n - T P_n$. $\\mathrm{PF}_n$ não é $S_n^2\\,\\sigma_n$."""
    ),
    (("direction", r"X_n = \hat{\mathbf{n}}^{\mathsf T} X\, \hat{\mathbf{n}}"),),
)
AXIS_MU = MethodBlock(
    _("o eixo do potencial químico"),
    _(
        """O potencial químico $\\mu$ é variado numa grade, com as bandas fixas (aproximação de banda rígida), e medido a partir do nível de Fermi do cálculo NSCF (ou do SCF) da pasta do Wannier90."""
    ),
)
AXIS_T = MethodBlock(
    _("o eixo da temperatura"),
    _(
        """Cada curva mantém $\\mu$ fixo no ponto da grade mais próximo da energia pedida e varia $T$. As bandas são as mesmas em todas as temperaturas: a dilatação da rede e o deslocamento de $\\mu$ com a temperatura não entram."""
    ),
)


def _lost_digits() -> MethodBlock:
    """What is drawn as zero in κ_e and what comes from it (``TransportSet.from_grids``)."""
    text = _(
        """Dentro de um gap, $K$ e $T P$ são quase iguais, e a diferença perde os algarismos. $\\kappa_e$ é posta em zero onde $\\kappa_{e,ii} \\le [=noise]\\,K_{ii}$, e também nos pontos sem portadores: $\\sigma$ singular ($\\det\\sigma \\le [=singular]\\,|\\prod_i \\sigma_{ii}|$), alguma $\\sigma_{ii} \\le 0$ ou $S = 0$. Uma razão sem valor finito também é desenhada como zero."""
    )
    return MethodBlock(
        _("os pontos postos em zero"),
        fill(text, noise=_power(NOISE_RATIO), singular=_power(SINGULAR)),
    )


# What each quantity is built from, in the order the method tells it (``Quantity.key``).
_HEAT = (SIGMA, SIGMA_S, SEEBECK, K, PRODUCT, KAPPA_E)
_CHAINS: dict[str, Blocks] = {
    "seebeck": (SIGMA, SIGMA_S, SEEBECK),
    "sigma": (SIGMA,),
    "sigma_s": (SIGMA_S,),
    "k": (K,),
    "kappa_e": _HEAT,
    "pf": (SIGMA, SIGMA_S, SEEBECK, PRODUCT, POWER_FACTOR),
    "zte": (*_HEAT, POWER_FACTOR, ZT_E),
    "zt": (*_HEAT, POWER_FACTOR),
}


def transport_method(
    quantity: Quantity,
    per_volume: bool,
    against_t: bool,
    dataset: WannierDataset,
    params: WannierParams,
) -> Blocks:
    """The method of a transport figure: the chain of its quantity, then what was done to it."""
    transport = dataset.transport
    blocks = [TDF, *_CHAINS[quantity.key]]
    if transport.normal in SURFACE_DIRECTIONS:
        blocks.append(PLANE)
    blocks.append(_lost_digits() if KAPPA_E in blocks else NO_CARRIERS)
    if per_volume and params.surface_correction and dataset.surface is not None:
        blocks.append(SURFACE)
    direction, __ = chosen_direction(params, transport.axes)
    if direction is not None:
        blocks.append(DIRECTION)
    if quantity.key == "zt":
        lattice = kappa_blocks(dataset, params)
        blocks += [*lattice, ZT] if lattice else []
    blocks.append(AXIS_T if against_t else AXIS_MU)
    if not against_t and params.shade_gaps and dataset.fermi is not None and dataset.gaps:
        blocks.append(_gaps())
    return tuple(blocks)
