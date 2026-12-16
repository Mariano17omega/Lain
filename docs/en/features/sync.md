# Synchronization

*Cluster* menu: **Sincronizar pasta selecionada** (sync selected folder), **Sincronizar tudo** (sync all),
**Enviar ao cluster** (send), **Testar conexão** (test connection), **Modo cluster**
([cluster mode](../remote-mode.md)) and **Fila do cluster** (cluster queue).

- **Download (pull)**: in steps the window shows at the top (List, Preview, Transfer): `rsync` in *dry run*, a preview
  (new, updates, sizes, large files; nothing copied yet) and only then the copy, with a cancellable progress. A file
  that changed here and on the cluster is decided inside the window, file by file.
- **Upload (push)**: only adds files the cluster does not have; never overwrites or deletes; always with a preview.
- **Comparison**: `sync.checksum: true` compares content; `false`, date and size.
- **Exclusions**: `sync.exclude` (`tmp/`, `*.save/`, `*.wfc*`…) plus the fixed ones (`.lain/`, `tmp_remote/`, `trash/`
  and `Metadados/` at the root).
- A dot on the **Rsync** button shows cluster reachability (`status_poll_seconds`; the sentence and `user@host` in
  its tooltip). On the top bar, your jobs ("Executando: name · 2 na fila"). Click them, or *Cluster ▸ Fila do
  cluster*, to open the whole queue (green bar = running, amber = waiting; ✕ on your waiting jobs).

Details and diagrams: [Remote mode](../remote-mode.md). Code: `core/sync/`, `ui/cluster/`.
