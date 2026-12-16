"""How each figure is made, for the exported document (spec 146 R8): the method of the bands, the
PDOS, the relaxation, the SCF and the convergence test, as blocks (``figure_text.py``). The Wannier90 figures have theirs in
``wannier90/methods.py``.

A function takes the dataset and the parameters of the figure and gives only the blocks of what it
draws: a method that speaks of something the figure does not use would be wrong. The equations are
outside ``_()``: they are the same in every language.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...i18n import _
from ..qe.relax import DAMPED_DYNAMICS
from .figure_text import MethodBlock, fill
from .params import gap_method_in_force

if TYPE_CHECKING:
    from .bands.data import BandsDataset
    from .bands.params import BandsParams
    from .convergence import ConvergenceDataset, ConvergenceParams
    from .pdos.data import PdosDataset
    from .pdos.params import PdosParams
    from .relax import RelaxDataset, RelaxParams
    from .scf import ScfDataset, ScfParams

__all__ = ["bands_method", "convergence_method", "pdos_method", "relax_method", "scf_method"]

Blocks = tuple[MethodBlock, ...]

# -- the energy reference and the gap (bands and PDOS) ---------------------------------------------
REFERENCE_MIDGAP = MethodBlock(
    _("a referência de energia no meio do gap"),
    _(
        """O zero da energia é o nível de Fermi, $E_F$. Num isolante, o valor que o `pw.x` imprime é arbitrário dentro do gap (com smearing) ou é o topo da valência (com ocupações fixas). Por isso $E_F$ é posto no meio do gap:

[[midgap]]"""
    ),
    (("midgap", r"E_F = \tfrac{1}{2}\left(E_{\mathrm{VBM}} + E_{\mathrm{CBM}}\right)"),),
)
REFERENCE_FERMI = MethodBlock(
    _("a referência de energia em $E_F$"),
    _("""O zero da energia é o nível de Fermi, $E_F$, impresso pelo `pw.x`."""),
)
REFERENCE_VBM = MethodBlock(
    _("a referência de energia no topo da valência"),
    _("""O zero da energia é o topo da valência, $E_{\\mathrm{VBM}}$."""),
)
REFERENCE_MIDDLE = MethodBlock(
    _("a referência de energia no centro do gap"),
    _(
        """O zero da energia é o meio do gap, $(E_{\\mathrm{VBM}} + E_{\\mathrm{CBM}})/2$, medido no caminho."""
    ),
)
REFERENCE_ABSOLUTE = MethodBlock(
    _("as energias absolutas"),
    _(
        """As energias são as do `pw.x`, sem deslocamento: o zero delas não tem significado físico, e só diferenças podem ser comparadas com outro cálculo."""
    ),
)

# -- bands -----------------------------------------------------------------------------------------
BANDS_PATH = MethodBlock(
    _("o cálculo das bandas"),
    _(
        """O `pw.x` calcula as energias $\\varepsilon_{n\\mathbf{k}}$ numa lista de pontos k ao longo do caminho, com a densidade eletrônica do SCF fixa, e o `bands.x` as reúne em bandas [@giannozzi2009; @giannozzi2017]. O eixo horizontal é o comprimento do caminho no espaço recíproco:

[[bands-path]]

Um salto entre dois trechos separados do caminho não avança $x$."""
    ),
    (
        (
            "bands-path",
            r"x_i = x_{i-1} + \left|\mathbf{k}_i - \mathbf{k}_{i-1}\right|, \qquad x_0 = 0",
        ),
    ),
)
BANDS_EDGES = MethodBlock(
    _("as bordas do gap"),
    _(
        """As bordas do gap saem das próprias bandas, nos pontos k do caminho, com $N_{\\mathrm{oc}}$ bandas ocupadas:

