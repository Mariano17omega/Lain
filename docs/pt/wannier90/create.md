# Criar o cálculo, passo a passo

O tipo **Wannier90 (BoltzWann)** de [Criar cálculo](../create-calc/index.md) escreve uma pasta com tudo que o cluster
precisa. Esta página mostra o que o Lain decide, na ordem, e o que cada programa do script faz com o resultado. Os campos
do formulário estão em [Criar cálculo ▸ Wannier90](../create-calc/wannier90.md).

## O que o Lain decide

```mermaid
flowchart TD
    A["SCF base<br/>(pasta com entrada e saída)"] --> B{"nspin = 2<br/>ou noncolin?"}
    B -- sim --> X["recusado no passo 1"]
    B -- não --> C["lê prefix, malha K_POINTS,<br/>estrutura, E_F e HOMO/LUMO"]
    C --> D["NSCF: calculation = nscf, nosym, noinv,<br/>diago_full_acc, nbnd digitado,<br/>K_POINTS crystal com a malha inteira"]
    C --> G["geometria: boltz_2d_dir e kmesh<br/>(bulk ou superfície)"]
    C --> E["bordas do gap<br/>→ seis energias"]
    P["pastas opcionais:<br/>bandas e PDOS"] -.-> E
    P -.-> H
    P -.-> K
    E --> H["num_wann"]
    H --> K["kpoint_path"]
    K --> R["projeções iniciais:<br/>aleatórias, SCDM<br/>ou orbitais da PDOS"]
    D --> W
    G --> W
    R --> W["escreve: seed.win, seed.pw2wan.in,<br/>wannier90.qsub"]
    W --> M["com pasta: geracao.md<br/>com fingerprint: fingerprint.md"]
```

As linhas tracejadas são as pastas opcionais, lidas em segundo plano: sem elas, cada valor sai do SCF ou é digitado.
Um valor digitado vale como está, e o que depende dele parte dele. Os detalhes das bordas, das janelas e do `num_wann`
estão em [Janelas de energia e `num_wann`](windows.md); os das projeções, em [Projeções iniciais](projections.md).

### O NSCF na malha inteira

O Wannier90 precisa dos estados de Bloch em **todos** os pontos de uma malha de Monkhorst-Pack, sem redução por simetria:
são eles que alimentam as matrizes de sobreposição e de projeção abaixo. Por isso o NSCF:

- usa `nosym` e `noinv` e lista os pontos em `K_POINTS crystal`, na ordem do `kmesh.pl` do Wannier90 (o `kpoints` do
  `.win` é a mesma lista sem os pesos: o `pw2wannier90.x` para se as duas diferirem);
- é **centrado em Γ**: o deslocamento da malha do SCF não é usado (um aviso diz isso);
- calcula `nbnd` bandas com `diago_full_acc`, para que as vazias convirjam como as ocupadas; o `num_bands` do `.win` é
  esse mesmo `nbnd`, porque o `pw2wannier90.x` passa todas as bandas;
- troca tetraedros por smearing, que o `pw.x` não aceita com uma lista de pontos k.

### Bulk ou superfície

```mermaid
flowchart TD
    A["estrutura do SCF"] --> B["vácuo de cada eixo da rede:<br/>maior intervalo vazio entre átomos"]
    B --> C{"algum eixo com<br/>vácuo ≥ 5 Å?"}
    C -- não --> D["boltz_2d_dir = no<br/>kmesh = 60 60 60"]
    C -- sim --> E["normal ao plano periódico<br/>n = a_j × a_k"]
    E --> F{"n a menos de 10°<br/>de x, y ou z?"}
    F -- sim --> G["boltz_2d_dir = x, y ou z<br/>kmesh com 1 no eixo do vácuo<br/>(por exemplo, 60 60 1)"]
    F -- não --> H["aviso: o BoltzWann inverteria<br/>o bloco errado de σ"]
```

