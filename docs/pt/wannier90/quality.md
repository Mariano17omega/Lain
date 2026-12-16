# Como confiar num resultado

Nenhum aviso impede uma figura de abrir: o Lain desenha e **diz o que encontrou**. Esta página mostra a ordem em que vale
olhar os avisos do painel, a causa do problema mais grave (a banda espúria no gap) e o que o método não resolve, mesmo com
todas as conferências passando.

## A ordem de leitura

```mermaid
flowchart TD
    A["abri as figuras"] --> B{"o desemaranhamento convergiu?"}
    B -- não --> B1["aumente dis_num_iter<br/>e rode o wannier90.x de novo"]
    B -- sim --> C{"a wannierização convergiu?"}
    C -- não --> C1["aumente num_iter<br/>e use conv_window"]
    C -- sim --> D{"há × dentro de um gap do DFT, ou ∫DOS do<br/>BoltzWann num gap muito acima da do projwfc?"}
    D -- sim --> D1["banda espúria: refaça com janelas que<br/>cubram as bandas de interesse"]
    D -- não --> E{"× ou ■ na janela congelada,<br/>longe dos pontos da malha?"}
    E -- sim --> E1["erro de interpolação: funções pouco localizadas<br/>→ SCDM, mais iterações ou malha mais fina"]
    E -- não --> F{"os E_F, o volume e o sinal<br/>de σS conferem?"}
    F -- não --> F1["compare só runs da mesma estrutura<br/>e dos mesmos cutoffs"]
    F -- sim --> G["bandas e transporte confiáveis,<br/>na escala do τ escolhido"]
```

## Convergência da Wannierização {#convergence}

O Lain lê o `.wout` de mesmo nome do `.win` e mostra, em todas as figuras:

- **Desemaranhamento.** O `wannier90.x` chegou a `dis_num_iter` sem escrever que o critério de convergência foi satisfeito. Fora da
  janela congelada, o subespaço extraído não é o ótimo, e a interpolação perde precisão. O padrão do Wannier90 é
  `dis_num_iter` = 200; o `.win` gerado usa 2000. Sem desemaranhamento (`num_wann` = `num_bands`), nada é dito.
- **Wannierização.** A mensagem de convergência do `wannier90.x` só é escrita com `conv_window` maior que 1 (o `.win` gerado usa
  3; o padrão é −1, que roda as `num_iter` iterações sem testar). Sem ela, o Lain compara o espalhamento total das duas últimas
  iterações impressas e avisa se mudou mais de 0.01 %.
