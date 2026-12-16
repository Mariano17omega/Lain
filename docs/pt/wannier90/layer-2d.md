# Superfícies: correção de volume e camada 2D

Uma superfície (slab) ou um material 2D é calculado numa supercélula com **vácuo**. Isso afeta duas coisas nas figuras: as
grandezas por volume do BoltzWann (σ, σS, K e, derivadas, κ_e e PF) e o κ_L, que o modelo de Slack deduz para um cristal 3D.
Esta página explica as duas correções.

## Correção de superfície {#surface-correction}

O BoltzWann divide σ, σS e K pelo volume da célula que recebeu (o `Cell volume` do `_boltzdos.dat`). Numa superfície essa
célula inclui o vácuo, e o material parece diluído. A correção conta só o volume que o material ocupa, estimado com o bulk:

$$
N = \#\{\text{átomos da supercélula de elementos que existem no bulk}\}, \qquad
V_{\text{material}} = N\,\frac{V_{\text{bulk}}}{N_{\text{bulk}}}, \qquad
f = \frac{V_{\text{supercélula}}}{V_{\text{material}}},
$$

e σ, σS, K, κ_e e PF são **multiplicados por $f$**. S e ZT_e são razões e não mudam.

```mermaid
flowchart TD
    A["átomos da supercélula (.win)"] --> B["N = átomos de elementos que o bulk tem<br/>(um adsorvato de outro elemento fica de fora)"]
    C["bulk: volume por átomo"] --> D["V_material = N · V/átomo"]
    B --> D
    E["célula do .win:<br/>V_supercélula = abs(det(a₁, a₂, a₃))"] --> F["f = V_supercélula / V_material"]
    D --> F
    F --> G["σ, σS, K, κ_e e PF × f<br/>(S e ZT_e não mudam)"]
```

O resultado é o valor do próprio material, em unidades SI **3D**. Num slab feito de camadas inteiras do bulk, $f$ é a altura da
supercélula sobre a espessura do material, e esta forma dispensa a espessura e a direção da camada.

- **Quando liga.** A seção **Correção de superfície** vem marcada numa superfície com o bulk (o `.win` com `boltz_2d_dir` em
  `x`, `y` ou `z`, ou com um vácuo de pelo menos 5 Å ao longo de algum eixo) e desmarcada num bulk. O aviso do painel diz o
  fator e quantos átomos do bulk foram contados.
- **Convenções.** O volume de um adsorvato **fica fora** do $V_{\text{material}}$ (embora os estados dele, no gap, conduzam), e um
  átomo do adsorvato de um elemento que o bulk também tem (um H numa superfície hidroxilada) conta como material, porque o bulk
  não distingue os dois.
- **Sem o bulk** (nenhuma pasta de thermo_pw nem SCF do bulk), não há correção, e o aviso diz isso.

## κ_L de uma camada 2D {#layer}

A lei de Slack foi deduzida para um cristal 3D. Numa superfície, **Usar aproximação 2D** troca as velocidades e o volume do
bulk pelos de uma camada. A caixa aparece no diálogo de pastas, abaixo da **Pasta do thermo_pw**, e na seção **κ_L (Slack)**
do painel; as duas são a mesma escolha, guardada por pasta. Ela nasce desmarcada: sem ela o κ_L é o do bulk, com um aviso que
recomenda a aproximação quando ela pode ser calculada (o diálogo de pastas recomenda sempre).

O Lain olha a célula do input do `pw.x` da pasta do thermo_pw para saber de quem são as constantes elásticas. **Vácuo** é um
vazio de pelo menos 5 Å ao longo de um eixo da célula.

| A pasta do thermo_pw | Caixa | Módulos 2D | κ_L sem a aproximação |
|---|---|---|---|
| do **bulk** (sem vácuo), o caso comum | sua escolha | $C^{2D} = t\,C$, com $t$ a espessura da camada | o do bulk (3D) |
| da **própria camada** (com vácuo) | marcada e desativada | $C^{2D} = h\,C$, com $h$ a altura da célula | não há: os $C_{ij}$ vêm diluídos pelo vácuo |

```mermaid
flowchart TD
    A["thermo_pw: C_ij (kbar)"] --> B{"o input do pw.x<br/>tem vácuo?"}
    B -- "não: bulk" --> C["C2D = t · C do bulk<br/>no plano da superfície"]
    B -- "sim: camada" --> D["C2D = h · C<br/>h = altura da célula na normal"]
    C --> E["K2D, Y2D, G2D e ν2D"]
    D --> E
    E --> F["v_L = √((K2D + G2D) / ρ2D)<br/>v_T = √(G2D / ρ2D)"]
    F --> G["v_a de Hill com v_L e v_T"]
    E --> H["γ a partir de ν2D"]
    I["espessura t<br/>(digitada ou automática)"] --> J["V/átomo = A · t / átomos"]
    G --> K["κ_L da camada: o modelo de Slack<br/>com M̄, n e V/átomo da camada"]
    H --> K
    J --> K
```

Com o thermo_pw do bulk, a célula, os átomos, $n$ e a área $A$ são os do slab (o `.win`), com as massas do bulk e, para um
elemento que o bulk não tem, a massa atômica padrão. O plano dos $C_{ij}$ é o do slab, o que exige que ele esteja **nos eixos
do bulk**: cada vetor do slab no plano tem de ser uma combinação inteira dos vetores do bulk (tolerância de 3 %). Um slab
girado ou cortado de outra célula fica sem a aproximação, com o motivo no aviso.

