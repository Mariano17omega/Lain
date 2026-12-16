# Grids

O botão **Grids** (barra de atividades; menu *Gráficos ▸ Grids…*) combina figuras numa só, N × M (até 6 × 6), como
num artigo. A janela é a própria prévia da grade.

## Montar

1. Escolha **Linhas** e **Colunas** com − e +. Diminuir sobre uma célula preenchida pede confirmação.
2. Clique numa célula e depois numa figura à direita. A seleção passa para a próxima célula vazia.
3. Com uma célula preenchida selecionada, **Título** troca o título da figura (vazio: o dela) e **Tirar da célula** a
   esvazia.
4. **Gerar** salva a grade e a abre numa aba.

À direita, **Figuras (por contêiner)** traz as figuras já geradas (com [miniatura](index.md#a-aba-graficos)) de todas
as pastas do projeto, abertas ou não. O grupo **Abertas** lista pelo nome os gráficos abertos que não têm miniatura:
Bandas com DOS, cópias do cluster, prévias de uma saída e pastas de fora do projeto. Uma célula de um gráfico aberto
usa os ajustes que a aba tem naquele momento; as outras, os do `.plot` da pasta.

Na aba **Gráficos**, selecione várias miniaturas e use **Montar grade**: abre uma grade nova com elas, na ordem da aba,
com ⌈√n⌉ colunas.

## Letras e grades salvas

- **Letras (a), (b)…** põe uma letra no canto de cada painel, em ordem de leitura. Vem ligada numa grade nova; uma
  grade salva antes desta opção abre com ela desligada.
- **Grades salvas** lista as grades do projeto (em `.lain/`); um clique abre uma, perguntando antes se há mudanças não
  salvas. **Salvar** pergunta antes de substituir outra de mesmo nome, e **Excluir** apaga a do campo **Nome**.

Na aba da grade, `cell_width`/`cell_height` definem o tamanho de cada célula, e ela exporta como qualquer gráfico
(PNG/SVG/PDF). Os gráficos individuais podem ser escondidos com **Workspace** no seletor da barra de cima.

Código: `core/calculations/grid/`, `core/plotting/grid.py`, `grid_draft.py`, `grid_figures.py`, `grid_session.py`,
`core/project/grid_store.py`, `ui/plot/grids_controller.py`, `ui/dialogs/grid_dialog.py`.
