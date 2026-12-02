# Janelas de energia e `num_wann`

Seis energias (em eV, na escala absoluta dos autovalores do `pw.x`) decidem o que o Wannier90 e o BoltzWann enxergam, e
o `num_wann` diz quantas funções de Wannier descrevem esse trecho das bandas. O Lain calcula todos eles por regras
encadeadas, cada janela partindo da de dentro; qualquer valor digitado vale como está.

## As quatro janelas

```mermaid
flowchart TB
    subgraph EXT["janela externa: dis_win_min a dis_win_max"]
        subgraph FRZ["janela congelada: dis_froz_min a dis_froz_max"]
            subgraph MU["faixa de μ do BoltzWann: boltz_mu_min a boltz_mu_max"]
                GAP["bordas do gap: topo da valência (baixo) e fundo da condução (cima)"]
            end
        end
    end
```

- **Faixa de μ** (`boltz_mu_min`, `boltz_mu_max`): o intervalo de potencial químico que o `postw90.x` varre.
- **Janela congelada** (`dis_froz_min`, `dis_froz_max`): os estados dentro dela entram **sem alteração** no subespaço
  final ([Souza et al., 2001](https://arxiv.org/abs/cond-mat/0108084)). Têm de cobrir os estados que o transporte vê.
- **Janela externa** (`dis_win_min`, `dis_win_max`): os estados que o desemaranhamento pode misturar para chegar ao
  subespaço de dimensão `num_wann`.

### A cadeia de regras

| Energia | Regra | Exemplo com topo da valência = 0.000 e fundo da condução = 1.000 eV |
|---|---|---|
| `boltz_mu_min` | borda de baixo − 1.5 eV | −1.500 |
| `boltz_mu_max` | borda de cima + 1.0 eV | 2.000 |
| `dis_froz_min` | `boltz_mu_min` − 10 kT, arredondado para baixo | −2.276 |
| `dis_froz_max` | `boltz_mu_max` + 10 kT, arredondado para cima | 2.776 |
| `dis_win_min` | `dis_froz_min` − 5 eV | −7.276 |
| `dis_win_max` | `dis_froz_max` + 4 eV | 6.776 |

O kT é o da temperatura máxima do BoltzWann (900 K, o `boltz_temp_max` do modelo), e $10\,k_B T = 0.776$ eV.

!!! info "Por que 10 kT?"
    As integrais do transporte pesam os estados pela derivada da função de Fermi,

    $$
    -\frac{\partial f}{\partial E} = \frac{1}{4 k_B T}\,\mathrm{sech}^2\!\left(\frac{E-\mu}{2 k_B T}\right)
    \;\approx\; \frac{1}{k_B T}\, e^{-\lvert E-\mu \rvert / k_B T}
    \quad (\lvert E-\mu \rvert \gg k_B T),
    $$

    que cai a cerca de $e^{-10} \approx 5\times 10^{-5}$ a 10 kT de μ
    ([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587), eqs. 5 a 7 do preprint). Só dentro da janela congelada os
    estados são os do DFT: fora dela, o desemaranhamento os recombina. Por isso a janela congelada vai de
    `boltz_mu_min` − 10 kT até `boltz_mu_max` + 10 kT, e o Lain avisa quando uma cauda de μ sai dela.

A ordem exigida é `dis_win_min < dis_froz_min ≤ dis_froz_max < dis_win_max` e `boltz_mu_min ≤ boltz_mu_max`: o
`wannier90.x` e o `postw90.x` param quando ela é violada, e o formulário desabilita **Criar** até você corrigir.

## De onde vêm as bordas do gap

```mermaid
flowchart TD
    A["bordas: baixo e cima"] --> B{"pasta de bandas?"}
    B -- sim --> C["junta as faixas de energia das bandas em blocos<br/>(faixas a menos de 0.1 eV)<br/>baixo = topo do bloco do E_F<br/>cima = fundo do bloco seguinte"]
    B -- não --> D{"pasta de PDOS?"}
    D -- sim --> E["região da DOS total sem estados<br/>que contém o E_F, ou a primeira acima<br/>baixo e cima = seus extremos"]
    D -- não --> F{"saída do SCF base"}
    F -- "HOMO e LUMO" --> G["baixo = HOMO<br/>cima = LUMO"]
    F -- "só o E_F" --> H["baixo = cima = E_F<br/>aviso: μ pode não alcançar a condução"]
    F -- "nada" --> I["digite as seis energias"]
```

O E_F é o da saída do SCF base, a execução que o `pw2wannier90.x` usa; o de uma pasta só vale sem ela, e uma diferença
de mais de 0.05 eV entre os dois dá aviso (pode ser outra estrutura). Cada energia do `.win` leva ao lado, em comentário,
a regra que a gerou (`VBM(bands) - 1.500 eV`).

!!! warning "Metais e isolantes com smearing"
    - Num **metal**, o E_F fica dentro de uma banda larga e o topo do bloco que o contém pode estar longe dele: então
      `boltz_mu_min` = topo − 1.5 deixa o E_F fora de μ. Confira se `[boltz_mu_min, boltz_mu_max]` contém o E_F e digite
      os valores se não contiver.
    - Com **só o SCF** num isolante com smearing, o `pw.x` imprime apenas o E_F, que pode cair em qualquer ponto do gap, e
      `boltz_mu_max` = E_F + 1.0 pode não alcançar a banda de condução. O aviso pede a pasta de bandas ou de PDOS.

## O número de funções de Wannier

O `num_wann` é a soma das multiplicidades dos orbitais que importam no trecho das bandas que a janela externa cobre:

```mermaid
flowchart TD
    A["arquivos pdos_atm do projwfc.x<br/>(um por átomo e por orbital)"] --> B["integra a PDOS de cada arquivo<br/>na janela externa (regra dos trapézios)"]
    B --> C["fração do arquivo =<br/>sua integral / soma de todas"]
    C --> D{"fração ≥ 1 %?"}
    D -- sim --> E["soma a multiplicidade:<br/>s = 1, p = 3, d = 5, f = 7"]
    D -- não --> F["o orbital não conta"]
    E --> G["num_wann"]
    G --> H{"em todo k: estados da janela congelada ≤ num_wann<br/>≤ estados da janela externa?"}
    H -- não --> I["aviso, com os autovalores do NSCF da PDOS"]
```

O desemaranhamento só existe se a janela externa tiver, em **todo** ponto k, pelo menos `num_wann` estados, e a
congelada, no máximo `num_wann` (o Wannier90 para com erro nos dois casos; veja o passo de
[Souza et al., 2001](https://arxiv.org/abs/cond-mat/0108084)). O Lain confere essas contagens com os autovalores do NSCF
da pasta de PDOS quando ele os imprimiu, e avisa também quando a banda mais alta desce abaixo de `dis_win_max` (o `nbnd`
cortou a janela externa).

!!! note "O limiar de 1 % é por arquivo"
    Cada arquivo `pdos_atm` é de **um átomo**. Numa supercélula grande, o peso de um elemento se divide por muitos átomos e
    cada um pode ficar abaixo de 1 %, mesmo somando muito. Confira a tabela de orbitais do `geracao.md` e digite o
    `num_wann` quando a contagem não corresponder à química do material: uma dimensão sem correspondência com orbitais
    localizados dificulta a localização ([Marzari et al., 2012](https://arxiv.org/abs/1112.5411)).

Código: `core/calc_create/wannier/windows.py`, `edges.py` e `num_wann.py`.