### Os módulos 2D

O thermo_pw dá $C_{ij}$ em kbar. Multiplicados por um comprimento, eles viram módulos 2D, em N/m, com
$1\ \text{kbar}\cdot\text{Å} = 0.01$ N/m (por exemplo, $C = 1500$ kbar e 20 Å dão $C^{2D} = 300$ N/m). O comprimento é a
espessura $t$ da camada quando os $C_{ij}$ são os do bulk, e a altura $h$ da célula ao longo da normal (vácuo e camada juntos,
$V/A$) quando são os da própria camada:

$$
C^{2D} = t\,C \ \ (\text{bulk}) \quad\text{ou}\quad C^{2D} = h\,C \ \ (\text{camada}), \qquad
K^{2D} = \frac{C_{11} + C_{22} + 2\,C_{12}}{4}, \qquad
Y^{2D} = \frac{C_{11}\,C_{22} - C_{12}^{2}}{C_{11}}, \qquad
G^{2D} = C_{66}, \qquad
\nu^{2D} = \frac{K^{2D} - G^{2D}}{K^{2D} + G^{2D}},
$$

em que $C_{11}$, $C_{22}$, $C_{12}$ e $C_{66}$ são os do **plano** da camada:

| Normal da camada | Plano | $C_{11}$, $C_{22}$, $C_{12}$, $C_{66}$ do thermo_pw |
|---|---|---|
| `z` | xy | C11, C22, C12, C66 |
| `y` | xz | C11, C33, C13, C55 |
| `x` | yz | C22, C33, C23, C44 |

Com a espessura $t$ da camada, o Lain mostra também os módulos "quase 3D" $X^{3D} = X^{2D}/t$, em GPa.

### As velocidades e o modelo de Slack

As velocidades no plano saem de $K^{2D}$ e $G^{2D}$, com $\rho^{2D}$ a massa da célula da camada sobre a sua área $A$:

$$
v_L = \sqrt{\frac{K^{2D} + G^{2D}}{\rho^{2D}}}, \qquad v_T = \sqrt{\frac{G^{2D}}{\rho^{2D}}}.
$$

Numa folha isotrópica elas valem $\sqrt{Y^{2D}/(\rho^{2D}(1-\nu^2))}$ e $\sqrt{Y^{2D}/(2\rho^{2D}(1+\nu))}$, e, com os $C^{2D}$
dados, $t$ não entra nelas.
O resto é o modelo de Slack do bulk ([κ_L](fig-kappa-l.md#model)), com:

- $v_a = [(1/v_L^3 + 2/v_T^3)/3]^{-1/3}$, o modo fora do plano (ZA) tomado com $v_T$ como o segundo transversal;
- $\gamma$ de $\nu^{2D}$ pela mesma relação de Belomestnykh, que vale só para $-1 < \nu^{2D} < 2/3$;
- $\bar M$ e $n$ da camada, e o volume por átomo $V/\text{átomo} = A\,t/\text{átomos}$.

Com o thermo_pw da camada as velocidades não dependem de $t$, e $\kappa_L \propto t^{-2/3}$. Com o do bulk, $C^{2D}$ cresce
com $t$ e a massa por área não, então as velocidades vão com $\sqrt{t}$ e $\kappa_L \propto t^{5/6}$; na espessura automática
de um slab sem adsorvato, elas são as do bulk no plano.

### A espessura t

**Espessura da camada t (Å)** vazia é a da correção de superfície, $t = N\,(V/\text{átomo do bulk})/A$, com $N$ os átomos da
camada de elementos do bulk; o campo mostra o valor usado, e um valor digitado vale como está.

!!! warning "Limites desta estimativa"
    - O γ de Slack, deduzido para 3D, **não foi verificado** para uma camada: a relação com ν é a do cristal.
    - Sem o thermo_pw, com o slab fora dos eixos do bulk, com o plano fora dos eixos cartesianos, sem t, com $G^{2D} \le 0$ ou
      $K^{2D} + G^{2D} \le 0$, ou com $\nu^{2D}$ fora de $(-1, 2/3)$, não há κ_L 2D: o κ_L e o ZT total usam o bulk (3D), com um
      aviso que diz por quê. Com o thermo_pw da camada não há bulk a que voltar, e o κ_L fica vazio.
    - Um plano que contém a direção de empilhamento de um material em camadas, como o (010), pode dar $\nu^{2D}$ acima de 2/3.
    - Um thermo_pw com vácuo numa pasta que não é de superfície não dá κ_L.
    - Com a aproximação 2D ligada, **Média das velocidades** fica desligada (a camada usa a média de Hill das suas velocidades),
      e o título diz "κ_L de Slack da camada 2D".

Os avisos trazem $K^{2D}$, $Y^{2D}$, $G^{2D}$, $\nu^{2D}$, $t$, $\theta_a$ e κ_L(300 K) da camada e os módulos 3D equivalentes, e
**Salvar grandezas** ganha a seção "Camada (2D)", com a origem das constantes (bulk ou camada) e, quando há o κ_L do bulk, os
dois lado a lado e a indicação de qual a figura usa.

Código: `core/analysis/surface.py` (`surface_factor`), `core/analysis/layer2d.py` (`LayerModuli`, `LayerFacts`),
`core/calculations/wannier90/kappa_layer.py` e `quantities_layer.py`.