O `boltz_2d_dir` é a direção **cartesiana** normal ao plano periódico (a₁ × a₂ para um slab), e não o terceiro vetor da
rede: num slab com o eixo c inclinado, a normal ainda é `z`. Com ele, o BoltzWann só inverte o bloco 2×2 do plano para
obter o Seebeck ([o bloco do plano](fig-transport.md#plane-block)). Ao longo do vetor recíproco do eixo de vácuo as
bandas não dispersam, então um ponto basta. Vácuo em mais de um eixo também dá aviso.

## O que o cluster executa

```mermaid
sequenceDiagram
    autonumber
    participant Q as wannier90.qsub
    participant PW as pw.x
    participant W as wannier90.x
    participant P2W as pw2wannier90.x
    participant PP as postw90.x
    Q->>PW: SCF
    PW-->>Q: saída com JOB DONE
    Q->>PW: NSCF na malha inteira
    PW-->>Q: saída com JOB DONE
    Q->>W: -pp seed.win
    W-->>Q: seed.nnkp (".nnkp written" no .wout)
    Q->>P2W: seed.pw2wan.in
    P2W-->>Q: seed.mmn, seed.amn, seed.eig
    Q->>W: seed.win
    W-->>Q: funções de Wannier ("All done: wannier90 exiting")
    Q->>PP: seed.win
    PP-->>Q: tabelas do BoltzWann ("All done: postw90 exiting")
```

Cada passo é conferido antes do próximo: o `pw.x` e o `pw2wannier90.x` pelo `JOB DONE`, o `wannier90.x` e o `postw90.x`
(que não escrevem `JOB DONE`) pela última linha que escrevem no `<seed>.wout` e no `<seed>.wpout`. Um passo que falha manda o
e-mail do script e interrompe a cadeia; os erros do Wannier90 vão para o `<seed>.werr`.

| Passo | Programa | Lê | Escreve |
|---|---|---|---|
| 1 | `pw.x` | `scf_<prefix>.in` | a densidade de carga em `outdir/prefix.save` |
| 2 | `pw.x` | `nscf_<prefix>.in` | os estados de Bloch em cada ponto k da malha |
| 3 | `wannier90.x -pp` | `<seed>.win` | `<seed>.nnkp`: quais pontos k são vizinhos |
| 4 | `pw2wannier90.x` | `<seed>.pw2wan.in`, `.nnkp`, o NSCF | `.mmn`, `.amn`, `.eig` |
| 5 | `wannier90.x` | `.win`, `.mmn`, `.amn`, `.eig` | `.wout`, `_band.dat`, `_band.labelinfo.dat`, `.chk` |
| 6 | `postw90.x` | `.win`, `.chk`, `.eig` | `.wpout`, `_seebeck.dat`, `_elcond.dat`, `_sigmas.dat`, `_kappa.dat`, `_boltzdos.dat` |

### O que os passos 3 a 5 calculam

O passo 3 define, para cada ponto k, os vizinhos $\mathbf{k}+\mathbf{b}$ de uma discretização por diferenças finitas da
zona de Brillouin ([Marzari e Vanderbilt, 1997](https://arxiv.org/abs/cond-mat/9707145)). O passo 4 calcula, com os
estados do NSCF, duas matrizes:

$$
M_{mn}^{(\mathbf{k},\mathbf{b})} = \langle u_{m\mathbf{k}} \mid u_{n,\mathbf{k}+\mathbf{b}} \rangle ,
\qquad
A_{mn}(\mathbf{k}) = \langle \psi_{m\mathbf{k}} \mid g_n \rangle ,
$$

a sobreposição entre estados de pontos k vizinhos e a projeção sobre as funções iniciais $g_n$ (aleatórias ou do SCDM).
No passo 5, o `wannier90.x` primeiro **desemaranha** as bandas, escolhendo dentro da janela externa o subespaço de
dimensão `num_wann` que preserva a janela congelada ([Souza et al., 2001](https://arxiv.org/abs/cond-mat/0108084)), e
depois minimiza o espalhamento das funções de Wannier:

$$
\Omega = \sum_n \left( \langle r^2 \rangle_n - \lvert \langle \mathbf{r} \rangle_n \rvert^2 \right)
= \Omega_I + \Omega_D + \Omega_{OD} ,
$$

em que $\Omega_I$ é invariante de calibre (é o que o desemaranhamento minimiza) e $\Omega_D + \Omega_{OD}$ é o resto, minimizado
na wannierização ([Marzari et al., 2012](https://arxiv.org/abs/1112.5411)). Estes são os quatro números que o Lain mostra
nas figuras ([Como confiar num resultado](quality.md#convergence)). O passo 6 usa o resultado para interpolar as bandas e
integrar o transporte ([Seebeck, σ, σS e K](fig-transport.md)).

## As chaves fixas do `.win`

O `.win` segue o modelo do protocolo, e só as chaves do formulário mudam. As demais são fixas:

| Chave | Valor | Para que serve |
|---|---|---|
| `dis_num_iter`, `num_iter`, `conv_window` | 2000, 5000, 3 | o `wannier90.x` para quando o espalhamento converge e escreve `Wannierisation convergence criteria satisfied` (o padrão do Wannier90 é `dis_num_iter` = 200 e `conv_window` = −1, sem teste de convergência) |
| `dis_mix_ratio`, `kmesh_tol`, `num_print_cycles` | 0.5, 1e-5, 50 | mistura do desemaranhamento, tolerância dos vizinhos, passo das linhas impressas |
| `bands_plot` | `true` | escreve `<seed>_band.dat` e os rótulos, para a figura de bandas |
| `boltz_temp_min`, `boltz_temp_max`, `boltz_temp_step` | 50, 900, 5 (K) | a grade de temperaturas |
| `boltz_mu_step` | 0.01 eV | o passo da grade de μ (a faixa vem das [janelas](windows.md)) |
| `boltz_calc_also_dos`, `boltz_dos_energy_step`, `smr_type`, `boltz_dos_smr_fixed_en_width` | `true`, 0.01 eV, `gauss`, 0.03 eV | a DOS do BoltzWann, com alargamento gaussiano fixo ([DOS](fig-dos.md)) |
| `boltz_relax_time` | **1.0 fs** | o τ do BoltzWann |

!!! warning "O τ do `.win` gerado é 1 fs"
    O Wannier90 usa 10 fs por padrão, e é o valor que as referências do BoltzWann usam como representativo. Como σ, σS, K,
    κ_e e PF são proporcionais a τ, essa escolha muda a escala de várias figuras e do ZT total. Para outro valor, edite
    `boltz_relax_time` no `.win` e rode o `postw90.x` de novo (os passos 1 a 5 não dependem dele). Veja
    [τ e a aproximação de tempo de relaxação constante](fig-transport.md#tau).

## Os arquivos de apoio

- **`geracao.md`**: escrito quando há uma pasta de apoio, diz de onde veio cada valor (o E_F e as bordas usados, as seis
  energias com a regra de cada uma, o `num_wann`, as projeções e a tabela dos orbitais).
- **`fingerprint.md`** (opcional): guarda as pastas de apoio (`bands`, `pdos`, `thermo_pw`, `bulk_scf`) com uma chave
  fixa, que as [figuras](plot-algorithm.md#sources) leem para achar o que precisam sem perguntar.

Código: `core/calc_create/types/wannier90.py` e os módulos de `core/calc_create/wannier/` (`kmesh.py`, `geometry.py`,
`windows.py`, `edges.py`, `num_wann.py`, `scdm.py`, `win.py`); templates `qe/wannier90/seed.win.j2`,
`qe/wannier90/pw2wan.in.j2` e `qsub/wannier90.qsub.j2`.
