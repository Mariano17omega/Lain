# Seebeck (S), σ, σS e K

As quatro figuras desta página desenham, uma a uma, as tabelas que o BoltzWann escreve: `_seebeck.dat`, `_elcond.dat`,
`_sigmas.dat` e `_kappa.dat`. Os tensores dependem do potencial químico μ e da temperatura T, e por isso as figuras são
curvas contra `μ − E_F`. Aqui estão a teoria por trás das tabelas, o que o Lain faz com elas antes de desenhar e, em cada
subseção, o que cada figura mostra. As grandezas derivadas (κ_e, PF, ZT) estão em [κ_e, PF e ZT](fig-derived.md).

## Da estrutura de bandas às tabelas {#tdf}

O BoltzWann resolve a equação de Boltzmann semiclássica com um tempo de relaxação τ constante. Tudo parte da função de
distribuição de transporte (TDF), a soma sobre as bandas interpoladas e sobre a zona de Brillouin, com as velocidades de
banda $v_i$ obtidas da própria interpolação de Wannier
([Yates et al., 2007](https://arxiv.org/abs/cond-mat/0702554)):

$$
\Sigma_{ij}(E) = \frac{1}{V} \sum_{n\mathbf{k}} v_i(n\mathbf{k})\, v_j(n\mathbf{k})\, \tau_{n\mathbf{k}}\,
\delta\!\left(E - \varepsilon_{n\mathbf{k}}\right) .
$$

As três tabelas de tensores são integrais da TDF pesadas pela derivada da função de Fermi $f$
([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587), eqs. 5 a 8 do preprint):

$$
\sigma_{ij} = e^2 \!\int\! dE \left(-\frac{\partial f}{\partial E}\right) \Sigma_{ij}(E),
\qquad
(\sigma S)_{ij} = \frac{e}{T} \!\int\! dE \left(-\frac{\partial f}{\partial E}\right) (E-\mu)\, \Sigma_{ij}(E),
$$

$$
K_{ij} = \frac{1}{T} \!\int\! dE \left(-\frac{\partial f}{\partial E}\right) (E-\mu)^2\, \Sigma_{ij}(E),
\qquad
S = \sigma^{-1}(\sigma S),
$$

em que σS é o produto matricial dos dois tensores e as integrais só enxergam os estados a poucos kT de μ (a razão da
[regra de 10 kT](windows.md)). O σ, o σS e o K são simétricos (seis componentes); o S não é (nove).

### O que o Lain faz antes de desenhar

```mermaid
flowchart TD
    A["as quatro tabelas do BoltzWann"] --> B["ordena por (μ, T) e exige a grade regular completa,<br/>a mesma nas quatro"]
    B --> C["tensores: σ, σS e K simétricos (6 componentes)<br/>S inteiro (9 componentes)"]
    C --> D{"boltz_2d_dir"}
    D -- "x, y ou z" --> E["fica com o bloco 2×2<br/>do plano periódico"]
    D -- "no" --> F["fica com os tensores 3×3"]
    E --> G["marca os pontos sem portadores:<br/>σ singular, σ_ii ≤ 0 ou S = 0"]
    F --> G
    G --> H["confere S = −σ⁻¹(σS) do arquivo<br/>e usa σS = −(σS) do arquivo"]
    H --> I["figuras de S, σ, σS e K<br/>e as grandezas derivadas"]
```

#### O sinal {#sign}

O BoltzWann calcula $S = -\sigma^{-1}(\sigma S)_{\text{arquivo}}$, porque a carga do elétron é negativa. Logo o σS físico, o
que vale $S = \sigma^{-1}(\sigma S)$, é $-(\sigma S)_{\text{arquivo}}$, e é o que a figura de σS desenha. Em cada ponto bom o Lain
confere a relação e guarda o maior erro relativo; acima de $10^{-3}$ um aviso diz que o sinal não confere com o S do arquivo.

#### O bloco do plano {#plane-block}

Numa superfície (`boltz_2d_dir` = `x`, `y` ou `z`) não há resposta ao longo da normal, e o BoltzWann **inverte só o bloco 2×2**
de σ do plano para obter S. O Lain usa o mesmo bloco (para `z`, os eixos x e y; para `y`, x e z) e descarta o resto. Para
saber se o descarte importa, o aviso do painel diz o tamanho das componentes que envolvem a normal em relação à primeira
diagonal do plano. Com `boltz_2d_dir = no`, os tensores ficam 3×3.

#### Os pontos sem portadores {#masks}

Um ponto (μ, T) é marcado como **ruim** quando

- σ é singular: $\det\sigma / \lvert \prod_i \sigma_{ii} \rvert \le 10^{-10}$;
- alguma diagonal $\sigma_{ii} \le 0$;
- ou S é zero em todas as componentes (σ = 0 dentro de um gap a baixa temperatura).

Ali S, σ, σS e K ficam com os valores do arquivo, que dentro de um gap são zero (o BoltzWann escreve S = 0 onde σ = 0), e o
Lain põe [κ_e](fig-derived.md#kappa-e) em zero. A curva passa por zero em vez de ser interrompida; em escala log, que não
mostra o zero, ela corre na borda de baixo do painel. Portanto, um S nulo num gap frio quer dizer "sem portadores", e não um
Seebeck pequeno.

O painel diz quantos pontos são ruins. Isso é esperado dentro de um gap frio, e é um sinal a investigar fora dele.

## τ e a aproximação de tempo de relaxação constante {#tau}

Com $\tau_{n\mathbf{k}} = \tau$ (a aproximação de tempo de relaxação constante, CRTA), a TDF é proporcional a τ. Então:

| Grandeza | Depende de τ? |
|---|---|
| σ, σS, K, κ_e, PF | **proporcionais** a τ |
| S, ZT_e | não |
| ZT total | sim (κ_L não depende de τ) |

O Lain lê o τ usado no cálculo do `.wpout` ("Relaxation time (fs)"); se não houver, de `boltz_relax_time` no `.win`; senão,
usa 10 fs, o padrão do Wannier90, com um aviso. O título das figuras proporcionais a τ diz o valor (`τ = 1 fs`).

!!! warning "τ é um parâmetro, não um resultado"
    O `.win` que o Lain gera usa `boltz_relax_time = 1.0` fs, e as referências costumam usar 10 fs: o BoltzWann
    ([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587)) e a comparação de
    [Ganose et al. (2021)](https://doi.org/10.1038/s41467-021-22440-5) com a CRTA usam τ = 10 fs, e bancos de dados de
    transporte tabelam as grandezas por unidade de τ, tipicamente com 10⁻¹⁴ a 10⁻¹⁵ s
    ([Ricci et al., 2017](https://doi.org/10.1038/sdata.2017.85)); o BoltzTraP, em particular, mostra σ/τ
    ([Madsen e Singh, 2006](https://arxiv.org/abs/cond-mat/0602203)). Os valores absolutos de σ, κ_e, PF e do ZT total valem
    na escala do τ escolhido: comparar com um experimento pede um τ com base física.

    Para outro τ, edite `boltz_relax_time` no `.win` e rode o `postw90.x` de novo (o `wannier90.x` não precisa repetir).
    Como as grandezas são lineares em τ, $\sigma(\tau') = \sigma(\tau)\,\tau'/\tau$ dá a escala sem refazer a conta.

A CRTA ignora a dependência de τ com a energia e com o mecanismo de espalhamento. Um τ com base física vem do potencial de
deformação ([Bardeen e Shockley, 1950](https://doi.org/10.1103/PhysRev.80.72)) ou de taxas de espalhamento calculadas, como no
AMSET ([Ganose et al., 2021](https://doi.org/10.1038/s41467-021-22440-5)).

## Seebeck (S) {#seebeck}

**O que é.** O coeficiente Seebeck, a tensão termoelétrica por diferença de temperatura em circuito aberto, em μV/K.
Positivo com μ perto da banda de valência (condução por buracos) e negativo perto da banda de condução. Não depende de τ.

**Passos.** O tensor $S$ do arquivo (9 componentes), no bloco do plano, vezes $10^6$
(V/K → μV/K), contra $\mu - E_F$. As componentes fora da diagonal aparecem tracejadas, **todas** (S não é simétrico).

**Equação.** $S = \sigma^{-1}(\sigma S)$, com o sinal do arquivo $S = -\sigma^{-1}(\sigma S)_{\text{arquivo}}$.

**Avisos.** O sinal ([acima](#sign)), os [pontos sem portadores](#masks) e as componentes fora do plano que o bloco descartou.

## Condutividade elétrica (σ) {#sigma}

**O que é.** O tensor de condutividade da CRTA, em S/m, **proporcional a τ**. As diagonais podem ser vistas em escala log
(**Escala log (diagonais)**), o que ajuda perto de um gap, onde σ cai ordens de grandeza.

**Passos.** O tensor $\sigma$ do arquivo no bloco do plano e, numa superfície, multiplicado pelo fator de
[correção de superfície](layer-2d.md#surface-correction); contra $\mu - E_F$.

**Equação.** $\sigma_{ij} = e^2 \int dE\,(-\partial f/\partial E)\,\Sigma_{ij}(E)$.

**Avisos.** O volume: o BoltzWann divide σ pelo volume da célula que recebeu, e numa superfície essa célula inclui o vácuo.
O aviso do painel compara o volume do `.win` com o do BoltzWann (cabeçalho do `_boltzdos.dat`) e, com a correção ligada,
diz o fator usado.

## σS {#sigma-s}

**O que é.** O produto $\sigma S$, em A/(m·K), o coeficiente que acopla o gradiente de temperatura à corrente elétrica,
também **proporcional a τ**.

**Passos.** $-(\sigma S)_{\text{arquivo}}$ no bloco do plano (veja [o sinal](#sign)), com a correção de superfície,
se ligada.

**Equação.** $(\sigma S)_{ij} = \dfrac{e}{T}\int dE\,(-\partial f/\partial E)(E-\mu)\,\Sigma_{ij}(E)$ (com o sinal de $e$ da
convenção do BoltzWann).

**Avisos.** O sinal e os pontos sem portadores.

## Coeficiente K {#k-coefficient}

**O que é.** O coeficiente K do BoltzWann, em W/(m·K), **proporcional a τ**. **Não é a condutividade térmica eletrônica**: é a
resposta do fluxo de calor ao gradiente de temperatura com o campo elétrico nulo. A condutividade que o ZT usa é a de circuito
aberto, $\kappa_e = K - T\,S^{\mathsf T}\sigma S$ ([κ_e](fig-derived.md#kappa-e)).

**Passos.** O tensor $K$ do arquivo no bloco do plano, com a correção de superfície, se ligada.

**Equação.** $K_{ij} = \dfrac{1}{T}\int dE\,(-\partial f/\partial E)(E-\mu)^2\,\Sigma_{ij}(E)$.

**Avisos.** Os mesmos de σ. Lembre que só a parte eletrônica está aqui: em semicondutores e isolantes a rede costuma
dominar a condução de calor ([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587)), e é para isso que serve o
[κ_L](fig-kappa-l.md).

## Onde ajustar

Temperaturas, painéis, componentes, escala log, a correção de superfície e **Outra direção**:
[Gráficos ▸ Wannier90](../plots/wannier90.md). A grade de μ e T e a TDF vêm do `.win`
([chaves fixas](create.md)).

Código: `core/analysis/transport.py` (`TransportSet`, `plane_block`), `core/qe/wannier90/boltzwann.py` (leitura das
tabelas e do τ) e `core/calculations/wannier90/transport_figures.py` e `render_mu.py` (o desenho).
