# Wannier90 (BoltzWann)

Uma pasta do Wannier90 + BoltzWann (detectada pelo `.win` e pelas tabelas `_seebeck.dat`, `_elcond.dat`,
`_sigmas.dat` e `_kappa.dat`) não tem um gráfico só: **Gerar gráfico** abre **dezenove figuras** numa só aba, cada uma
com o seu `<tipo>.plot`, a sua exportação (com o CSV) e o seu painel. Os dados são lidos uma vez para todas.

Esta página é a referência do painel e dos botões. Como cada figura é calculada (os passos, as equações e os artigos em
que cada escolha se apoia) está na seção [Wannier90](../wannier90/index.md): a primeira coluna da tabela abaixo leva
à página de cada figura, e [O algoritmo dos gráficos](../wannier90/plot-algorithm.md) segue o caminho de **Gerar
gráfico** até elas.

| Figura | O que desenha |
|---|---|
| [Bandas DFT × Wannier90](../wannier90/fig-bands.md) | as bandas do Wannier90 em linha e as do DFT (`bands.x`) em círculos, a janela congelada sombreada, os gaps DFT e as diferenças entre os dois conjuntos marcadas (veja [Bandas e janelas](#bandas-e-janelas)) |
| [DOS do BoltzWann](../wannier90/fig-dos.md) | a DOS do BoltzWann e, com a pasta de PDOS, a DOS total do `projwfc.x` e a do BoltzWann alargada à mesma largura |
| [Seebeck (S)](../wannier90/fig-transport.md#seebeck) | S (μV/K) × `μ − E_F` |
| [Condutividade elétrica (σ)](../wannier90/fig-transport.md#sigma) | σ (S/m), as diagonais em escala log |
| [σS](../wannier90/fig-transport.md#sigma-s) | σS (A/(m·K)), com o sinal coerente com S |
| [Coeficiente K](../wannier90/fig-transport.md#k-coefficient) | o K do BoltzWann (W/(m·K)), que não é κ_e |
| [Condutividade térmica eletrônica (κ_e)](../wannier90/fig-derived.md#kappa-e) | `K − T·Sᵀσ S` (W/(m·K)) |
| [Fator de potência (PF)](../wannier90/fig-derived.md#pf) | `Sᵀσ S` (W/(m·K²)), diagonais |
| [ZT eletrônico (ZT_e)](../wannier90/fig-derived.md#zt-e) | `T·Sᵀσ S/κ_e`, diagonais, escala log a partir de 1e-4 |
| [κ_L (Slack)](../wannier90/fig-kappa-l.md) | a condutividade térmica de rede do bulk (ou da camada 2D) pelo modelo de Slack × T, com a faixa T < θ_a marcada (veja [Condutividade térmica de rede](#condutividade-termica-de-rede-slack)) |
| [ZT total](../wannier90/fig-kappa-l.md#zt-total) | `T·Sᵀσ S/(κ_e + κ_L)`, diagonais |
| [Figuras × T](#figuras-contra-t) | as oito grandezas de transporte acima × T, numa energia μ − E_F fixa |

As figuras contra `μ − E_F` mostram, a uma temperatura, um painel das componentes diagonais e outro das fora da
diagonal (tracejadas); **Temperaturas** aceita várias, e então cada componente diagonal tem o seu painel, com uma
curva por temperatura. Cada valor é um chip (`300 K`): digite outro em **+ K** e tecle Enter para acrescentar, e use
o **×** do chip para remover (o último não sai). A vírgula digitada vale como ponto, e as curvas seguem a ordem dos
chips. Uma temperatura digitada fora da grade do BoltzWann vira a mais próxima (o chip mostra a usada);
uma gravada no `.plot` fora da grade usa a mais próxima, com um aviso.
Os gaps DFT ficam sombreados e a linha tracejada marca μ = E_F. O título, sem um digitado, diz a grandeza, a
temperatura e o τ do BoltzWann nas grandezas proporcionais a ele. Os avisos do painel são as verificações do cálculo
que tocam a figura (volume, convenção de sinal, pontos sem portadores, ∫DOS, estados espúrios, ZT_e máximo).

O fator de potência é a diagonal de `Sᵀσ S`, a mesma contração do κ_e, e não `S_ii²·σ_ii`: com os termos fora da
diagonal de σ e de S, `T·PF + κ_e = K` em cada componente. Com S e σ diagonais os dois coincidem.

**Outra direção** (seção Transporte, desmarcada por padrão) desenha cada grandeza ao longo de um vetor n, dado por
**n_x**, **n_y** e **n_z** nos eixos cartesianos do `.win` (os dos tensores do BoltzWann): a componente `nᵀT n`, com n
normalizado, de S, σ, σS, K e κ_e, e `PF_n = nᵀ(Sᵀσ S)n`, que não é `S_n²σ_n`. A figura tem então um só painel, uma
curva por temperatura, o eixo Y com o subscrito n e o título com `n = (1, 0, 1)`; **Painéis** e **Componentes** ficam
desligados, e a coluna do CSV leva a direção (`PF_n(1 0 1) 300 K`). Numa superfície (`boltz_2d_dir`) só aparecem os
dois eixos do plano. Com n = (0, 0, 0) a figura volta às diagonais, com um aviso. Cada figura guarda a sua direção no
seu `.plot`.

O painel mostra os valores automáticos nos próprios campos: **Título** traz o título da figura como texto editável
(basta mudar uma palavra), **μ − E_F mín** e **máx** em *auto* mostram os extremos da grade, os tamanhos de texto em
*auto* mostram o que a figura usa e **Cor do DFT** vazia mostra a cor do texto. Enquanto o campo não é editado o valor
continua automático: o título acompanha as temperaturas e não fica gravado no `.plot`; apagar o título volta ao
automático.

Um **gap DFT** é um intervalo de pelo menos 0.1 eV sem estado DFT (bandas do `bands.x` e autovalores do `.eig`), em
`E − E_F`. Ele aparece inteiro, mesmo quando vai além de ±3 eV (o gap de quase 4 eV de uma superfície não é cortado
em +3), desde que alcance a janela externa, a grade de μ ou ±2 eV.

## Figuras contra T

Cada figura de transporte (S, σ, σS, K, κ_e, PF, ZT_e e ZT total) tem uma irmã com o mesmo nome mais **× T**
(**Seebeck (S) × T**, **σS × T**, **ZT total × T**…): a mesma grandeza, com a mesma fórmula, unidade, sinal, correção
de superfície e κ_L, desenhada contra a temperatura numa energia fixa. Elas vêm depois das outras em **Tipo de
gráfico**.

- **Energias μ − E_F (eV)** (seção Transporte) toma o lugar de **Temperaturas**: uma ou mais, nos mesmos chips, com o
  campo **+ eV** (aceita negativas); o padrão é `0`, o E_F. A energia fixa é o potencial químico μ que o BoltzWann tabula, então a densidade de
  portadores muda com T. Sem E_F o campo vira **Energias μ (eV)**, absoluto. Uma energia fora da grade usa a mais
  próxima, com um aviso.
- Com uma energia, os painéis são os da irmã (diagonais e fora da diagonal); com várias, um painel por componente
  diagonal e uma curva por energia (legenda `0.5 eV`). **Outra direção** dá um painel com uma curva por energia.
- O eixo X é `T (K)`, entre **T mín (K)** e **T máx (K)** (vazios: a grade inteira). Não há gaps sombreados: uma
  energia dentro de um gap DFT gera um aviso, e a curva fica em zero onde o BoltzWann não tem estados.
- O título é o da irmã com `μ − E_F = 0 eV` no lugar da temperatura.
- **ZT total × T** usa o κ_L de Slack de cada temperatura da grade, com a seção **κ_L (Slack)** do ZT total, e
  **Marcar T < θ_a** (marcada) sombreia a faixa abaixo de θ_a, como na figura κ_L.
- O CSV tem `T (K)` na primeira coluna e uma coluna por curva, como `S_xx μ−E_F=0 eV (μV/K)` ou, numa direção,
  `PF_n(1 1 0) μ−E_F=0 eV (W/(m·K²))`.

## Convergência da Wannierização

O que cada aviso significa e o que fazer: [Como confiar num resultado](../wannier90/quality.md#convergence).

Antes de confiar nas bandas e no transporte interpolados, veja nos avisos do painel se o `wannier90.x` convergiu. As
figuras leem o `.wout` com o mesmo nome do `.win` e mostram:

- **O desemaranhamento não convergiu**: o `wannier90.x` chegou a `dis_num_iter` sem convergir. Fora da janela
  congelada o subespaço não é o ótimo e a interpolação perde precisão: aumente `dis_num_iter`. Sem desemaranhamento
  (`num_wann = num_bands`), nada é dito.
- **A wannierização não convergiu**: o arquivo não traz a mensagem de convergência do `wannier90.x` e o espalhamento
  total mudou mais de 0.01 % entre as duas últimas iterações impressas: aumente `num_iter` e use `conv_window`. A
  mensagem do `wannier90.x` só é escrita com `conv_window` maior que 1; sem ela, um espalhamento estável não é avisado.
- **Espalhamentos**: Ω_I, Ω_D, Ω_OD e o total do estado final, e o maior espalhamento de uma função, em Å². Quanto
  menores, mais localizadas as funções de Wannier. Com localização seletiva (`slwf_num`) esta linha não aparece.
- **Sem o estado final**: o job foi interrompido, ou o `.wout` é só do `wannier90.x -pp`.
- **Sem a saída do wannier90.x**: não há `.wout` na pasta, e a convergência não foi conferida.

Nenhum aviso impede uma figura de abrir.

## Bandas e janelas

O algoritmo da comparação e as equações: [Bandas DFT × Wannier90](../wannier90/fig-bands.md).

- **Janela congelada** e **Janela externa** sombreiam `[dis_froz_min, dis_froz_max]` e `[dis_win_min, dis_win_max]` do
  `.win` menos o E_F, com as bordas desenhadas (tracejada e pontilhada) e os valores na legenda
  (`janela congelada [-10.00, +7.02] eV`). Como no Wannier90, sem `dis_froz_min` a janela congelada começa no fundo da
  externa, e sem `dis_win_*` a externa vai do menor ao maior autovalor do `.eig`.
- **Marcar estados espúrios** põe um × num estado do Wannier90 sem estado DFT a menos de 50 meV, procurado na janela
  congelada e em ±2 eV, e **Marcar DFT sem par Wannier90** põe um quadrado num estado DFT da janela congelada que o
  Wannier90 não reproduz. A comparação é feita em cada ponto k do caminho DFT (e não só nos pontos de alta simetria),
  quando os dois caminhos têm os mesmos pontos de alta simetria; senão, como no script, só nesses pontos. Acima da
  última banda calculada pelo `bands.x` nada é julgado. O diagnóstico diz quantos estados foram marcados.
- Em **Estilo**: **Mostrar bandas DFT** e **Mostrar bandas Wannier90** (o CSV leva só o que aparece), **Traço do
  Wannier90** (só a linha, só marcadores ou os dois), **Marcador do Wannier90** e **Tamanho do marcador**, e as cores
  de cada elemento.
- A legenda fica ao lado dos eixos (com ~200 bandas não há espaço dentro), e a figura começa mais larga por isso.

## As outras pastas

As figuras leem, além da pasta do Wannier90, a **pasta de bandas** (a comparação DFT), a **pasta de PDOS** (a DOS do
`projwfc.x`), a **pasta do thermo_pw** (o κ_L e o ZT total; em geral a do bulk) e, numa superfície, o **SCF do bulk**
(quando não há um thermo_pw do bulk, cujo input do `pw.x` é o bulk). De onde vêm, em ordem:

1. o que você escolheu no diálogo **Pastas do Wannier90**, que o Lain guarda no `.lain/` da raiz;
2. o `fingerprint.md` da pasta, escrito pelo [Criar cálculo](../create-calc/wannier90.md) (o Lain nunca o altera);
3. o diálogo, uma vez, com o que falta.

No diálogo, cada linha mostra o caminho e de onde veio, com **Escolher…** e **Limpar**; uma pasta escolhida é
conferida pelo conteúdo, e uma errada diz por quê. Uma linha deixada vazia não é perguntada de novo. Numa superfície o
diálogo tem também a caixa **Usar aproximação 2D** (veja [κ_L de uma camada (2D)](#_l-de-uma-camada-2d)) e abre uma vez para
essa escolha, mesmo com todas as pastas conhecidas. Sem a pasta do
thermo_pw, **κ_L (Slack)**, **ZT total** e **ZT total × T** não abrem (um aviso diz isso); sem a de bandas ou a de PDOS, as
figuras saem sem a comparação. O botão **Pastas do Wannier90…** da seção **Arquivos** do painel reabre o diálogo e
refaz as figuras abertas com as pastas novas.

## Correção de superfície

A dedução do fator: [Superfícies: correção de volume e camada 2D](../wannier90/layer-2d.md#surface-correction).

O BoltzWann divide σ, σS, K e κ_e pelo volume da célula; numa superfície, a supercélula com o vácuo. A seção
**Correção de superfície** das figuras de σ, σS, K, κ_e, PF e ZT total tem **Corrigir pelo volume do bulk**, que
multiplica essas grandezas por `V_supercélula / V_material` (`V_material` = átomos das espécies do bulk × volume por
átomo do bulk). Ela vem marcada numa superfície com o bulk e desmarcada num bulk; o aviso do painel diz o fator usado.
S e ZT_e não mudam e não têm a seção.

## Condutividade térmica de rede (Slack)

O modelo, as equações e as fontes: [κ_L (Slack) e ZT total](../wannier90/fig-kappa-l.md).

As figuras **κ_L (Slack)** e **ZT total** têm a seção **κ_L (Slack)**. **Média das velocidades** escolhe a velocidade
média do som `v_a` do modelo de Debye, de onde saem θ_D, θ_a e κ_L:

- **Direcional (thermo_pw)**, o padrão: a "Average Debye sound velocity" que o thermo_pw imprime, a média dos três
  modos acústicos sobre as direções, calculada do tensor elástico inteiro. Com ela, θ_D é a "Debye temperature" do
  próprio thermo_pw. Se a saída não tiver essa linha, vale a de Hill, com um aviso;
- **Hill (isotrópica)**: `v_a = [(1/V_P³ + 2/V_G³)/3]^(−1/3)` com as velocidades de Voigt-Reuss-Hill, a aproximação
  de agregado isotrópico (Anderson, 1963). Num material em camadas ela pode dar um κ_L bem maior.

O título diz a média usada, e o ZT total e os CSV seguem a escolhida. A lei 1/T de Slack vale para T ≳ θ_a (o regime
de Umklapp): **Marcar T < θ_a**, ligada por padrão, sombreia na figura de κ_L a faixa abaixo de θ_a, com uma linha em
θ_a. Ali κ_L é extrapolado (superestimado), e o ZT total avisa cada temperatura desenhada abaixo de θ_a. Os avisos das
duas figuras trazem as duas médias lado a lado (v_a, θ_D, θ_a e κ_L a 300 K) e, quando a densidade do bulk difere da
"Density of this solid" do thermo_pw em mais de 0.5 %, as duas densidades: as constantes elásticas são de outra
estrutura.

**Salvar grandezas** grava `<seed>_grandezas.md` em `plots/`, sem sobrescrever (`_2`, `_3`…), no idioma da
interface: a pasta, a data e os arquivos lidos; as entradas (M̄, volume por átomo, δ, n, as densidades, B, Y, G, ν,
V_P e V_G de Hill, a velocidade direcional); as duas médias lado a lado, com κ_L em cada temperatura da grade e a
usada marcada; e as fórmulas, com as fontes. Sem κ_L (faltam o thermo_pw ou o bulk), o botão fica desligado e a dica
diz por quê.

### κ_L de uma camada (2D)

O fluxo de cálculo e a origem de cada módulo: [Camada 2D](../wannier90/layer-2d.md#layer).

Numa superfície, o κ_L pode sair de uma **aproximação 2D**. A caixa **Usar aproximação 2D** está no diálogo **Pastas do
Wannier90**, abaixo da **Pasta do thermo_pw**, e na seção **κ_L (Slack)** do painel; é uma só escolha, guardada por pasta.
Ela nasce desmarcada: o κ_L é o do bulk, com um aviso que recomenda a aproximação quando ela pode ser calculada, e você
pode continuar sem ela. O diálogo recomenda sempre, porque não lê os arquivos para saber isso.

- Com o thermo_pw do **bulk** (o caso comum), os C_ij do bulk no plano da superfície, vezes a espessura t da camada, viram
  módulos 2D (`C2D = t·C`). O slab precisa estar nos eixos do bulk;
- com o thermo_pw da **própria camada** (rodado com vácuo, de pelo menos 5 Å), `C2D = h·C`, com h a altura da célula. A caixa
  fica marcada e desativada, porque os C_ij diluídos pelo vácuo não dão um κ_L 3D.

No plano da camada (C11, C22, C12 e C66 em xy):

- `K2D = (C11 + C22 + 2·C12)/4`, `Y2D = (C11·C22 − C12²)/C11`, `G2D = C66` e `ν2D = (K2D − G2D)/(K2D + G2D)`;
- as velocidades no plano `v_L = √((K2D + G2D)/ρ2D)` e `v_T = √(G2D/ρ2D)`, com ρ2D a massa da célula sobre a área A;
- o resto é o Slack do bulk, com γ de ν2D, a massa média e o n da camada e o volume por átomo `A·t / átomos`.

Marcada, **Média das velocidades** fica desligada e o título diz "κ_L de Slack da camada 2D". A **Espessura da camada t
(Å)** vazia é a da correção de superfície, `t = N·(volume por átomo do bulk)/A`, com N os átomos da camada de elementos do
bulk, e o campo mostra o valor usado. Quando a conta 2D não é possível (slab fora dos eixos do bulk, plano fora dos eixos
cartesianos, sem t ou ν2D fora de (−1, 2/3)), κ_L e o ZT total usam o bulk, com um aviso que diz por quê. Os
avisos trazem K2D, Y2D, G2D, ν2D, t, θ_a e κ_L(300 K) da camada e os módulos K3D, Y3D e G3D (= X2D/t, em GPa), e
**Salvar grandezas** ganha a seção "Camada (2D)" com todas essas grandezas, a origem das constantes e, quando há o κ_L
do bulk, os dois lado a lado e se a figura usa a camada ou o bulk. O γ de Slack, deduzido para 3D, não foi verificado para uma camada.

## Uma aba com todas as figuras

Todas as figuras de uma pasta ficam numa só aba, **Wannier90 · _pasta_**, em quatro grupos: **Janela** (bandas e DOS),
**Transporte × μ − E_F**, **Transporte × T** e **Rede e ZT total** (κ_L, ZT total e ZT total × T).

- A barra da aba começa com **‹**, o nome **grupo › figura** e **›**. Com o foco na figura, **←** e **→** fazem o mesmo,
  e **Home** e **End** vão à primeira e à última. As que não podem abrir são puladas.
- Um clique no nome abre a lista por grupo, com ✓ na atual; um grupo que não pode abrir aparece apagado, com o motivo
  (**precisa do thermo_pw**).
- O painel **Ajuste do gráfico** mostra, abaixo de **Gerar Plot**, o nome da figura à vista com os mesmos **‹ ›**. Cada
  ajuste vale só para ela e vai para o `.plot` dela.
- A figura vista por último fica guardada por pasta no `.lain/` da raiz: é nela que a aba abre da próxima vez.

Embaixo da figura, uma **tira de miniaturas** mostra todas por grupo, com a atual marcada. Os chips **Todas** e um por
grupo a filtram (e a abrem, se recolhida); **Recolher** / **Mostrar** é lembrado. Na tira, uma figura pode estar gerada,
desatualizada (ponto âmbar), ainda não gerada (moldura tracejada com ⚡: clique para gerar) ou indisponível (cadeado:
falta uma pasta). A [aba Gráficos](index.md) mostra só as exportadas, e um clique numa figura de uma pasta sem aba aberta
gera só aquela.

**Gerar gráfico** (ou Ctrl+G) sem a aba aberta gera e salva as dezenove; se os arquivos já existem em `plots/`, a
pergunta de sobrescrita é uma só. Com a aba aberta, refaz e salva só a figura à vista: para refazer todas, feche a aba.
Com `plot.ask_figures: true` no `config.yaml`, o Lain pergunta quais gerar (**Quais gráficos?**) e lembra a última
escolha; uma figura que ficou de fora é gerada, sem salvar, quando você vai até ela.

**Exportar** (Ctrl+E) salva a figura à vista. **Exportar todas**, na barra da aba (ou **Gráficos › Exportar todas do
contêiner**, Ctrl+Shift+E), salva em `plots/` todas as já geradas e diz quantas faltaram.

Código: `core/calculations/wannier90/` (`module.py`, `figure_base.py`, `transport_figures.py`, `window_figures.py`,
`params.py`, `t_figures.py`, `energies.py`, `render_mu.py`, `render_t.py`, `render_kappa.py`, `render_bands.py`, `kappa_slack.py`, `quantities.py`, `table.py`,
`figure_sources.py`, `convergence.py`), `core/qe/wannier90/wout.py`, `core/analysis/slack.py`,
`core/analysis/band_match.py`, `ui/plot/figure_set.py`, `ui/plot/figure_tabs.py`, `ui/plot/figure_strips.py`, `ui/plot/panel_actions.py`,
`ui/dialogs/wannier_sources.py` e `ui/dialogs/choose_figures.py`.
