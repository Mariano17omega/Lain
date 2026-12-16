# Converter um input

No menu **Ferramentas**, duas janelas convertem um input pronto do `pw.x` (scf, relax, nscf, bands…) sem mudar a
estrutura física: **Converter unidades do input…** e **Converter ibrav = 0…**. Uma terceira faz um input a partir de um
[CIF](#cif-para-input-do-pwx).

1. Selecione o input em "Arquivos" antes de abrir a janela, ou use **Escolher…** dentro dela.
2. A janela mostra o que leu (`ibrav`, unidades, número de átomos) e o input convertido, com as linhas alteradas
   destacadas.
3. **Salvar** cria um arquivo novo na pasta do input: `scf.in` vira `scf-units.in` ou `scf-ibrav.in` (depois
   `scf-units_2.in`, …). O original nunca muda.

Comentários, espécies, `if_pos` e os outros cartões saem como estavam.

## Unidades

| | Unidades |
|---|---|
| Célula (`CELL_PARAMETERS`) | `angstrom`, `bohr`, `alat` |
| Posições (`ATOMIC_POSITIONS`) | `angstrom`, `bohr`, `alat`, `crystal` |

- Com `ibrav ≠ 0` a célula vem do `ibrav` e do `celldm`, então só as posições mudam.
- Uma unidade omitida é a que o `pw.x` assumiria, e sai escrita no arquivo novo.
- Célula para `alat`: usa o `celldm(1)` ou o `A` do input; sem eles, grava `celldm(1)` com o comprimento do primeiro vetor.
- Célula de `alat` para `angstrom` ou `bohr`: `celldm(1)` e `A` saem, porque o `pw.x` para com *lattice parameter
  specified twice*. O `alat` passa a ser o comprimento do primeiro vetor; se ele mudou, as posições em `alat` e os
  k-points em 2π/alat são reescalados para os mesmos pontos, e a janela avisa.

!!! warning "Outros inputs em 2π/alat"
    Se o `alat` mudou, o que está em 2π/alat em **outros** inputs (o `xq` do `ph.x`, por exemplo) continua no valor
    antigo: revise-os.

## ibrav = 0

Descobre a rede com o spglib e reescreve o input com o `ibrav` dela, na **célula primitiva**. É a mesma conversão do
tipo [Constantes elásticas](../create-calc/thermo-pw.md).

- **Tolerância de simetria (symprec, Å)**: quanto um átomo pode estar fora da posição simétrica (padrão `0.001`, até
  `0.1`).
- O relatório traz grupo espacial, rede, `celldm`, átomos antes e depois, volume por átomo, desvio máximo e `K_POINTS`.
- `nbnd`, `tot_charge` e `tot_magnetization` são divididos com a célula; as notas dizem o que mudou.
- A conversão pode mudar os eixos e a origem da célula. Um input com `tefield`, `gate` ou `lelfield` é recusado quando
  o campo iria parar em outro lugar; `cell_dofree` e, com `lspinorb`, `angle1`/`angle2` ganham uma nota.

## Conferência

Antes de gravar, o texto convertido é lido de novo e comparado com o original; se a estrutura não for a mesma, nada é
gravado.

- **Unidades**: nenhum átomo ou vetor da célula pode se mover mais de 10⁻⁶ Å. Com `ibrav = 0`, o ASE lê o texto também,
  como segunda opinião.
- **ibrav = 0**: o spglib leva os átomos à posição simétrica exata, então o limite é o maior entre 2 × `symprec` e
  10⁻⁴ Å. O desvio real está no relatório.

São recusados, com o motivo: `space_group`, `crystal_sg`, cartões repetidos (inputs do `neb.x`), `celldm` sem índice e
contas no lugar de números (`1/3`).

## CIF para input do pw.x

**Converter CIF para input do pw.x…** faz um input só com a estrutura de um CIF (de um banco de dados, por exemplo). A
janela começa com o `.cif` selecionado, mostra a fórmula, o grupo espacial, a célula e o número de átomos, e **Salvar**
grava ao lado do CIF: `Ilite.cif` vira `Ilite.in` (depois `Ilite_2.in`, …).

- Saem todos os átomos da célula do CIF, já com a simetria aplicada, com `ibrav = 0`, `CELL_PARAMETERS angstrom` e
  `ATOMIC_POSITIONS crystal`. A caixa **Célula primitiva** reduz à primitiva sem mover átomos.
- O que depende do cálculo sai como `???`: `pseudo_dir` (a menos que o `config.yaml` tenha `jobs.pseudo_dir`),
  `ecutwfc`, `ecutrho`, os arquivos dos pseudopotenciais e os `K_POINTS`. Com `???` o `pw.x` para na leitura, em vez de
  usar um valor padrão sem avisar; o [visualizador](viewer.md) marca cada um como **Valor a preencher**.
- Depois de preencher, o `ibrav` da rede pode ser obtido com **Converter ibrav = 0…** (que precisa dos `K_POINTS`
  preenchidos).

!!! warning "CIF desordenado"
    Um input do `pw.x` tem um átomo por sítio. A janela avisa, acima da prévia, o que se perdeu: sítios com mais de uma
    espécie (entra a majoritária), sítios parcialmente vazios (entram cheios) e elementos que o CIF declara sem dar a
    posição (o hidrogênio, muitas vezes). Confira cada aviso antes de rodar.

Um CIF sem célula, sem átomos, ilegível ou com duas posições do mesmo átomo a menos de 0,5 Å não é convertido. Um CIF
com várias estruturas usa a primeira. Sem a lista das operações de simetria, o grupo é expandido na primeira escolha
(origem, eixos) dele, e a janela pede para conferir.

## Na detecção

O arquivo convertido não muda os gráficos nem o Resumo da pasta enquanto ninguém o rodar: `bands-units.in` é ignorado
pela [detecção](detection.md) se `bands.in` está na pasta e não há `bands-units.out`.

Código: `core/calc_create/convert/` (leitura, unidades, CIF, conferência, gravação), `core/calc_create/ibrav/`,
`ui/dialogs/convert/`, `ui/tools/convert_controller.py`.
