# Wannier90 (BoltzWann): visão geral

Esta seção explica **como** o Lain cria um cálculo Wannier90 + BoltzWann e **como** cada figura é calculada a partir dos
arquivos que ele produz: os passos, as equações e os artigos em que cada escolha se apoia. Para os campos do formulário e
os botões do painel, veja as páginas de referência [Criar cálculo ▸ Wannier90](../create-calc/wannier90.md) e
[Gráficos ▸ Wannier90](../plots/wannier90.md).

## As três fases

```mermaid
flowchart TD
    subgraph L1["Lain: Criar cálculo"]
        SCF["SCF base<br/>(saída e entrada)"] --> PLANO["plano: NSCF, .win,<br/>pw2wan.in, .qsub"]
        PASTAS["pastas opcionais:<br/>bandas, PDOS, thermo_pw"] -.-> PLANO
    end
    PLANO --> PASTA[("pasta do Wannier90")]
    PASTA --> QSUB
    subgraph CL["Cluster: wannier90.qsub"]
        QSUB["qsub"] --> A["pw.x: SCF"] --> B["pw.x: NSCF<br/>na malha inteira"] --> C["wannier90.x -pp<br/>escreve o .nnkp"] --> D["pw2wannier90.x<br/>.mmn, .amn, .eig"] --> E["wannier90.x<br/>funções de Wannier"] --> F["postw90.x<br/>BoltzWann"]
    end
    F --> SAIDA["arquivos: .wout, _band.dat, .eig,<br/>_seebeck, _elcond, _sigmas, _kappa, _boltzdos"]
    SAIDA --> PULL["Lain: pull para a pasta local"]
    subgraph L2["Lain: Gerar gráfico"]
        PULL --> DADOS["leitura em segundo plano<br/>e conferências"] --> FIG["11 figuras"]
    end
```

1. **[Criar o cálculo](create.md)**: a partir de um SCF, o Lain escreve o NSCF, o `<seed>.win`, o `<seed>.pw2wan.in` e o
   `wannier90.qsub`. Nada roda no seu computador. As [janelas de energia](windows.md) e as
   [projeções iniciais](projections.md) são as escolhas que mais pesam no resultado.
2. **Rodar no cluster**: o script encadeia os seis programas e confere cada passo pela última linha que ele escreve.
3. **[Plotar](plot-algorithm.md)**: depois do pull, **Gerar gráfico** lê os arquivos, confere a convergência e abre
   dezenove figuras. Sem a pasta do thermo_pw, o κ_L e o ZT total (contra μ e contra T) não abrem; sem a de bandas ou a de PDOS, as figuras saem sem a
   comparação com o DFT.

## A física em uma cadeia

```mermaid
flowchart LR
    A["Estados de Bloch do DFT<br/>ε_nk, ψ_nk"] --> B["Desemaranhamento<br/>janela externa e congelada"]
    B --> C["Funções de Wannier<br/>mínimo do espalhamento Ω"]
    C --> D["Hamiltoniano H(R)<br/>no espaço real"]
    D --> E["Interpolação de Fourier<br/>ε_nk e v_nk numa malha densa"]
    E --> F["TDF Σ_ij(E)<br/>com τ constante"]
    F --> G["σ, σS, K e S"]
    G --> H["κ_e, PF e ZT_e"]
    H --> J["ZT total"]
    I["κ_L de Slack<br/>(bulk + thermo_pw)"] --> J
```

As funções de Wannier ([Marzari e Vanderbilt, 1997](https://arxiv.org/abs/cond-mat/9707145); revisão em
[Marzari et al., 2012](https://arxiv.org/abs/1112.5411)) dão um Hamiltoniano compacto no espaço real. Com ele, as bandas e
as velocidades são calculadas em qualquer ponto k por uma soma de Fourier
([Yates et al., 2007](https://arxiv.org/abs/cond-mat/0702554)), o que torna viável a malha densa de que o transporte
precisa. O BoltzWann ([Pizzi et al., 2014](https://arxiv.org/abs/1305.1587)) integra essas bandas na equação de
Boltzmann com tempo de relaxação constante e devolve σ, σS e K. O restante (κ_e, PF, ZT) o Lain calcula
dessas tabelas, e o κ_L vem de outro modelo, o de Slack, com as constantes elásticas do thermo_pw.

## Qual figura vem de onde

| Figura | Arquivos que ela lê | Como é calculada |
|---|---|---|
| Bandas DFT × Wannier90 | `<seed>_band.dat`, `<seed>_band.labelinfo.dat`, `<seed>.eig`, `.win`; bandas do `bands.x` | [Bandas](fig-bands.md) |
| DOS do BoltzWann | `<seed>_boltzdos.dat`; DOS do `projwfc.x` (pasta de PDOS) | [DOS](fig-dos.md) |
| Seebeck (S) | `_seebeck.dat` | [S](fig-transport.md#seebeck) |
| Condutividade elétrica (σ) | `_elcond.dat` | [σ](fig-transport.md#sigma) |
| σS | `_sigmas.dat` | [σS](fig-transport.md#sigma-s) |
| Coeficiente K | `_kappa.dat` | [K](fig-transport.md#k-coefficient) |
| Condutividade térmica eletrônica (κ_e) | `_kappa.dat`, `_elcond.dat`, `_seebeck.dat` | [κ_e](fig-derived.md#kappa-e) |
| Fator de potência (PF) | `_elcond.dat`, `_seebeck.dat` | [PF](fig-derived.md#pf) |
| ZT eletrônico (ZT_e) | as três anteriores | [ZT_e](fig-derived.md#zt-e) |
| κ_L (Slack) | pasta do thermo_pw; SCF do bulk | [κ_L](fig-kappa-l.md) |
| ZT total | as de ZT_e, mais o κ_L | [ZT total](fig-kappa-l.md#zt-total) |

Todas leem também o `.win` (célula, janelas, `boltz_2d_dir`), o `.wout` (convergência) e o `.wpout` (τ).

## O que o método não resolve

!!! warning "Limites que valem para qualquer figura"
    - **τ é um parâmetro, não um resultado.** σ, σS, K, κ_e e PF são proporcionais a τ, e o ZT total também depende dele.
      S e ZT_e não dependem ([τ](fig-transport.md#tau)).
    - **O gap vem do DFT.** Com um funcional que o subestima, o transporte bipolar começa cedo demais nas curvas de S(T)
      a alta temperatura.
    - **O κ_L é o modelo de Slack**, uma estimativa a partir das constantes elásticas, e vale para T ≳ θ_a
      ([κ_L](fig-kappa-l.md#validity)).
    - **Só uma componente de spin**: um SCF com `nspin = 2` ou `noncolin` é recusado ao criar o cálculo.

Antes de confiar em qualquer curva, passe por [Como confiar num resultado](quality.md). As fontes de cada afirmação estão
em [Referências](references.md).
