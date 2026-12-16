# Teste de convergência

Calcula a energia total para vários valores de **um** parâmetro, com o resto do SCF igual: a energia de corte
(`ecutwfc`, com o `ecutrho` junto) ou a malha de k-points. A pasta tem **um** input e **um** script; o script faz os
inputs da série no cluster e roda um SCF de cada vez, no mesmo job.

- **Arquivos**: `scf_<prefix>.in` (o input base, já com o primeiro valor da série), `convergence.qsub`.
- **Pasta**: `Conv_ecutwfc` ou `Conv_kpoints`, conforme o campo **Variar**.

## Energia de corte

| Campo | Começa em |
|---|---|
| ecutwfc inicial, final e passo (Ry) | 40, 130 e 10 |
| Pseudopotencial | Manual |
| Fator (ecutrho / ecutwfc) | o do SCF de origem |

O valor final entra quando o passo cai nele: de 40 a 130, de 10 em 10, são 10 SCFs; de 40 a 125, o último é 120. O
formulário mostra a lista do que vai rodar.

Em cada SCF, `ecutrho = fator × ecutwfc`. O pseudopotencial é um atalho para o fator:

| Pseudopotencial | Fator |
|---|---|
| Norm-conserving (NC) | 4 |
| PAW | 4 |
| Ultrasoft (US/USPP) | 8 |
| Manual | o que você digitar |

Com PAW, 4 costuma bastar, mas depende da carga de aumento: compare com um fator maior em *Manual*. Um fator menor
que 4 só recebe um aviso; um fator até 1 é recusado, porque o `pw.x` para com erro.

Um SCF com `nr1`, `nr2`, `nr3` (ou `nr1s`…) recebe um aviso: a grade de FFT fica fixa e não acompanha o `ecutrho`.

## Malha de k-points

Uma malha por linha, com os números separados por espaços, na ordem em que devem rodar:

```
2 1 1 0 0 0
3 2 1 0 0 0
4 2 1
```

Três números bastam: os deslocamentos valem 0. São pelo menos duas malhas, e uma linha errada ou repetida é apontada pelo
número. Os cortes ficam como no SCF de origem. Um SCF com outro tipo de `K_POINTS` passa a usar `automatic`, com um aviso.

## O que o input base muda

- `restart_mode = 'restart'`, `startingpot = 'file'` e `startingwfc = 'file'` saem, com um aviso: cada SCF partiria do
  anterior, feito com outro corte ou outra malha.
- `outdir` e `pseudo_dir`, como nos outros tipos. O resto fica igual.

## O script

1. Confere a série inteira antes do primeiro `pw.x`.
2. Para cada valor, copia o input base para `inputs/` trocando só o valor, e lê a cópia de novo para conferir a troca.
3. Espera de 0 a 9 segundos, ao acaso, para um SCF não atrapalhar o seguinte.
4. Roda o `pw.x`, [confere o passo](index.md#check-step) e acrescenta a energia à tabela.

No primeiro SCF que falha o job termina, e a tabela fica com os pontos prontos. O que aparece na pasta:

| Variar | Inputs | Saídas | Tabela (valor e energia em Ry) |
|---|---|---|---|
| Energia de corte | `inputs/ecutwfc40.in` | `outputs/ecutwfc40.out` | `total_energy_vs_ecutwfc.txt` |
| Malha | `inputs/kpt2_1_1_0_0_0.in` | `outputs/kpt2_1_1_0_0_0.out` | `total_energy_vs_kpoints.txt` |

- **Outros valores**: mude-os no começo do script (`ECUT_START`, `ECUT_STOP`, `ECUT_STEP` e `ECUTRHO_FACTOR`, ou a lista
  `KMESHES`) e submeta de novo. A tabela recomeça do zero; os inputs e as saídas dos outros valores ficam.
- **Outro fator de `ecutrho` ou outro input base**: a série anterior não se mistura no gráfico. O script move `inputs/`,
  `outputs/` e a tabela para `previous_series_1/` (depois `_2`, e assim por diante), que também pode ser plotada. O
  arquivo `series_settings.txt` guarda os ajustes da série atual. O pull não apaga nada, então a sua cópia local mantém as
  saídas antigas em `outputs/`; o gráfico as reconhece pela cópia em `previous_series_N/` e as deixa de fora, com aviso.
- **Pools (`nk`)**: um só valor serve para a série inteira, escolhido pela menor malha.
- **Cancelar**: o Lain para o SCF que está rodando, e os seguintes não rodam.

Com dois pontos prontos, a pasta já abre no [gráfico do teste](../plots/convergence.md).

Código: `core/calc_create/types/convergence.py`, `convergence_fields.py` e `core/calc_create/series.py`; template
`resources/templates/qsub/convergence.qsub.j2`.
