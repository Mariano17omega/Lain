# Wannier90 (BoltzWann)

Transporte (condutividade elétrica, coeficiente Seebeck e outras grandezas, com o BoltzWann) a partir de funções de
Wannier, com um SCF de partida. A pasta roda a cadeia inteira: SCF, NSCF, `wannier90.x -pp`, `pw2wannier90.x`,
`wannier90.x` e `postw90.x`.

Esta página é a referência dos campos. O passo a passo, com diagramas, equações e os artigos em que cada escolha
se apoia, está na seção [Wannier90](../wannier90/index.md) (comece por [Criar o cálculo](../wannier90/create.md)).

- **Arquivos**: `wannier90.qsub`, `scf_<prefix>.in`, `nscf_<prefix>.in`, `<seed>.pw2wan.in` e `<seed>.win`, em que o
  seed é o `prefix` do SCF. O `.win` não tem campo "Nome do arquivo": todos os arquivos do Wannier90 levam o nome dele.
- **NSCF**: o SCF com `calculation = 'nscf'`, `nosym`, `noinv`, `diago_full_acc`, o **Número de bandas** (`nbnd`)
  digitado e `K_POINTS crystal` com **todos os pontos** da malha, como o `kmesh.pl` do Wannier90 os lista. A **Malha do
  NSCF e do Wannier90** (`mp_grid`, padrão o `K_POINTS automatic` do SCF) é centrada em Γ: o deslocamento do SCF não é
  usado (um aviso diz isso). Um SCF com tetraedros recebe smearing no NSCF (o `pw.x` recusa tetraedros com uma lista
  de pontos k).
- **Pastas que preenchem o `.win`** (aba do `.win`, opcionais, lidas em segundo plano; uma pasta que não serve fica
  vazia, com o motivo em vermelho):
    - **Pasta do cálculo de bandas**: as bordas do gap perto do E_F (as faixas de energia das bandas, juntas em blocos
      quando ficam a menos de 0.1 eV; a borda de baixo é o topo do bloco do E_F, a de cima o fundo do bloco seguinte)
      e o `kpoint_path`, com os mesmos pontos do `bands.in` (`K_POINTS crystal_b`, ou uma lista explícita cujos
      vértices são os pontos de alta simetria que o `bands.x` imprimiu). Os rótulos são os digitados no gráfico de
      bandas da pasta, senão os do cartão, senão `G` e `K<n>` (com aviso); `Gamma` vira `G`;
    - **Pasta do cálculo de PDOS**: o `num_wann`, a soma das multiplicidades (s = 1, p = 3, d = 5, f = 7) dos
      orbitais com 1 % ou mais dos estados da **janela externa** em vigor; sem a pasta de bandas, também as bordas
      (a região sem estados da DOS total que contém o E_F, ou a primeira acima). Com os autovalores do NSCF da pasta,
      avisa quando a janela externa tem menos bandas que `num_wann` num ponto k, a congelada mais, ou a banda mais
      alta desce abaixo de `dis_win_max`. Com as projeções SCDM, a saída do `projwfc.x` dela dá também μ e σ
      (abaixo);
    - **Pasta do thermo_pw (bulk)** e, num slab, **SCF do bulk**: só registrados no `fingerprint.md`, de onde os
      [gráficos](../plots/wannier90.md) os leem (o κ_L, o ZT total e a correção de superfície).

    O E_F é o da saída do SCF base; o de uma pasta só serve sem ela, e um que difere em mais de 0.05 eV dá aviso.
    Com uma pasta, a pasta nova recebe um `geracao.md` com o E_F e as bordas usados e de onde vieram, as seis
    energias com a regra, o `num_wann`, as projeções iniciais (com SCDM, μ e σ com a fonte, o ajuste da
    projetabilidade e por que a regra não valeu) e a tabela dos orbitais. Com **Gerar
    fingerprint.md** ligado, as quatro pastas vão para ele com uma chave fixa no rótulo (`bands`, `pdos`,
    `thermo_pw`, `bulk_scf`), que os gráficos leem em qualquer idioma.
