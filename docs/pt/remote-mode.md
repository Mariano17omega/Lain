# Modo remoto e comandos no cluster

O Lain nunca roda código dele no cluster: ele monta **linhas de comando fixas** e as executa por `ssh`/`rsync`, com
as mesmas opções e o mesmo login. Esta página mostra exatamente o que é executado.

## Visão geral

```mermaid
flowchart LR
    UI[UI: botões e menus] --> CTRL[controllers<br/>ui/cluster/*]
    CTRL --> CORE[core/remote/* e core/sync/*]
    CORE --> SSH[ssh_command<br/>core/sync/rsync.py]
    SSH -->|ssh/rsync<br/>BatchMode, StrictHostKeyChecking=yes| CL[(Cluster)]
```

Toda chamada passa por `core/sync/rsync.py:ssh_command` (opções do ssh) e roda em **thread de fundo**
(`core/tasks.py`). Comandos que **alteram** o cluster só rodam depois de um diálogo de confirmação que mostra o
comando exato.

## Catálogo de comandos

| Ação | O que roda | Código |
|---|---|---|
| Testar conexão | sonda TCP (sem login) | `core/sync/monitor.py` |
| Listar pasta (modo cluster) | `rsync --list-only` | `core/remote/listing.py` |
| Fila de jobs | `cluster.jobs_command` (ex.: `qstatus -a`) | `core/remote/cluster_jobs.py` |
| Baixar (pull) | `rsync` com **dry run** + prévia + cópia | `core/sync/planner.py`, `rsync.py` |
| Enviar (push) | `rsync --ignore-existing` (só arquivos novos) | `core/sync/push*.py` |
| Plotar remoto | `rsync` da pasta para `tmp_remote/` | `core/remote/scratch.py`, `download.py` |
| Submeter `.qsub` | `cd <pasta> && chmod a+x <script> && qsub <script>` | `core/remote/submit.py` |
| Cancelar job rodando | `touch <pasta>/<prefix>.EXIT` (um por prefix) | `core/remote/job_cancel.py` |
| Cancelar job em espera | `qdel <job-id>` | `core/remote/job_cancel.py` |
| Apagar (mover) | `cd <root> && mkdir -p … && test ! -e <alvo> && mv <item> <alvo>` | `core/remote/trash.py` |

Os únicos programas que não são palavras fixas vêm do `config.yaml`: `jobs_command`, `submit_command`,
`delete_command`. Nomes lidos do cluster (arquivo, pasta, prefix, job-id) entram **só como argumento**, depois de
`checked_name` (letras, dígitos, `.`, `_`, `+`, `-`) e `shlex.quote`.

## Sincronização (pull)

```mermaid
sequenceDiagram
    actor U as Usuário
    participant UI as Sync dialog
    participant P as planner
    participant R as rsync/ssh
    U->>UI: Sincronizar pasta
    UI->>P: pede plano
    P->>R: rsync --dry-run (--checksum)
    R-->>P: lista de diferenças
    P-->>UI: prévia (novos, atualizações, tamanhos)
    U->>UI: Baixar
    UI->>R: rsync --files-from (somente o plano)
    Note over UI,R: atualização: pergunta arquivo a arquivo
    R-->>UI: progresso, relatório
```

- Regra: arquivo só no cluster → baixa; cópia do cluster mais nova ou conteúdo diferente → você escolhe
  (sobrescrever este / todos da pasta / manter local / cancelar); local mais novo → mantido.
- rsync roda com `LC_ALL=C.UTF-8`, `TZ=UTC` e `--no-h` (a saída é analisada) e `--exclude` de `sync.exclude`.
- `.lain/`, `tmp_remote/` e (na raiz) `trash/` e `Metadados/` são exclusões fixas.

## Envio (push)

Sempre com prévia. Só adiciona arquivos que o cluster **não tem** (`--ignore-existing`); nunca sobrescreve nem apaga,
nunca envia para `trash/`, e `push_exclude` (`plots/`, `*.plot`) fica de fora.

