# Visualizador de texto e inputs

Arquivos de texto abrem em abas com números de linha.

- **Busca** `Ctrl+F` (`F3` / `Shift+F3` próximo/anterior), **Ir à linha…** `Ctrl+L`.
- Saídas QE coloridas (energias, erros, avisos, convergência).
- Arquivos > 4 MB mostram o início (1 MB) e o fim (2 MB) com números reais; o banner oferece **Abrir no editor
  externo** e **Carregar tudo** (até 64 MB).
- Menu da aba (ou clique do meio): **Fechar** (`Ctrl+W`), *outras / à direita / todas*, **Copiar caminho**,
  **Revelar no explorador**.
- Arquivos de job (`job.o<id>`, `.qsub`, `.slurm`, `.pbs`) abrem **somente leitura**; Markdown é renderizado.

## Inputs do QE

Cores de sintaxe e verificação de **escrita**: aspas abertas, namelist sem `/`, linha sem `=`, parêntese
desbalanceado, lógico/número malformado, namelist ou card com nome errado, opção de card inválida. Num input do pw.x,
também do **significado**, só com o texto: `ecutrho` que não passa de `ecutwfc` (o pw.x para) ou abaixo de
4 × `ecutwfc`; pseudopotencial US/PAW (pelo nome) com `ecutrho` ≤ 4 × e abaixo de 300 Ry; `smearing` sem `degauss`;
`nspin = 2` sem magnetização inicial; `relax`/`md` sem `&IONS` e `vc-relax`/`vc-md` sem `&CELL`; `nat` diferente das
linhas de `ATOMIC_POSITIONS`; malha `automatic` com 1 ponto num eixo sem vácuo de menos de 15 Å. Em qualquer input, um `???` por
preencher (o que um [CIF convertido](convert-input.md#cif-para-input-do-pwx) deixa). Erro (vermelho) é o
que faz o pw.x parar ou calcular outra coisa; aviso, o que roda mas tende a dar resultado ruim. Problemas são
sublinhados, marcados na margem e contados num banner (**Ir ao primeiro**, `F8` / `Shift+F8`). Uma faixa de *chips* mostra `calculation`, cutoffs, malha `K_POINTS` etc. (clique vai à linha).

**Comparar com…** abre uma aba com os parâmetros que diferem (`1d-8` = `1.0e-8`) ou os dois arquivos lado a lado.

## Resumo

Toda saída QE (pw.x, bands.x, projwfc.x…) tem **Resumo**: estado (`Concluído`/`Incompleto`/`Erro`), tempos WALL/CPU,
paralelização, memória, sistema, resultados (energias, Fermi/HOMO-LUMO e gap, magnetização, pressão, forças, progresso
do SCF e do BFGS) e avisos/erros — lido do arquivo, nunca salvo. **Copiar**, **Atualizar** e duplo clique abre a
saída na linha de origem.

Na saída do projwfc.x, **Resultados** traz o *spilling* (a fração da carga ocupada que a base atômica deixa de fora;
em amarelo acima de 5 %) e as **cargas de Löwdin** de cada átomo, por orbital (s, p, d, f), com ↑, ↓ e a polarização
(↑−↓) quando o cálculo tem spin. Se o projwfc.x as gravou em outro arquivo (`filowdin`) ou rodou com `pawproj`, a
linha diz que não estão na saída.

Na saída do thermo_pw (constantes elásticas), o resumo traz:

- **Constantes elásticas** e **Compliâncias**: as matrizes C_ij (kbar) e S_ij (1/Mbar), 6×6, como o thermo_pw as
  imprime (abra a linha da matriz), se os íons foram relaxados ou congelados e a pressão estimada, quando houver;
- **Módulos elásticos**: B, E, G e ν nas aproximações de Voigt, Reuss e Hill, em kbar (o Hill também em GPa), e a
  razão de Pugh e o módulo longitudinal quando a versão os imprime;
- **Velocidades do som** da média de Hill, com a frase do thermo_pw quando o sistema é instável;
- **Debye**: as temperaturas (a exata e a aproximada) e a velocidade média do som. Com o arquivo
  `therm_files/output_therm.dat_debye.g1` na pasta da saída, também a energia de ponto zero e Cv e entropia em
  J/(K·N·mol), com N o número de fórmulas unitárias da célula, perto de cada centena de 100 a 800 K (a linha mais
  próxima da tabela, com a temperatura dela).

Uma saída que parou antes das constantes elásticas mostra só o estado e os avisos. No menu de contexto, **Salvar
resumo** grava o mesmo conteúdo em `<saída>_resumo.md` (`_2`, `_3`… se já existir), no idioma da interface, com as
matrizes em tabelas.

Código: `ui/widgets/viewer/`, `core/viewer/`, `core/qe/input_lexer.py`, `input_lint.py`, `input_semantics.py`, `input_diff.py`,
`core/qe/summary/`, `core/qe/lowdin.py`,
`core/qe/thermo_pw.py`.