- **Espalhamentos.** O espalhamento total é a soma de três termos,

  $$
  \Omega = \Omega_I + \Omega_D + \Omega_{OD},
  $$

  em que $\Omega_I$ é invariante de calibre e o que o desemaranhamento minimiza, e $\Omega_D + \Omega_{OD}$ é o que a wannierização
  minimiza ([Marzari et al., 2012](https://arxiv.org/abs/1112.5411)). O Lain mostra os quatro valores do estado final e o maior
  espalhamento de uma única função, em Å². Quanto menores, mais localizadas as funções; um espalhamento de cerca de 100 Å²
  corresponde a um raio da ordem de 10 Å, comparável a uma célula pequena, e uma função assim não é interpolada bem pela
  malha usada (a precisão da interpolação cresce com a localização e com o número de pontos da malha original;
  [Yates et al., 2007](https://arxiv.org/abs/cond-mat/0702554)).
- **Sem o estado final** (o job foi interrompido, ou o `.wout` é só do `wannier90.x -pp`) e **sem o `.wout`** (a convergência
  não foi conferida) também são avisos.

O próprio tutorial 16 do Wannier90 manda conferir as duas convergências no `.wout` antes de usar o resultado
([Wannier90, tutorial 16](https://wannier90.readthedocs.io/en/latest/tutorials/tutorial_16/)).

## A banda espúria no gap {#spurious}

É o artefato que mais engana, porque a figura de transporte parece perfeitamente normal:

```mermaid
flowchart LR
    A["a janela congelada não alcança a banda de condução<br/>(ou μ ± 10 kT sai dela)"] --> B["o desemaranhamento mistura estados de valência<br/>e de condução da janela externa"]
    B --> C["o Hamiltoniano projetado tem autovalores<br/>em energias do gap do DFT"]
    C --> D["banda espúria: × no gap das bandas<br/>e ∫DOS do BoltzWann acima da do projwfc"]
    D --> E["o BoltzWann integra essas bandas como reais:<br/>S, σ e κ com μ no gap são artefato"]
```

Fora da janela congelada, o desemaranhamento forma combinações lineares dos estados da janela externa que minimizam $\Omega_I$
([Souza et al., 2001](https://arxiv.org/abs/cond-mat/0108084)); misturar um estado de condução com um de valência dá
autovalores em qualquer energia intermediária, inclusive no gap, e o BoltzWann não sabe que são falsos. O sintoma está em duas
figuras: **×** dentro do gap em [Bandas DFT × Wannier90](fig-bands.md#comparison) e uma ∫DOS do BoltzWann num gap bem maior
que a do `projwfc.x` em [DOS](fig-dos.md#gap-integral). O remédio é refazer o cálculo com as
[janelas](windows.md) do Lain, que fazem a janela congelada cobrir a faixa de μ mais 10 kT, e só usar o transporte com μ no gap
e do lado da condução depois disso.

## O que cada grupo de avisos diz

| Grupo | O que confere | Se aparecer |
|---|---|---|
| Convergência | os itens acima | aumente as iterações; veja a localização |
| E_F e janelas | o E_F de cada pasta e as janelas externa e congelada em E − E_F | os E_F devem coincidir; senão a comparação é entre escalas diferentes |
| τ | o τ usado, e se veio do `.wpout`, do `.win` ou do padrão | veja [τ](fig-transport.md#tau) |
| Célula | o volume do `.win` contra o do BoltzWann (tolerância de 0.05 Å³) e o bloco 2D em uso | o `.win` e o `postw90.x` devem ter a mesma célula |
| Bulk e superfície | a falta do bulk, o fator de superfície | [correção de superfície](layer-2d.md#surface-correction) |
| Bandas | número de bandas, gaps do DFT, pontos de alta simetria, ×, ■ | [comparação](fig-bands.md#comparison) |
| DOS | ∫DOS esperada (2·`num_wann`), alargamentos, ∫DOS em cada gap | [DOS](fig-dos.md) |
| Transporte | a grade, os pontos sem portadores, o sinal de σS, as componentes fora do plano, o ZT_e máximo | [S, σ, σS e K](fig-transport.md#masks) |
| thermo_pw e κ_L | se terminou (`JOB DONE`), os átomos, as densidades, as duas médias, T < θ_a, o ZT máximo | [κ_L](fig-kappa-l.md) |
| Faltando | as pastas que não foram dadas e o que deixa de existir | dê a pasta em **Pastas do Wannier90…** |

## O que o método não resolve {#limits}

- **A CRTA e o τ.** O τ é um parâmetro, e as grandezas proporcionais a ele só valem na escala escolhida
  ([τ](fig-transport.md#tau); [Ganose et al., 2021](https://doi.org/10.1038/s41467-021-22440-5) mostram os limites da aproximação).
- **O gap do DFT.** Um funcional que o subestima (o PBE, por exemplo) faz o transporte bipolar começar cedo demais nas curvas de
  S(T) a alta temperatura. O BoltzWann tem uma "tesoura" (`boltz_bandshift` e chaves ligadas, no manual do `postw90.x`) que o
  Lain não escreve: se quiser usá-la, edite o `.win` e rode o `postw90.x` de novo.
- **A malha do BoltzWann.** O `kmesh` é 60 por eixo, sem relação com o tamanho da célula. O tutorial 16 do Wannier90 sugere
  repetir o `postw90.x` com outra malha e conferir que o transporte não muda
  ([Wannier90, tutorial 16](https://wannier90.readthedocs.io/en/latest/tutorials/tutorial_16/)).
- **O spin.** Só um canal: `nspin = 2` e `noncolin` são recusados ao criar o cálculo. Um número ímpar de elétrons com
  `nspin = 1` passa sem aviso, e numa banda estreita semipreenchida isso pode ser um artefato (um adsorvato radicalar sem spin).
- **O κ_L.** É o modelo de Slack, com as ressalvas de [κ_L](fig-kappa-l.md#validity) e, para uma camada,
  de [Camada 2D](layer-2d.md#layer).

Todas as fontes de cada equação e de cada escolha estão em [Referências](references.md).