[[bands-edges]]"""
    ),
    (
        (
            "bands-edges",
            r"E_{\mathrm{VBM}} = \max_{n \le N_{\mathrm{oc}},\,\mathbf{k}} \varepsilon_{n\mathbf{k}}, "
            r"\qquad E_{\mathrm{CBM}} = \min_{n > N_{\mathrm{oc}},\,\mathbf{k}} "
            r"\varepsilon_{n\mathbf{k}}, \qquad E_g = E_{\mathrm{CBM}} - E_{\mathrm{VBM}}",
        ),
    ),
)
BANDS_COUNT = MethodBlock(
    _("as bandas ocupadas pela contagem de elétrons"),
    _(
        """$N_{\\mathrm{oc}}$ vem do número de elétrons da célula: dois por banda num cálculo sem spin, e um por banda num cálculo não colinear ou em cada canal de spin."""
    ),
)
BANDS_BELOW_FERMI = MethodBlock(
    _("as bandas ocupadas pelo nível de Fermi"),
    _(
        """$N_{\\mathrm{oc}}$ é o número de bandas que ficam inteiras abaixo do nível de Fermi do cálculo. Se alguma banda o cruza, o sistema é metálico e não há gap."""
    ),
)
BANDS_EDGES_SPIN = MethodBlock(
    _("o gap de cada canal de spin"),
    _(
        """Num cálculo com spin, as bordas são achadas em cada canal. O gap global vai do maior topo de valência ao menor fundo de condução dos dois canais."""
    ),
)
GAP_PRINTED = MethodBlock(
    _("o gap entre HOMO e LUMO"),
    _(
        """O gap da legenda é a diferença entre o HOMO e o LUMO impressos pelo `pw.x`, na malha de pontos k daquele cálculo:

[[gap-printed]]"""
    ),
    (("gap-printed", r"E_g = E_{\mathrm{LUMO}} - E_{\mathrm{HOMO}}"),),
)


def bands_method(dataset: BandsDataset, params: BandsParams) -> Blocks:
    blocks = [BANDS_PATH]
    midgap = params.reference == "fermi" and dataset.fermi_level != dataset.fermi
    legend = params.legend_gap and params.show_legend
    method = gap_method_in_force(params)
    edges = midgap or params.reference in ("vbm", "midgap") or (legend and method == "auto")
    if edges and dataset.vbm is not None:
        by_count = dataset.n_occupied is not None or any(
            edge.n_occupied is not None for edge in dataset.edges.values()
        )
        blocks += [BANDS_EDGES, BANDS_COUNT if by_count else BANDS_BELOW_FERMI]
        if dataset.spin:
            blocks.append(BANDS_EDGES_SPIN)
    blocks.append(_bands_reference(dataset, params, midgap))
    if legend and method == "homo_lumo" and dataset.homo_lumo is not None:
        blocks.append(GAP_PRINTED)
    if legend and method == "janela":
        blocks.append(_window_gap())
    return tuple(blocks)


def _bands_reference(dataset: BandsDataset, params: BandsParams, midgap: bool) -> MethodBlock:
    """As ``BandsDataset.reference`` reads it: a reference without its level falls back to E_F."""
    if midgap:
        return REFERENCE_MIDGAP
    if params.reference == "vbm" and dataset.vbm is not None:
        return REFERENCE_VBM
    if params.reference == "midgap" and dataset.midgap is not None:
        return REFERENCE_MIDDLE
    if params.reference == "absolute" or dataset.fermi_level is None:
        return REFERENCE_ABSOLUTE
    return REFERENCE_MIDGAP if dataset.fermi_level != dataset.fermi else REFERENCE_FERMI


def _window_gap() -> MethodBlock:
    from .bands.gap import WINDOW_GAP_MIN_EV

    text = _(
        """O gap da legenda é o maior intervalo sem estados dentro da janela de energia da figura, com pelo menos [=minimum] eV. Ele depende da janela escolhida."""
    )
    return MethodBlock(
        _("o gap na janela de energia"), fill(text, minimum=f"{WINDOW_GAP_MIN_EV:g}")
    )


# -- PDOS ------------------------------------------------------------------------------------------
PDOS_PROJECTION = MethodBlock(
    _("a projeção nos orbitais atômicos"),
    _(
        """O `projwfc.x` projeta cada estado eletrônico $\\psi_{n\\mathbf{k}}$ nos orbitais atômicos $\\phi_{a\\ell m}$ dos pseudopotenciais, ortogonalizados pelo método de Löwdin [@giannozzi2009; @giannozzi2017]:

[[pdos]]

