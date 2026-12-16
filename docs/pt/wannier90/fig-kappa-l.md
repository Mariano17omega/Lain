# κ_L (Slack) e ZT total

O BoltzWann só calcula a condução de calor dos **elétrons**. Em semicondutores e isolantes, a rede costuma dominar, e sem ela o
ZT é um limite superior. O Lain estima a condutividade térmica de rede, κ_L, com o **modelo de Slack**, a partir das constantes
elásticas calculadas pelo thermo_pw e da estrutura do bulk, e a soma ao κ_e no **ZT total**. As duas figuras exigem a pasta
do thermo_pw ([de onde vem](plot-algorithm.md#availability)).

## As entradas {#inputs}

| Entrada | De onde vem | Onde entra |
|---|---|---|
| $\bar M$, massa atômica média (u) | `ATOMIC_SPECIES` do input do bulk | o prefator |
| $V/\text{átomo}$ (Å³) e $\delta = (V/\text{átomo})^{1/3}$ (Å) | a célula do bulk | $\theta_D$ e o prefator |
| $n$, átomos da célula **primitiva** | o spglib (tolerância 10⁻³ Å) sobre o bulk | $\theta_a$ e o prefator |
| $V_P$ e $V_G$ de Voigt-Reuss-Hill (m/s) | a saída do thermo_pw | a média de Hill |
| a velocidade média de Debye (direcional) | o thermo_pw ("Average Debye sound velocity") | a média direcional |
| $\nu$, a razão de Poisson de Hill | o thermo_pw | $\gamma$ |

O bulk vem do SCF escolhido para ele ou, sem esse, do input do `pw.x` que o thermo_pw leu
(um thermo_pw de [camada](layer-2d.md#layer), com vácuo, não serve de bulk).

## O modelo {#model}

Na forma de [Toher et al. (2014)](https://arxiv.org/abs/1407.7789), eqs. 17 a 19 do preprint (que seguem
Slack, 1979, e [Morelli e Slack, 2006](https://doi.org/10.1007/0-387-25100-6_2)):

$$
\kappa_L(\theta_a) = \frac{0.849 \cdot 3\sqrt[3]{4}}{20\pi^3\left(1 - 0.514\,\gamma^{-1} + 0.228\,\gamma^{-2}\right)}
\left(\frac{k_B \theta_a}{\hbar}\right)^{2} \frac{k_B\, \bar M\, V^{1/3}}{\hbar\, \gamma^{2}},
\qquad
\kappa_L(T) = \kappa_L(\theta_a)\,\frac{\theta_a}{T},
$$

com $V$ o volume da célula primitiva, $V^{1/3} = n^{1/3}\delta$. Reunindo os fatores, o Lain calcula

$$
\kappa_L(T) = A(\gamma)\; \frac{\bar M\, \delta\, n^{1/3}\, \theta_a^{3}}{\gamma^{2}\, T},
\qquad
A(\gamma) \simeq \frac{2.43\times 10^{-6}}{1 - 0.514/\gamma + 0.228/\gamma^{2}}
$$

em W/(m·K), com $\bar M$ em u e $\delta$ em Å (o fator numérico de $A$ já absorve $(k_B/\hbar)^3$ e as conversões). A
dependência em γ do denominador é a de [Julian (1965)](https://doi.org/10.1103/PhysRev.137.A128). Os outros ingredientes:

$$
\theta_D = \frac{2\pi\hbar}{k_B}\left(\frac{3}{4\pi\,(V/\text{átomo})}\right)^{1/3} v_a,
\qquad
\theta_a = \theta_D\, n^{-1/3},
\qquad
\gamma = \frac{3}{2}\,\frac{1+\nu}{2-3\nu}.
$$

- $\theta_D$ é a temperatura de Debye do modelo de Debye com a densidade atômica do bulk e a velocidade média do som $v_a$.
- $\theta_a$ é a temperatura de Debye **acústica**, que só conta os modos acústicos (os ópticos pouco conduzem calor); vem de
  $\theta_D$ por $n^{-1/3}$ (eq. 18 do artigo de Toher).
- $\gamma$ é o parâmetro de Grüneisen estimado da razão de Poisson (Belomestnykh e Tesleva, 2004; [Belomestnykh, 2004](https://doi.org/10.1134/1.1666949)),
  finito e positivo só para $-1 < \nu < 2/3$; fora disso o Lain recusa o cálculo e diz por quê.

```mermaid
flowchart TD
    A["SCF do bulk"] --> B["M̄, V/átomo, δ e n<br/>(célula primitiva pelo spglib)"]
    C["saída do thermo_pw"] --> D["V_P, V_G, ν e a<br/>velocidade direcional"]
    D --> E["v_a (uma das duas médias)"]
    B --> F["θ_D = (2πħ/k_B)·(3/(4π V/átomo))^(1/3)·v_a"]
    E --> F
    F --> G["θ_a = θ_D · n^(−1/3)"]
    D --> H["γ = (3/2)(1 + ν)/(2 − 3ν)"]
    G --> K["κ_L(T) = A(γ)·M̄·δ·n^(1/3)·θ_a³ / (γ²·T)"]
    H --> K
    B --> K
```

!!! example "Um número para conferir as fórmulas"
    Um material hipotético com $\bar M = 28.09$ u, $V/\text{átomo} = 20.0$ Å³, $n = 2$, $V_P = 8430$ m/s, $V_G = 5840$ m/s e
    $\nu = 0.22$ dá, pela média de Hill, $v_a = 6351$ m/s, $\theta_D = 697$ K, $\theta_a = 553$ K, $\gamma = 1.366$ e
    $\delta = 2.714$ Å, logo $\kappa_L(300\ \text{K}) = 94.5$ W/(m·K). São os números que **Salvar grandezas** grava
    ([abaixo](#save-quantities)).

## As duas médias da velocidade do som {#averages}

A velocidade média $v_a$ do modelo de Debye vem de uma de duas médias, escolhida em **Média das velocidades**:

$$
v_a^{\text{Hill}} = \left[\frac{1}{3}\left(\frac{1}{V_P^{3}} + \frac{2}{V_G^{3}}\right)\right]^{-1/3},
\qquad
v_a^{\text{dir.}} = \left\langle \frac{1}{v^{3}} \right\rangle^{-1/3} .
$$

- **Hill (isotrópica)** usa as velocidades de um agregado policristalino isotrópico, a partir dos módulos de Voigt-Reuss-Hill
  ([Anderson, 1963](https://doi.org/10.1016/0022-3697(63)90067-2)). É razoável num cristal pouco anisotrópico, e num material em
  camadas pode dar um κ_L bem maior.
- **Direcional (thermo_pw)** (o padrão) é a "Average Debye sound velocity" que o thermo_pw imprime: a média de $1/v^3$ dos três modos
  acústicos sobre todas as direções, calculada do tensor elástico inteiro pela equação de Christoffel. Com ela, θ_D é a
  "Debye temperature" do próprio thermo_pw.

```mermaid
flowchart TD
    P{"Média das velocidades<br/>do painel"} -- "Direcional (padrão)" --> Q{"o thermo_pw imprimiu a<br/>velocidade direcional?"}
    Q -- sim --> D["v_a direcional"]
    Q -- não --> H["v_a de Hill, com um aviso"]
    P -- "Hill" --> H
    D --> M["θ_D, θ_a e κ_L(T)"]
    H --> M
```

Os avisos das duas figuras trazem as duas médias lado a lado ($v_a$, $\theta_D$, $\theta_a$ e κ_L a 300 K). Quando a densidade
do bulk ($\bar M$ sobre o volume por átomo) difere em mais de 0.5 % da "Density of this solid" do thermo_pw, os avisos
mostram as duas densidades: as constantes elásticas são de outra estrutura, e o κ_L mistura dois cristais.

## Onde a lei 1/T vale {#validity}

A forma $\kappa_L \propto 1/T$ é o regime de Umklapp, e vale para $T \gtrsim \theta_a$
(Slack, 1979; [Morelli e Slack, 2006](https://doi.org/10.1007/0-387-25100-6_2)).
Abaixo de $\theta_a$ a curva é uma extrapolação e **superestima** κ_L (e, portanto, subestima o ZT). Por isso a figura de
κ_L sombreia a faixa $T < \theta_a$, com uma linha em $\theta_a$ (**Marcar T < θ_a**, ligada por padrão), e o ZT total avisa
cada temperatura desenhada abaixo de $\theta_a$. A curva vai da menor temperatura da grade (ou 50 K) até a maior, em 200
pontos.

## ZT total {#zt-total}

$$
ZT_{ii} = \frac{T\cdot \mathrm{PF}_{ii}}{\kappa_{e,ii} + \kappa_L}.
$$

PF e κ_e são os de [κ_e, PF e ZT](fig-derived.md), na diagonal e, numa superfície, com a
[correção de superfície](layer-2d.md#surface-correction). O κ_L é o do bulk ou, com a **aproximação 2D** ligada, o da
[camada](layer-2d.md#layer); **não** é multiplicado pelo fator de superfície e é o mesmo em todas as componentes (isotrópico).
Como PF e κ_e são proporcionais a τ e κ_L não é, o ZT total depende do [τ](fig-transport.md#tau) escolhido.

!!! warning "Convenções do ZT total"
    - Numa superfície **sem** a correção, σ e κ_e estão diluídos pelo vácuo e o ZT mistura grandezas da supercélula com o κ_L
      do bulk; o aviso diz isso.
    - O κ_L isotrópico do bulk é somado ao κ_e no plano de um material que pode ser muito anisotrópico.

## Salvar grandezas {#save-quantities}

O botão **Salvar grandezas** das figuras de κ_L e de ZT total grava `<seed>_grandezas.md` em `plots/` (sem sobrescrever:
`_2`, `_3`…), no idioma da interface: a pasta, a data e os arquivos lidos; as entradas da tabela [acima](#inputs); as duas
médias lado a lado, com κ_L em cada temperatura da grade e a usada marcada; e as fórmulas com as fontes. Serve para conferir o
cálculo depois sem abrir os arquivos originais. Sem κ_L (faltam o thermo_pw ou o bulk), o botão fica desligado e a dica diz
por quê.

## Onde ajustar

[Gráficos ▸ Wannier90 ▸ Condutividade térmica de rede](../plots/wannier90.md#condutividade-termica-de-rede-slack).

Código: `core/analysis/slack.py` (`slack_info`, `hill_velocity`), `core/analysis/bulk.py`,
`core/calculations/wannier90/kappa_slack.py`, `render_kappa.py` e `quantities.py`.