- **`.win`**: o modelo do protocolo do usuário, em que só estas chaves mudam:
    - `boltz_2d_dir` (**Direção não periódica**): sai da estrutura do SCF. Um eixo da rede com vácuo de pelo menos 5 Å
      dá a direção cartesiana da normal ao plano periódico (`z` num slab no plano xy), e um bulk fica `no`. Vácuo em
      mais de um eixo, ou uma normal a mais de 10° de x, y e z, dá aviso;
    - `kmesh` (malha do BoltzWann, modo Avançado): `60 60 60`, com `1` no eixo do vácuo (`60 60 1`);
    - `num_bands` = o `nbnd` do NSCF (sem campo: o `pw2wannier90.x` passa todas as bandas, e o `wannier90.x` para com
      outro valor) e `num_wann` (**Funções de Wannier**, de 1 a `num_bands`; vazio = o da pasta de PDOS);
    - as seis energias (abaixo), `unit_cell_cart` e `atoms_cart` em `Ang` qualquer que seja a unidade do SCF, o
      caminho das bandas (`kpoint_path`, o mesmo editor do tipo [Bandas](bands.md); vazio = o da pasta de bandas, que
      editar fixa e **Restaurar o calculado** traz de volta; um ponto sem rótulo vira `K<n>`),
      `mp_grid` e `kpoints` (a lista do NSCF sem os pesos).

    As iterações são fixas, sem campo: `dis_num_iter = 2000`, `num_iter = 5000` e `conv_window = 3`, para o
    `wannier90.x` parar quando o espalhamento converge e dizer isso (`Wannierisation convergence criteria satisfied`,
    que os [gráficos](../plots/wannier90.md) conferem).

    O τ do BoltzWann (`boltz_relax_time`) também é fixo, em **1.0 fs** (o padrão do Wannier90 é 10 fs), e σ, σS, K, κ_e e
    PF são proporcionais a ele. Para outro valor, edite o `.win` e rode o `postw90.x` de novo
    ([τ](../wannier90/fig-transport.md#tau)).
- **Janelas de energia** (eV): um campo vazio é calculado das bordas da pasta de bandas, senão da de PDOS, senão da
  saída do SCF ao lado (seu nível de Fermi, ou o HOMO e o LUMO quando o `pw.x` os imprimiu), e o `.win` comenta a
  regra (`VBM(bands) - 1.500 eV`):
    - `boltz_mu_min` = borda de baixo − 1.5, `boltz_mu_max` = borda de cima + 1.0;
    - `dis_froz_min` = `boltz_mu_min` − 10 kT e `dis_froz_max` = `boltz_mu_max` + 10 kT a 900 K (o `boltz_temp_max` do
      modelo), para as caudas de Fermi de μ caberem na janela congelada;
    - `dis_win_min` = `dis_froz_min` − 5 e `dis_win_max` = `dis_froz_max` + 4.

    Um valor digitado é usado como está, e a janela seguinte parte dele. Sem a saída nem uma pasta, digite os seis.
    `dis_win_min < dis_froz_min ≤ dis_froz_max < dis_win_max` e `boltz_mu_min ≤ boltz_mu_max` são exigidos; uma cauda
    de μ fora da janela congelada é aviso. Só com o E_F, confira se μ alcança a banda de condução. A origem das bordas, a regra de 10 kT e a contagem do
    `num_wann` estão em [Janelas de energia e `num_wann`](../wannier90/windows.md).
- **Projeções iniciais** (aba do `.win`, também no modo Padrão), três botões de rádio, cada um com os seus campos:
  **Aleatórias (random)**, o padrão, mantém o
  `begin projections` / `random` / `end projections` do modelo. **SCDM (auto_projections)** escreve
  `auto_projections = true` no lugar deles e acrescenta ao `pw2wan.in` `scdm_proj = .true.`,
  `scdm_entanglement = 'erfc'`, `scdm_mu` e `scdm_sigma`: o `pw2wannier90.x` monta as projeções iniciais da matriz
  densidade, em vez de orientações aleatórias. As janelas e o desemaranhamento continuam, e o `num_wann` segue a
  contagem da PDOS.
    - **μ do SCDM** (`scdm_mu`) e **σ do SCDM** (`scdm_sigma`) aparecem só com SCDM, em eV na escala dos autovalores
      e das janelas (não relativa ao E_F). Vazio = a regra de Vitale et al. (2020) na saída do `projwfc.x` da pasta de
      PDOS: ½ erfc((ε − μ_fit)/σ_fit) ajustada por mínimos quadrados à projetabilidade (`|psi|^2`) de todos os
      estados, e então μ = μ_fit − 3 σ_fit e σ = σ_fit;
    - a regra vale só quando o ajuste converge com σ_fit > 0, μ_fit fica entre as energias dos estados e a média da
      projetabilidade dos estados no último 1 eV é menor que 0.1: o NSCF da PDOS precisa chegar aos estados que os
      orbitais atômicos já não descrevem, senão a regra extrapolaria. Sem isso, uma nota sob μ diz a primeira razão e
      os dois valores são pedidos (digite-os, ou refaça a PDOS com mais bandas). Sem a pasta de PDOS, digite os dois.
      Um σ igual a zero ou negativo deixa **Criar** desabilitado (o `pw2wannier90.x` para com ele).

    **Orbitais da PDOS** escreve, depois do `random`, uma linha por espécie com os orbitais que a pasta de PDOS mostra
    na janela externa (`O: p`, `Hg: s,d`). Uma espécie entra com um orbital quando algum átomo dela o tem com 1 % ou
    mais dos estados da janela; uma tabela somente leitura sob o rádio mostra espécie, orbital, "% da janela" e
    funções (2l+1 vezes os átomos da espécie), e o `num_wann` automático é a soma delas. Digitado maior, o resto fica
    aleatório (a janela diz quantas funções); menor, **Criar** fica desabilitado. Pede a pasta de PDOS e fica
    desligado com uma PDOS com spin-órbita.

    O diagrama de decisão e as equações estão em
    [Projeções iniciais: aleatórias, SCDM e orbitais da PDOS](../wannier90/projections.md).
- Um SCF com `nspin = 2` ou `noncolin` é recusado no passo 1.
- **Script**: o `pw.x` e o `pw2wannier90.x` são [conferidos](index.md#check-step) como sempre; o `wannier90.x` e o
  `postw90.x` não escrevem `JOB DONE`, então cada passo deles é conferido pela própria última linha (`.nnkp written` e
  `All done: wannier90 exiting` no `<seed>.wout`, `All done: postw90 exiting` no `<seed>.wpout`). Os erros deles vão
  para o `<seed>.werr`.

Código: `core/calc_create/types/wannier90.py` (campos em `types/wannier90_fields.py`, o que as pastas dão em
`types/wannier90_folders.py`, as projeções em `types/wannier90_scdm.py` e `types/wannier90_orbitals.py`, as regras e a leitura das pastas em
`core/calc_create/wannier/`, as projetabilidades em `core/qe/projectability.py`); templates `qsub/wannier90.qsub.j2`, `qe/wannier90/seed.win.j2` e
`qe/wannier90/pw2wan.in.j2`.