Aqui $a$ é o átomo, $w_{\\mathbf{k}}$ o peso do ponto k (com o fator 2 de spin num cálculo sem spin), $\\hat S$ a matriz de sobreposição dos pseudopotenciais e $\\delta_w$ uma função delta alargada, com a forma e a largura usadas no cálculo. Picos mais estreitos que essa largura não são resolvidos."""
    ),
    (
        (
            "pdos",
            r"g_{a\ell}(E) = \sum_{n\mathbf{k}} w_{\mathbf{k}} \sum_{m=-\ell}^{\ell} "
            r"\left|\left\langle \phi_{a\ell m} \middle| \hat S \middle| \psi_{n\mathbf{k}} "
            r"\right\rangle\right|^2 \, \delta_w\!\left(E - \varepsilon_{n\mathbf{k}}\right)",
        ),
    ),
)
PDOS_GROUPS = {
    "species_orbital": MethodBlock(
        _("a soma por espécie e orbital"),
        _(
            """Cada curva soma $g_{a\\ell}$ sobre os átomos de uma espécie, com o mesmo tipo de orbital $\\ell$ (s, p, d ou f)."""
        ),
    ),
    "species": MethodBlock(
        _("a soma por espécie"),
        _("""Cada curva soma $g_{a\\ell}$ sobre os átomos e os orbitais de uma espécie."""),
    ),
    "orbital": MethodBlock(
        _("a soma por orbital"),
        _(
            """Cada curva soma $g_{a\\ell}$ sobre todos os átomos, com o mesmo tipo de orbital $\\ell$ (s, p, d ou f)."""
        ),
    ),
}
PDOS_ATOMS = MethodBlock(
    _("a seleção de átomos"),
    _(
        """Só entram os átomos escolhidos na figura, e a curva total é a soma das projeções deles, não a do sistema inteiro."""
    ),
)
PDOS_TOTAL = MethodBlock(
    _("a DOS total e o spilling"),
    _(
        """A curva total é a DOS que o `projwfc.x` calcula com todos os estados, sem projetar. A soma das projeções fica abaixo dela porque os orbitais atômicos não formam uma base completa. A parte da carga que eles deixam de fora é o *spilling*:

[[spilling]]

em que $N_e$ é o número de elétrons e $q_{a\\ell m}$ a carga de Löwdin de cada orbital."""
    ),
    (("spilling", r"\mathcal{S} = 1 - \frac{1}{N_e} \sum_{a\ell m} q_{a\ell m}"),),
)
PDOS_SUM = MethodBlock(
    _("a soma das projeções"),
    _(
        """A curva total é a soma de todas as projeções, porque não há a DOS total do `projwfc.x`. Ela fica um pouco abaixo da DOS real, já que os orbitais atômicos não descrevem toda a carga."""
    ),
)
GAP_DOS = MethodBlock(
    _("o gap lido na DOS"),
    _(
        """O gap da legenda é a largura do intervalo em que a DOS total é praticamente nula. O alargamento das curvas invade as bordas, e por isso ele é aproximado."""
    ),
)


def pdos_method(dataset: PdosDataset, params: PdosParams) -> Blocks:
    from .pdos.gap import gap_for
    from .pdos.params import is_shifted

    blocks = [PDOS_PROJECTION]
    if params.grouping in PDOS_GROUPS:
        blocks.append(PDOS_GROUPS[params.grouping])
    if params.atoms is not None:
        blocks.append(PDOS_ATOMS)
    elif params.show_total and dataset.data.total is not None:
        blocks.append(PDOS_SUM if dataset.data.total_is_sum else PDOS_TOTAL)
    if not is_shifted(dataset, params):
        blocks.append(REFERENCE_ABSOLUTE)
    elif dataset.fermi_level(params.fermi_source) != dataset.fermi(params.fermi_source):
        blocks.append(REFERENCE_MIDGAP)
    else:
        blocks.append(REFERENCE_FERMI)
    if params.legend_gap and params.show_legend:
        gap = gap_for(dataset, params)
        if gap is not None:
            blocks.append(GAP_DOS if gap.source == "dos" else GAP_PRINTED)
    return tuple(blocks)


# -- relaxation ------------------------------------------------------------------------------------
RELAX_BFGS = MethodBlock(
    _("o algoritmo BFGS"),
    _(
        """O `pw.x` faz um cálculo autoconsistente para cada geometria, obtém as forças sobre os átomos e move a estrutura com o algoritmo quasi-Newton BFGS [@giannozzi2009; @giannozzi2017]. O eixo horizontal conta essas geometrias, a partir de 0."""
    ),
)
RELAX_DAMPED = MethodBlock(
    _("a dinâmica amortecida"),
    _(
        """O `pw.x` faz um cálculo autoconsistente para cada geometria, obtém as forças sobre os átomos e move a estrutura com uma dinâmica amortecida, que perde energia até parar num mínimo [@giannozzi2009; @giannozzi2017]. O eixo horizontal conta essas geometrias, a partir de 0."""
    ),
)
RELAX_ENERGY = MethodBlock(
    _("a variação da energia"),
    _(
        """O primeiro painel mostra quanto a energia total muda de uma geometria para a seguinte, que o `pw.x` compara com o `etot_conv_thr`:

