# Sincronização

Menu *Cluster*: **Sincronizar pasta selecionada**, **Sincronizar tudo**, **Enviar ao cluster**, **Testar conexão** e
**Modo cluster** ([modo cluster](../remote-mode.md)), e **Fila do cluster**.

- **Baixar (pull)**: em etapas, que a janela mostra no alto (Listar, Prévia, Transferir): `rsync` em *dry run*, prévia
  (novos, atualizações, tamanhos, arquivos grandes; nada foi copiado ainda) e só então a cópia, com progresso
  cancelável. Um arquivo que mudou aqui e no cluster é decidido na própria janela, arquivo a arquivo.
- **Enviar (push)**: só adiciona arquivos que o cluster não tem; nunca sobrescreve ou apaga; sempre com prévia.
- **Comparação**: `sync.checksum: true` compara conteúdo; `false`, data e tamanho.
- **Exclusões**: `sync.exclude` (`tmp/`, `*.save/`, `*.wfc*`…) mais as fixas (`.lain/`, `tmp_remote/`, `trash/` e
  `Metadados/` na raiz).
- Um ponto no botão **Rsync** mostra o alcance do cluster (`status_poll_seconds`; a frase e `usuario@host` no
  tooltip). Na barra de cima, seus jobs ("Executando: nome · 2 na fila"). Clique neles, ou em *Cluster ▸ Fila do
  cluster*, para abrir a fila inteira (barras verde = rodando, âmbar = esperando; botão ✕ nos seus jobs em espera).

Detalhes e diagramas: [Modo remoto](../remote-mode.md). Código: `core/sync/`, `ui/cluster/`.
