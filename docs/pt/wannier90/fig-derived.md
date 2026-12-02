# κ_e, PF e ZT_e (e Outra direção)

As três figuras desta página não vêm de uma tabela do BoltzWann: o Lain as calcula combinando as de
[S, σ, σS e K](fig-transport.md), no mesmo bloco do plano, com os mesmos pontos mascarados e, em σ, σS, K, κ_e e PF, com a
mesma [correção de superfície](layer-2d.md#surface-correction), se ligada. Todas partem do mesmo produto de tensores:

$$
P = S^{\mathsf T}\,\sigma\,S, \qquad P_{il} = \sum_{jk} S_{ji}\,\sigma_{jk}\,S_{kl} .
$$

```mermaid
flowchart TD
    A["tensores do plano: σ, S e K<br/>(com a correção de superfície, se ligada)"] --> B["P = Sᵀ σ S"]
    B --> C["κ_e = K − T·P"]
    B --> D["PF_ii = P_ii"]
    C --> E["ruído numérico:<br/>κ_e,ii ≤ 10⁻⁶·K_ii vira NaN"]
    D --> F["ZT_e = T·PF_ii / κ_e,ii"]
    E --> F
    A --> G{"Outra direção ligada?"}
    G -- sim --> H["projeta em n: x_n = nᵀ X n<br/>κ_e,n = K_n − T·P_n"]
    G -- não --> I["componentes diagonais<br/>e fora da diagonal"]
```

## Condutividade térmica eletrônica (κ_e) {#kappa-e}

**O que é.** A condutividade térmica dos elétrons **em circuito aberto** (corrente nula), que é a que entra no ZT. Para um
meio isotrópico, $\kappa = K - T\sigma S^2$ ([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587)); com tensores,

$$
\kappa_e = K - T\, S^{\mathsf T}\sigma S .
$$

A transposta importa porque S não é simétrico (a relação de Onsager liga os dois coeficientes cruzados por uma transposição).

**Passos.** $K$ do arquivo menos $T\,P$ em cada ponto (μ, T), contra $\mu - E_F$. Os pontos ruins ficam NaN. Dentro de um gap, K e
$T\,P$ são dois números quase iguais e a diferença perde dígitos: quando $\kappa_{e,ii} \le 10^{-6}\,K_{ii}$ (mais de seis dígitos
perdidos, ou valor negativo), a diagonal é descartada (NaN) em vez de desenhada como ruído.

**Unidades.** W/(m·K), **proporcional a τ**, por volume da célula (precisa da correção de superfície numa superfície).

**Avisos.** Os pontos mascarados e os descartados por ruído.

## Fator de potência (PF) {#pf}

**O que é.** O fator de potência termoelétrico, em W/(m·K²), **proporcional a τ**.

**Equação.** A diagonal de $P$,

$$
\mathrm{PF}_{ii} = (S^{\mathsf T}\sigma S)_{ii} = \sum_{jk} S_{ji}\,\sigma_{jk}\,S_{ki} ,
$$

e **não** $S_{ii}^2\,\sigma_{ii}$: as duas coincidem só quando S e σ são diagonais. Com os termos fora da diagonal, usar
$S_{ii}^2\sigma_{ii}$ quebraria a identidade que liga as três grandezas,

$$
T \cdot \mathrm{PF}_{ii} + \kappa_{e,ii} = K_{ii},
$$

que vale em cada componente porque PF e κ_e usam a mesma contração.

**Passos.** O tensor $P$ já calculado, só a diagonal, mascarado e com a correção de superfície, se ligada.

## ZT eletrônico (ZT_e) {#zt-e}

**O que é.** A figura de mérito **sem** a parte de rede, portanto um **limite superior** do ZT:

$$
ZT_{e,ii} = \frac{T\cdot \mathrm{PF}_{ii}}{\kappa_{e,ii}} .
$$

Com $x = T\cdot\mathrm{PF}/K$, vale $ZT_e = x/(1-x)$: o ZT_e diverge quando $x \to 1$, isto é, quando $\kappa_e \to 0$.

**Por que não depende de τ nem do vácuo.** PF e κ_e são proporcionais a τ e ao mesmo fator de volume; na razão, eles se
cancelam. Por isso a figura não tem a seção de correção de superfície.

**Passos.** $T\cdot\mathrm{PF}_{ii}/\kappa_{e,ii}$ em cada ponto, na diagonal, em **escala log a partir de 1e-4**. Onde $\kappa_{e,ii} = 0$
o ZT_e é descartado (NaN) e o número de pontos descartados é contado no diagnóstico.

**Avisos.** O máximo de ZT_e por componente (a 300 K, ou a temperatura mais próxima da grade), em que μ ele ocorre, e os
pontos mascarados. Um ZT_e alto com μ dentro de um gap é sinal de ruído ou de banda espúria
([Como confiar num resultado](quality.md#spurious)), não de um bom termoelétrico.

O ZT com a condução da rede está em [κ_L e ZT total](fig-kappa-l.md#zt-total).

## Outra direção {#direction}

Por padrão as figuras mostram as componentes cartesianas. Em **Outra direção** (seção Transporte, desligada por padrão) o
Lain projeta cada tensor $X$ sobre o vetor unitário $\hat n = n/\lvert n\rvert$, dado em **n_x**, **n_y** e **n_z** nos eixos
cartesianos do `.win` (os mesmos dos tensores do BoltzWann):

$$
X_n = \hat n^{\mathsf T}\, X\, \hat n, \qquad
\mathrm{PF}_n = \hat n^{\mathsf T}(S^{\mathsf T}\sigma S)\,\hat n, \qquad
\kappa_{e,n} = K_n - T\,\mathrm{PF}_n,
$$

para S, σ, σS, K e κ_e. O PF_n **não** é $S_n^2\,\sigma_n$ (pelo mesmo motivo da diagonal), e $T\,\mathrm{PF}_n + \kappa_{e,n} = K_n$
continua valendo. O $\kappa_{e,n}$ também vira NaN quando é menor que $10^{-6}K_n$; o ZT_e,n e o ZT_n seguem a mesma forma.

A figura passa a ter um só painel, com uma curva por temperatura, o eixo Y com o subscrito n e o título com
`n = (1, 0, 1)`; **Painéis** e **Componentes** ficam desligados. Numa superfície (`boltz_2d_dir`) só os dois eixos do plano
existem; com n = (0, 0, 0) a figura volta às diagonais, com um aviso.

## Onde ajustar

[Gráficos ▸ Wannier90](../plots/wannier90.md): seção Transporte (temperaturas, painéis, componentes, direção) e Correção de
superfície.

Código: `core/analysis/transport.py` (`TransportSet`: `power`, `kappa_e`, `zte`), `core/analysis/transport_direction.py`
(`along`) e `core/calculations/wannier90/transport_figures.py`.