[[relax-energy]]"""
    ),
    (("relax-energy", r"|\Delta E|_i = \left|E_i - E_{i-1}\right|"),),
)
RELAX_ENTHALPY = MethodBlock(
    _("a variação da entalpia"),
    _(
        """Com a célula livre, a grandeza minimizada é a entalpia, com a pressão alvo $P_0$ do input e o volume $V$ da célula. O primeiro painel mostra quanto ela muda de uma geometria para a seguinte, que o `pw.x` compara com o `etot_conv_thr`:

[[enthalpy]]
[[relax-enthalpy]]"""
    ),
    (
        ("enthalpy", r"H = E + P_0 V"),
        ("relax-enthalpy", r"|\Delta H|_i = \left|H_i - H_{i-1}\right|"),
    ),
)
RELAX_FORCE = MethodBlock(
    _("a maior componente da força"),
    _(
        """A força mostrada é a maior componente, em módulo, entre todos os átomos $a$ e eixos $\\alpha$, sem contar as coordenadas fixas no input. É ela que o `pw.x` compara com o `forc_conv_thr`:

[[relax-force]]"""
    ),
    (("relax-force", r"F_{\max} = \max_{a,\alpha} \left|F_{a\alpha}\right|"),),
)
RELAX_NORM = MethodBlock(
    _("a força total"),
    _(
        """A força total impressa pelo `pw.x` é a norma das forças de todos os átomos. Ela cresce com o tamanho da célula e não é o critério de convergência:

[[relax-norm]]"""
    ),
    (("relax-norm", r"F_{\mathrm{tot}} = \Big(\sum_{a\alpha} F_{a\alpha}^2\Big)^{1/2}"),),
)
RELAX_PRESSURE = MethodBlock(
    _("a pressão"),
    _(
        """A pressão é um terço do traço do tensor de tensões $\\boldsymbol{\\sigma}$, com o sinal do `pw.x`: positiva quando a célula quer se expandir. As linhas tracejadas, quando aparecem, marcam a faixa aceita em torno da pressão alvo, $P_0 \\pm$ `press_conv_thr`.

[[pressure]]"""
    ),
    (("pressure", r"P = \tfrac{1}{3}\left(\sigma_{xx} + \sigma_{yy} + \sigma_{zz}\right)"),),
)
RELAX_VOLUME = MethodBlock(
    _("o volume da célula"),
    _(
        """O volume é o da célula de cada geometria, com os vetores $\\mathbf{a}_1$, $\\mathbf{a}_2$ e $\\mathbf{a}_3$ impressos pelo `pw.x`:

[[volume]]"""
    ),
    (
        (
            "volume",
            r"V = \left|\mathbf{a}_1 \cdot \left(\mathbf{a}_2 \times \mathbf{a}_3\right)\right|",
        ),
    ),
)


def relax_method(dataset: RelaxDataset, params: RelaxParams, shown: list[str]) -> Blocks:
    """``shown``: the panels drawn (``RelaxModule.panels_shown``)."""
    data = dataset.data
    blocks = [RELAX_DAMPED if data.dynamics == DAMPED_DYNAMICS else RELAX_BFGS]
    if "energy" in shown:
        enthalpy = any(is_enthalpy for __, is_enthalpy in data.convergence_deltas())
        blocks.append(RELAX_ENTHALPY if enthalpy else RELAX_ENERGY)
    if "force" in shown:
        blocks.append(RELAX_FORCE if data.has_max_force else RELAX_NORM)
        if data.has_max_force and params.show_total_force:
            blocks.append(RELAX_NORM)
    if "pressure" in shown:
        blocks.append(RELAX_PRESSURE)
    if "volume" in shown:
        blocks.append(RELAX_VOLUME)
    return tuple(blocks)


# -- SCF -------------------------------------------------------------------------------------------
SCF_ACCURACY = MethodBlock(
    _("a precisão estimada do SCF"),
    _(
        """Em cada iteração, o `pw.x` resolve as equações de Kohn-Sham com uma densidade de entrada e obtém outra, de saída, e mistura as duas para a iteração seguinte [@giannozzi2009; @giannozzi2017]. A precisão estimada da energia total é a energia de Coulomb da diferença entre elas, $\\Delta\\rho = \\rho_{\\mathrm{out}} - \\rho_{\\mathrm{in}}$, numa célula de volume $\\Omega$:

[[scf-accuracy]]

O ciclo termina quando esse número fica abaixo do `conv_thr`. Num cálculo com spin, soma-se um termo da diferença das magnetizações."""
    ),
    (
        (
            "scf-accuracy",
            r"\Delta_{\mathrm{scf}} = \frac{\Omega}{2} \sum_{\mathbf{G} \ne 0} "
            r"\frac{4\pi e^2}{G^2} \left|\Delta\rho(\mathbf{G})\right|^2",
        ),
    ),
)
SCF_DELTA = MethodBlock(
    _("a variação da energia entre iterações"),
    _(
        """A variação da energia é a diferença, em módulo, entre as energias totais de duas iterações seguidas. Ela começa na segunda iteração e não é o critério de convergência:

[[scf-delta]]"""
    ),
    (("scf-delta", r"|\Delta E|_i = \left|E_i - E_{i-1}\right|"),),
)
SCF_TOTAL = MethodBlock(
    _("a energia total por iteração"),
    _(
        """A energia mostrada é a energia total que o `pw.x` imprime em cada iteração. Só a da última, com o ciclo convergido, tem significado físico."""
    ),
)
SCF_MAGNETIZATION = MethodBlock(
    _("a magnetização da célula"),
    _(
        """As magnetizações total e absoluta são integrais, na célula, da diferença entre as densidades dos dois canais de spin:

[[magnetization]]

As duas são quase iguais num material ferromagnético. Num antiferromagnético, a total é nula, e a absoluta, não."""
    ),
    (
        (
            "magnetization",
            r"M = \int \left(\rho_\uparrow - \rho_\downarrow\right) d^3r, \qquad "
            r"M_{\mathrm{abs}} = \int \left|\rho_\uparrow - \rho_\downarrow\right| d^3r",
        ),
    ),
)


def scf_method(dataset: ScfDataset, params: ScfParams, shown: list[str]) -> Blocks:
    """``shown``: the panels drawn (``scf.panels_shown``)."""
    blocks = []
    if "accuracy" in shown:
        blocks.append(SCF_ACCURACY)
    if "energy" in shown:
        blocks.append(SCF_TOTAL if params.energy_mode == "total" else SCF_DELTA)
    if "magnetization" in shown:
        blocks.append(SCF_MAGNETIZATION)
    return tuple(blocks)


# -- convergence test ------------------------------------------------------------------------------
CONV_ECUT = MethodBlock(
    _("a energia em função do ecutwfc"),
    _(
        """Cada ponto é um SCF completo do `pw.x` [@giannozzi2009; @giannozzi2017] com outra energia de corte, `ecutwfc`, e a mesma malha de pontos k. Os pontos estão em ordem crescente da energia de corte."""
    ),
)
CONV_MESH = MethodBlock(
    _("a energia em função da malha de pontos k"),
    _(
        """Cada ponto é um SCF completo do `pw.x` [@giannozzi2009; @giannozzi2017] com outra malha de pontos k e as mesmas energias de corte. As malhas $n_1 \\times n_2 \\times n_3$ estão em ordem crescente do produto $n_1 n_2 n_3$."""
    ),
)
CONV_DELTA = MethodBlock(
    _("a variação da energia entre os pontos"),
    _(
        """A variação da energia é a diferença, em módulo, entre as energias totais de um ponto e do anterior, a partir do segundo:

[[conv-delta]]"""
    ),
    (("conv-delta", r"|\Delta E_i| = \left|E_i - E_{i-1}\right|"),),
)
CONV_CRITERION = MethodBlock(
    _("o critério de convergência"),
    _(
        """O ponto convergido, $c$, é o primeiro a partir do qual todas as variações seguintes da energia cabem na tolerância $\\tau$:

[[conv-criterion]]

Se a última variação passa da tolerância, não há ponto convergido."""
    ),
    (
        (
            "conv-criterion",
            r"c = \min \left\{ i : \left|E_j - E_{j-1}\right| \le \tau "
            r"\;\; \forall\, j > i \right\}",
        ),
    ),
)


def convergence_method(dataset: ConvergenceDataset, params: ConvergenceParams) -> Blocks:
    blocks = [CONV_MESH if dataset.by_mesh else CONV_ECUT]
    if params.show_delta:
        blocks.append(CONV_DELTA)
    if params.show_line:
        blocks.append(CONV_CRITERION)
    return tuple(blocks)