**Enviar ao cluster** de um arquivo, ou de vários arquivos de uma pasta (menu de contexto de um arquivo ou de uma
seleção da grade), envia só esses arquivos. Um arquivo que o cluster tem com tamanho ou data diferente aparece em
"Substituir no cluster" na prévia: depois que você aceita, a versão do cluster vai para `<remote_root>/trash/` (as
mesmas verificações do "Apagar…": recusado com um job seu rodando na pasta, e precisa de `cluster.jobs_command`) e só
então o arquivo local sobe, ainda com `--ignore-existing`. Se a mudança para a lixeira for recusada ou falhar, nada é
enviado. O envio de uma pasta inteira nunca substitui nada.

## Modo cluster

O botão **Cluster** (ou *Cluster ▸ Modo cluster*) troca árvore e grade pelos arquivos remotos (fundo vermelho), e a
barra de cima mostra **MODO CLUSTER · host** com **Sair do modo cluster** (ou `Esc`, fora de um campo de texto).
Listagens ficam em memória por sessão e são refeitas em segundo plano após 60 s. Menu de contexto:

- **Baixar** — o pull comum, com prévia.
- **Plotar** — copia a pasta (menos `sync.exclude`) para `tmp_remote/` local e plota de lá; cada plot novo sobrescreve
  a cópia **sem perguntar** (só ali). Prévia só se algum arquivo passa de 100 MB.
- **Submeter…** — veja abaixo.
- **Cancelar simulação…** — veja abaixo.
- **Apagar…** — move para a lixeira, não apaga.
- **Abrir terminal aqui** — um item: um terminal neste computador, já no cluster pelo `ssh`, na pasta (de um arquivo:
  a pasta que o contém). A senha ou a frase da chave se digita lá.
- **Abrir no cluster** — um arquivo: o mesmo terminal, com o arquivo aberto no `nano` (`cluster.editor_command`), para
  corrigi-lo no próprio cluster. O terminal fecha junto com o editor.

O terminal é o de `cluster.terminal` (vazio: o primeiro encontrado de `x-terminal-emulator`, `konsole`,
`gnome-terminal`, `xfce4-terminal`, `xterm`). Ele nunca usa a conexão compartilhada do Lain, então continua aberto
depois que o Lain fecha; um login recusado espera um Enter antes de fechar a janela. Por enquanto, só no Linux.

### Submeter

```mermaid
sequenceDiagram
    actor U as Usuário
    participant L as Lain
    participant C as Cluster
    U->>L: Submeter… (.qsub)
    L->>C: rsync --list-only (pasta)
    L->>C: jobs_command (fila fresca)
    alt há job seu rodando nesta pasta (<nome>.o<id>) ou job do log do Lain ainda na fila
        L-->>U: aviso, nada é enviado
    else livre
        L-->>U: diálogo com os comandos exatos
        U->>L: Submeter
        L->>C: fila + listagem de novo
        L->>C: cd pasta && chmod a+x script && qsub script
        C-->>L: "Your job <id> …"
        L->>L: grava submitted_jobs.log
    end
```

Se um job seu com o mesmo `#$ -N` já roda ou espera em qualquer lugar, um diálogo pergunta antes ("Voltar" é o padrão).
O `submitted_jobs.log` (na pasta de dados) lembra jobs enviados pelo Lain ainda na fila.

Quando a conexão cai ou o tempo se esgota antes da resposta do `qsub`, o Lain procura o job novo na fila. Se não der
para saber, um aviso diz que o job **pode ter sido submetido**: confira a fila antes de submeter de novo.

### Cancelar

Nunca por palpite: uma **fila fresca** logo antes de agir decide.

```mermaid
stateDiagram-v2
    [*] --> Consulta: fila fresca
    Consulta --> Rodando: job com <nome>.o<id> na pasta
    Consulta --> Esperando: job na fila, ainda não iniciou
    Rodando --> Exit: touch prefix.EXIT (um por prefix dos inputs SCF/relax/vc-relax; menu da pasta ou botão "Parar" do popup da fila)
    Esperando --> Qdel: qdel id (botão "Cancelar" do popup da fila)
    Exit --> [*]: pw.x para no próximo check
    Qdel --> [*]
```

