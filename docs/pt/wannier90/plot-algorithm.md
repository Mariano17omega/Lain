# Do disco à figura: o algoritmo dos gráficos

Uma pasta do Wannier90 não tem um gráfico só, e sim dezenove, que partem dos mesmos dados. Esta página segue o caminho de
**Gerar gráfico** até a figura. As páginas seguintes detalham o que cada figura calcula; os botões do painel estão em
[Gráficos ▸ Wannier90](../plots/wannier90.md).

## Do clique à aba

```mermaid
sequenceDiagram
    autonumber
    actor U as Você
    participant G as Interface
    participant T as Segundo plano
    participant C as Cache do dataset
    U->>G: Gerar gráfico
    G->>T: planejar as pastas de apoio
    T-->>G: quais já se conhecem e quais faltam
    opt há uma pasta desconhecida
        G->>U: diálogo "Pastas do Wannier90"
        U-->>G: as escolhas, ou nada
    end
    G->>T: carregar o dataset
    T->>C: lê os arquivos e calcula os derivados
    C-->>G: um dataset, para as dezenove figuras
    G->>T: carregar cada figura que pode abrir (o .plot dela)
    T-->>G: parâmetros e dados prontos
    G-->>U: uma aba com todas as figuras, com avisos e tabela do CSV
```

A interface nunca lê nem interpreta arquivos: a leitura e as contas rodam em segundo plano, e o dataset é lido
**uma vez** para as dezenove figuras (um arquivo ilegível vira uma mensagem, não dezenove). Ele fica em cache, ligado ao tempo de
modificação e ao tamanho de cada arquivo lido, inclusive os das pastas de apoio: um refresh ou um pull de qualquer um
deles o descarta.

## De onde vêm as pastas de apoio {#sources}

```mermaid
flowchart TD
    A["pasta de apoio:<br/>bandas, PDOS,<br/>thermo_pw, SCF do bulk"] --> B{"escolhida no diálogo<br/>e guardada em .lain/?"}
    B -- sim --> U["usa a escolhida"]
    B -- não --> C{"está no fingerprint.md<br/>da pasta do Wannier90?"}
    C -- sim --> V["usa a do fingerprint.md"]
    C -- não --> D{"deixada vazia antes?"}
    D -- sim --> W["segue sem ela"]
    D -- não --> X["pergunta no diálogo, uma vez"]
```

