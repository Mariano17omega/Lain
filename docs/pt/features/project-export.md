# Exportar um projeto

**Ferramentas › Exportar projeto…** reúne os gráficos de um [projeto](projects.md) num documento LaTeX e num PDF, com
capítulos e seções que seguem as pastas.

1. Escolha o projeto e marque as pastas, as figuras e as notas. A coluna **Estado** é a da
   [aba Gráficos](../plots/index.md#a-aba-graficos). As figuras geradas e as desatualizadas começam marcadas; uma figura
   ainda não gerada também pode ser marcada.
2. Em **Salvar em**, escolha uma pasta fora das simulações. O Lain lembra dela na próxima vez.
3. **Exportar** desenha uma figura por vez e cria o PDF. **Cancelar** para tudo e não deixa nada no destino.

Dentro da pasta escolhida aparece uma com o nome do projeto:

```text
ilita/
├── Imagens/      # uma imagem PDF por figura, e as imagens das notas
├── main.tex      # o documento, para editar
└── ilita.pdf
```

Se ela já existe, o Lain pergunta: **Substituir** troca o `main.tex`, as imagens e o PDF e mantém os outros arquivos;
**Criar ilita_2** deixa a antiga como está. Nas pastas das simulações nada é escrito.

## O que sai no documento

Uma pasta do primeiro nível é um capítulo, as de dentro são seções, e assim por diante, em ordem natural. Só aparecem as
pastas com algo marcado. Em cada uma vêm a nota e depois as figuras, cada uma desenhada com os dados atuais e os ajustes
salvos (ou os da aba aberta). A legenda traz o nome da figura, a fórmula química e a pasta.

| Opção | O que inclui |
|---|---|
| **Incluir notas** | o arquivo `notes.md` de cada pasta |
| **Incluir descrições** | o que a figura mostra, o que se espera ver e como interpretar |
| **Incluir métodos e equações** | de onde vêm os dados, as contas feitas e as equações numeradas, com as referências no fim |

Descrição e método começam marcados só na primeira figura de cada tipo, e as colunas **Descrição** e **Método** mudam isso
figura por figura. Os textos são prontos, iguais para todo cálculo, e não citam valores: confira se valem para o seu caso.
O método segue o que foi desenhado. A correção de superfície, a direção escolhida ou a camada 2D, por exemplo, só aparecem
se a figura as usou. Uma equação que serve a várias figuras sai uma vez, e as outras apontam para ela.

## Notas (`notes.md`)

Escreva um arquivo chamado `notes.md`, em Markdown, em qualquer pasta do projeto: no máximo um por pasta, e sempre opcional.
O Lain só lê esse arquivo. Uma pasta que só tem a nota também entra no documento.

- Cada linha da nota continua sendo uma linha.
- Títulos, negrito, itálico, listas, tabelas, código e links funcionam. Os títulos da nota não entram no sumário.
- Fórmulas em LaTeX vão entre `$…$`, ou entre `$$…$$` numa linha própria.
- `![legenda](foto.png)` inclui uma imagem PNG, JPG ou PDF que esteja dentro do projeto.

Uma fórmula com erro ou com um comando que não é de matemática sai como texto, e o aviso final diz em qual nota. O mesmo
vale para uma imagem que não foi encontrada. HTML sai como texto.

## O PDF precisa do LaTeX

O Lain procura o `pdflatex` no `PATH` e na pasta padrão do TinyTeX ou do TeX Live
([como instalar](../installation.md#latex-opcional)). Sem ele, a janela avisa antes, e só o `main.tex` e as imagens são
criados.

Se o LaTeX parar num erro, a janela mostra o erro e a linha, e o registro completo fica em `main.log`. Uma figura que não
pôde ser desenhada fica de fora, e a lista final diz o motivo.

!!! note "Editar e compilar de novo"
    A pasta é independente: pode ser copiada ou enviada ao Overleaf. Para compilar depois de editar, rode `pdflatex main.tex`
    duas ou três vezes, até o sumário e as referências ficarem certos.
