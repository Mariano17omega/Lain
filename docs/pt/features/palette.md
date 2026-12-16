# Paleta de comandos

`Ctrl+K` (menu *Ajuda ▸ Paleta de comandos*) abre uma busca difusa (*fuzzy*) sobre **ações do menu** e **pastas** do
projeto. Digite parte do nome, setas para escolher, `Enter` executa/abre.

- As ações vêm da tabela única `ui/actions.py:ACTIONS` (id estável, menu, texto, atalho).
- As pastas vêm do índice `core/search/folder_index.py`, com busca de `core/search/fuzzy.py` (ignora acentos).
- Prefixos restringem a busca: `>` ações, `/` pastas, `@` abas abertas, `#` gráficos. Sem prefixo, até oito gráficos
  que casam (pelo nome ou pela pasta, com uma miniatura) vêm depois das ações; `Enter` abre um na aba da pasta dele,
  gerando-o se for preciso. Os que precisam de uma pasta que falta (thermo_pw) não aparecem.
- `F1` lista todos os atalhos.