Uma escolha explícita é mais nova que o arquivo, por isso vence o `fingerprint.md` (que o Lain nunca altera). Cada pasta
escolhida é conferida pelo **conteúdo**, e uma errada diz por quê. O SCF do bulk só é perguntado numa superfície sem um thermo_pw
do bulk (o input do `pw.x` dele já é o bulk). Numa superfície o diálogo abre também uma vez para a caixa
[**Usar aproximação 2D**](layer-2d.md#layer).

## O que é lido e o que é derivado {#dataset}

```mermaid
flowchart TD
    subgraph ARQ["arquivos da pasta do Wannier90"]
        WIN[".win"]
        GR["_seebeck, _elcond,<br/>_sigmas e _kappa"]
        BD["_boltzdos"]
        BA["_band.dat, labelinfo e .eig"]
        WO[".wout e .wpout"]
    end
    subgraph AP["pastas de apoio (opcionais)"]
        DB["bandas do bands.x"]
        PD["PDOS do projwfc.x"]
        BK["SCF do bulk"]
        TP["saída do thermo_pw"]
    end
    GR --> TS["tensores no bloco do plano<br/>com sinal e máscaras"]
    WIN --> JA["janelas, célula,<br/>boltz_2d_dir"]
    WO --> CV["convergência e τ"]
    BK --> SF["fator de superfície"]
    JA --> SF
    BK --> SL["κ_L de Slack<br/>(duas médias)"]
    TP --> SL
    TP --> L2["módulos 2D e κ_L da camada"]
    BA --> CP["comparação com o DFT:<br/>× e ■"]
    DB --> CP
    DB --> GP["gaps do DFT"]
    BA --> GP
    PD --> DS["DOS comparada"]
    BD --> DS
    TS --> F["as dezenove figuras"]
    SF --> F
    SL --> F
    L2 --> F
    CP --> F
    GP --> F
    DS --> F
    CV --> F
    JA --> F
```

Cada bloco do meio corresponde a uma página:

| Derivado | Onde está explicado |
|---|---|
| Tensores com sinal e máscaras | [Seebeck, σ, σS e K](fig-transport.md) |
| Fator de superfície | [Correção de superfície](layer-2d.md#surface-correction) |
| κ_L de Slack | [κ_L e ZT total](fig-kappa-l.md) |
| Módulos 2D e κ_L da camada | [Camada 2D](layer-2d.md#layer) |
| Gaps, × e ■ | [Bandas DFT × Wannier90](fig-bands.md) |
| DOS comparada | [DOS do BoltzWann](fig-dos.md) |
| Convergência, τ e os demais avisos | [Como confiar num resultado](quality.md) |

Cada parte **falha sozinha**: se a pasta de PDOS não pôde ser lida, a figura sai sem a DOS do `projwfc.x` e uma nota diz
por quê; só o `.win` e as quatro tabelas do BoltzWann são obrigatórios.

## Uma figura {#figure}

O dataset guarda os tensores **como o BoltzWann os escreveu**; a correção de superfície, a direção n, as temperaturas e a
média das velocidades de Slack são escolhas de cada figura, feitas ao desenhar. Para uma figura de transporte:

```mermaid
flowchart LR
    A["tensores do dataset"] --> B{"correção de superfície ligada<br/>e grandeza por volume?"}
    B -- sim --> C["multiplica por V_supercélula / V_material"]
    B -- não --> D
    C --> D{"Outra direção ligada?"}
    D -- sim --> E["projeta: nᵀ T n"]
    D -- não --> F["componentes xx, yy, zz<br/>e fora da diagonal"]
    E --> G["eixo μ − E_F<br/>uma curva por temperatura"]
    F --> G
    G --> H["gaps do DFT sombreados<br/>e linha em μ = E_F"]
    H --> I["avisos do painel<br/>e tabela do CSV"]
```

Uma temperatura fora da grade do BoltzWann usa a mais próxima, com um aviso. O CSV exportado leva só o que está
desenhado.

As irmãs **× T** fazem o mesmo caminho com os eixos trocados: a energia μ − E_F fica fixa (a mais próxima na grade de
μ, com um aviso quando não está nela) e o eixo X é a grade de temperaturas do BoltzWann. Sem eixo de μ não há gaps
sombreados: uma energia dentro de um gap DFT vira um aviso. O **ZT total × T** usa o κ_L de Slack de cada temperatura
da grade e sombreia T < θ_a. Cada figura tem o seu próprio `<tipo>.plot` em `plots/`, a sua exportação e o seu painel.

## Quais figuras abrem {#availability}

```mermaid
flowchart TD
    A["dataset carregado"] --> B["Bandas, DOS, S, σ, σS, K, κ_e, PF e ZT_e<br/>e as suas irmãs × T abrem sempre"]
    A --> C{"pasta do thermo_pw<br/>conhecida?"}
    C -- sim --> D["κ_L (Slack), ZT total<br/>e ZT total × T abrem"]
    C -- não --> E["apagadas na lista, com o motivo"]
    B --> F["sem a pasta de bandas ou de PDOS:<br/>sai sem a comparação correspondente"]
```

As dezenove são geradas juntas numa só aba; com `plot.ask_figures: true` no `config.yaml`, o Lain pergunta quais gerar,
e as outras são geradas quando você vai até elas. A figura vista por último fica guardada por pasta.

## Convenções comuns

- **Eixo de energia.** μ e E são mostrados relativos ao E_F (`μ − E_F`, `E − E_F`). O E_F do Wannier90 é o da saída do
  NSCF da pasta, senão o da saída do SCF; sem nenhum dos dois, as energias ficam absolutas e o eixo diz isso.
- **Unidades.** S em μV/K, σ em S/m, σS em A/(m·K), K e κ_e em W/(m·K), PF em W/(m·K²). ZT e ZT_e não têm unidade.
- **Números.** Ponto decimal em tudo, nas duas línguas; só o CSV usa vírgula decimal e `;` (para o Excel em pt-BR).

Código: `core/calculations/wannier90/` (`data.py` monta o dataset; `own_files.py` e `other_folders.py` leem as pastas;
`figure_sources.py` resolve as pastas de apoio; `figure_base.py`, `transport_figures.py`, `window_figures.py`,
`render_mu.py`, `render_bands.py` e `render_kappa.py` desenham), `ui/plot/figure_set.py` (a sequência acima) e `ui/plot/figure_tabs.py` (a aba).
