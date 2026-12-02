# Bandas DFT × Wannier90

A figura põe as bandas interpoladas pelo Wannier90 (linha) sobre as do DFT (círculos), com as janelas de energia, os gaps e
as marcas onde os dois conjuntos não concordam. Ela serve para decidir se as funções de Wannier reproduzem as bandas que
importam **antes** de confiar no transporte, que usa exatamente essa interpolação.

## Arquivos lidos

- `<seed>_band.dat` e `<seed>_band.labelinfo.dat` (as bandas do Wannier90 e os pontos de alta simetria do caminho),
  `<seed>.eig` (os autovalores do DFT na malha do NSCF) e o `.win` (as janelas e a malha de pontos k);
- as bandas do `bands.x` da **pasta de bandas**, quando há (sem ela, a figura sai sem os círculos e sem a comparação).

## A interpolação que a linha mostra

Com as funções de Wannier $\lvert \mathbf{R}n \rangle$ o Hamiltoniano é guardado no espaço real, e a banda em **qualquer**
ponto k vem de uma soma de Fourier seguida de uma diagonalização
([Souza et al., 2001](https://arxiv.org/abs/cond-mat/0108084); [Yates et al., 2007](https://arxiv.org/abs/cond-mat/0702554)):

$$
H^{(W)}_{mn}(\mathbf{k}) = \sum_{\mathbf{R}} e^{i\mathbf{k}\cdot\mathbf{R}}\,
\langle \mathbf{0}m \rvert \hat H \lvert \mathbf{R}n \rangle ,
\qquad
U^\dagger(\mathbf{k})\, H^{(W)}(\mathbf{k})\, U(\mathbf{k}) = \mathrm{diag}\,(\varepsilon_{n\mathbf{k}}) .
$$

O desemaranhamento só garante que os autovalores da **janela congelada** coincidam com os do DFT **nos pontos k da malha do
NSCF**. Entre eles, a qualidade da interpolação depende de quão localizadas são as funções e de quão fina é a malha
([Yates et al., 2007](https://arxiv.org/abs/cond-mat/0702554)). Fora da janela congelada, as bandas são combinações dos
estados da janela externa e não precisam se parecer com as do DFT.

## O algoritmo

```mermaid
flowchart TD
    A["bandas do Wannier90: x em 1/Å (com 2π)<br/>bandas do bands.x: x em 2π/alat"] --> B["x do Wannier90 × alat/2π:<br/>a mesma unidade"]
    B --> C["E − E_F: cada conjunto pelo<br/>E_F da própria pasta"]
    C --> D["sombreia as janelas do .win:<br/>congelada e externa"]
    C --> E["gaps do DFT: vãos ≥ 0.1 eV<br/>entre as faixas das bandas<br/>(bands.x e .eig)"]
    C --> F{"os pontos de alta simetria dos<br/>dois caminhos coincidem?<br/>(2·10⁻³ em 2π/alat)"}
    F -- sim --> G["compara em cada k<br/>do caminho do DFT"]
    F -- não --> H["compara só nos<br/>pontos de alta simetria"]
    G --> I["× estado do Wannier90 sem estado DFT a 50 meV<br/>■ estado DFT da janela congelada sem par no Wannier90"]
    H --> I
```

### Janelas {#windows}

A janela congelada `[dis_froz_min, dis_froz_max]` e a externa `[dis_win_min, dis_win_max]` do `.win`, menos o E_F, são
sombreadas, com as bordas desenhadas. Como no Wannier90, sem `dis_froz_min` a janela congelada começa no fundo da
externa; sem `dis_win_min` e `dis_win_max`, a externa vai do menor ao maior autovalor do `.eig`; sem `dis_froz_max` não há
janela congelada.

### Gaps do DFT {#gaps}

Um gap é um vão de pelo menos 0.1 eV, em `E − E_F`, entre as faixas `(mínimo, máximo)` de energia de todas as bandas: as faixas
das bandas do `bands.x` e as dos autovalores do `.eig` são ordenadas, as que se tocam são unidas, e cada vão que sobra e
tem 0.1 eV ou mais é um gap. Ele aparece inteiro, mesmo além de ±3 eV, quando alcança a janela externa, a grade de μ ou ±2 eV.
É o sombreado cinza de todas as figuras contra μ.

### Comparação com o DFT {#comparison}

1. **Nos pontos de alta simetria** (os rótulos do `_band.labelinfo.dat`): se o ponto k está na malha do NSCF, o conjunto de
   comparação são os autovalores do `.eig` nele (o DFT exato); senão, o ponto mais próximo do caminho do `bands.x`.
2. **Ao longo do caminho**, quando os dois caminhos têm os mesmos pontos de alta simetria: em cada k do caminho do DFT,
   usa-se o k mais próximo do caminho do Wannier90 (mais denso). Acima da última banda que o `bands.x` calculou naquele k,
   nada é julgado.
3. **O critério** é uma distância de 50 meV:
    - **×** é um estado do Wannier90, procurado na janela congelada e em ±2 eV, sem nenhum estado DFT a menos de 50 meV;
    - **■** é um estado DFT da janela congelada, sem nenhum estado do Wannier90 a menos de 50 meV (a faixa de 50 meV ao
      lado de cada borda da janela não conta: ali o estado pode estar em qualquer um dos lados).

O diagnóstico da figura diz quantos estados foram marcados e em que pontos.

!!! info "Como ler as marcas"
    - Um **×** dentro de um gap do DFT, sobretudo fora da janela congelada, é a assinatura de uma banda **espúria** criada
      pelo desemaranhamento: estados de valência e de condução misturados dão autovalores em qualquer energia intermediária
      ([Souza et al., 2001](https://arxiv.org/abs/cond-mat/0108084)). O transporte com μ nesse gap é artefato; veja
      [Como confiar num resultado](quality.md#spurious).
    - Um **×** ou **■** dentro da janela congelada, **longe** dos pontos da malha, é erro de interpolação (funções pouco
      localizadas, malha grossa), não um estado perdido.
    - Uma **■** num ponto da própria malha merece atenção: ali os estados da janela congelada deveriam ser reproduzidos.
      Confira as janelas do `.win` e as linhas de E_F do diagnóstico.

!!! warning "Cada conjunto usa o E_F da própria pasta"
    As bandas do Wannier90 são deslocadas pelo E_F da pasta do Wannier90, as do `bands.x` pelo da pasta de bandas e a DOS do
    `projwfc.x` pelo da pasta de PDOS. Num isolante com smearing, o E_F que o `pw.x` imprime é arbitrário dentro do gap e
    pode diferir entre execuções; a diferença desloca um conjunto inteiro e gera marcas na janela toda. O diagnóstico
    lista os três E_F: confira se são o mesmo antes de interpretar as marcas.

## Onde ajustar

Janelas, marcas, estilo e cores estão no painel: [Gráficos ▸ Wannier90 ▸ Bandas e janelas](../plots/wannier90.md#bandas-e-janelas).

Código: `core/calculations/wannier90/render_bands.py`, `window_figures.py` e `data.py`; `core/analysis/transport.py`
(`dft_gaps`, `spurious_states`) e `core/analysis/band_match.py`.