Job **rodando** só é parado criando `<prefix>.EXIT` (regra do administrador do cluster); `qdel` só vale para job
**em espera**, pelo ID. Num script do "Criar cálculo", que [confere cada passo](create-calc/index.md#check-step), o job
termina depois do pw.x parado e o e-mail avisa a falha. Num script antigo ou escrito à mão, os próximos comandos ainda rodam (nscf, bands.x, projwfc.x…).

No popup da fila (o indicador de jobs da barra superior), um job seu que o Lain submeteu é conhecido pelo
[histórico](#historico): clicar no nome abre a pasta dele no modo atual, como no painel "Histórico", e, se ele está
**rodando**, o botão **Parar** da linha leva ao mesmo "Cancelar simulação…" da pasta (fila fresca, `<nome>.o<id>` na pasta,
diálogo com a pasta e o comando). Se a pasta não tem mais o job (movida, renomeada), nada é criado e um aviso diz
por quê. Um job que o Lain não submeteu não tem pasta conhecida: pare-o pelo menu da pasta no modo cluster. Um job
seu **na fila** tem o botão **Cancelar** (`qdel`). O rodapé do popup diz quando a fila foi lida e de quanto em quanto
tempo ela é lida de novo (`cluster.jobs_poll_seconds`), e **Histórico** abre o [painel do histórico](#historico).

### Apagar (lixeira)

`<root>/projeto/PDOS` vira `trash/projeto/PDOS_2026-10-30_14-02-11/`. Bloqueado se há job seu rodando na pasta (ou
abaixo), ou job enviado pelo Lain ainda na fila; nenhum sync começa até o fim do `mv`. O Lain **nunca** apaga de
verdade: esvazie `trash/` num terminal do cluster.

### Histórico

Cada job que o Lain submete vira uma linha do histórico (`<local_root>/Metadados/historico.sqlite`), acompanhada a
cada resposta da fila: esperando, executando, concluída, com falha ou indefinida. Com o cluster configurado, o botão
**Histórico** da barra lateral mostra a lista no painel esquerdo, da submissão mais nova para a mais velha (também em
**Cluster › Histórico de execuções**); clicar de novo esconde o painel, e "Voltar à árvore" volta ao explorador.

- **Clique numa linha** — abre a pasta da simulação **no modo atual**: no modo local, a pasta local; no modo cluster, a
  do cluster. Se ela foi apagada, abre a pasta pai mais próxima e um aviso diz isso. Uma pasta fora do projeto
  selecionado não abre: selecione o projeto ou "Todos".
- **Remover do histórico** — apaga só o registro; nenhum arquivo, local ou no cluster, é tocado.
- **Atualizar status** — decide de novo o estado da linha (a fila e, fora dela, as saídas da pasta no cluster). Útil
  quando o estado saiu errado, os resultados mudaram ou a simulação foi rodada de novo à mão. Precisa de
  `cluster.jobs_command`.
- **Detalhes…** — todos os campos guardados da linha, com "Copiar".
- **Limpar histórico** (botão no cabeçalho) — apaga, depois de perguntar, as execuções terminadas; as que estão na fila
  ou rodando continuam.

Os chips acima da lista (**Todos**, **Executando**, **Na fila**, **Concluídas**, **Falhas** e, só quando há
alguma, **Indefinido**) mostram quantas execuções há em cada estado e filtram a lista; o escolhido é lembrado. Uma
falha mostra, em vermelho, o motivo guardado (por exemplo "arquivo CRASH") e, quando a cópia local do log que a
avaliou existe, o link **Abrir** abre esse arquivo no visualizador (também pelo menu da linha). Nada é baixado do
cluster para isso.

Uma nova submissão da mesma pasta é sempre uma linha nova: corrigir e rodar de novo não muda a "Falha" da tentativa
anterior.

## Segurança em resumo

- Chave de host desconhecida é sempre recusada (`StrictHostKeyChecking=yes` forçado).
- Senha só por `SSH_ASKPASS`; nunca em argv ou log.
- Push não sobrescreve; pull passa por dry run e prévia.
- O cluster é produção: **nenhum teste** do projeto o alcança (testes usam um servidor SSH local de `paramiko`).
