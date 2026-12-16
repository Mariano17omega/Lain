# Remote mode and cluster commands

Lain never runs its own code on the cluster: it builds **fixed command lines** and runs them over `ssh`/`rsync`, with
the same options and login. This page shows exactly what is executed.

## Overview

```mermaid
flowchart LR
    UI[UI: buttons and menus] --> CTRL[controllers<br/>ui/cluster/*]
    CTRL --> CORE[core/remote/* and core/sync/*]
    CORE --> SSH[ssh_command<br/>core/sync/rsync.py]
    SSH -->|ssh/rsync<br/>BatchMode, StrictHostKeyChecking=yes| CL[(Cluster)]
```

Every call goes through `core/sync/rsync.py:ssh_command` (ssh options) and runs in a **background thread**
(`core/tasks.py`). Commands that **change** the cluster run only after a confirmation dialog showing the exact
command.

## Command catalog

| Action | What runs | Code |
|---|---|---|
| Test connection | TCP probe (no login) | `core/sync/monitor.py` |
| List folder (cluster mode) | `rsync --list-only` | `core/remote/listing.py` |
| Job queue | `cluster.jobs_command` (e.g. `qstatus -a`) | `core/remote/cluster_jobs.py` |
| Download (pull) | `rsync` with **dry run** + preview + copy | `core/sync/planner.py`, `rsync.py` |
| Upload (push) | `rsync --ignore-existing` (new files only) | `core/sync/push*.py` |
| Remote plot | `rsync` of the folder into `tmp_remote/` | `core/remote/scratch.py`, `download.py` |
| Submit `.qsub` | `cd <folder> && chmod a+x <script> && qsub <script>` | `core/remote/submit.py` |
| Cancel running job | `touch <folder>/<prefix>.EXIT` (one per prefix) | `core/remote/job_cancel.py` |
| Cancel waiting job | `qdel <job-id>` | `core/remote/job_cancel.py` |
| Delete (move) | `cd <root> && mkdir -p … && test ! -e <target> && mv <item> <target>` | `core/remote/trash.py` |

The only programs that are not fixed words come from `config.yaml`: `jobs_command`, `submit_command`,
`delete_command`. Names read from the cluster (file, folder, prefix, job-id) enter **only as arguments**, after
`checked_name` (letters, digits, `.`, `_`, `+`, `-`) and `shlex.quote`.

## Synchronization (pull)

```mermaid
sequenceDiagram
    actor U as User
    participant UI as Sync dialog
    participant P as planner
    participant R as rsync/ssh
    U->>UI: Sync folder
    UI->>P: ask for a plan
    P->>R: rsync --dry-run (--checksum)
    R-->>P: list of differences
    P-->>UI: preview (new, updates, sizes)
    U->>UI: Download
    UI->>R: rsync --files-from (the plan only)
    Note over UI,R: update: asks file by file
    R-->>UI: progress, report
```

- Rule: file only on the cluster → downloaded; cluster copy newer or different content → you choose (overwrite this /
  all in the folder / keep local / cancel); local newer → kept.
- rsync runs with `LC_ALL=C.UTF-8`, `TZ=UTC` and `--no-h` (its output is parsed) and `--exclude` from `sync.exclude`.
- `.lain/`, `tmp_remote/` and (at the root) `trash/` and `Metadados/` are fixed exclusions.

## Upload (push)

Always with a preview. It only adds files the cluster does **not** have (`--ignore-existing`); it never overwrites or
deletes, never sends into `trash/`, and `push_exclude` (`plots/`, `*.plot`) stays out.

**Enviar ao cluster** of a file, or of several files of one folder (context menu of a file or of a grid selection),
sends only those files. A file the cluster has with a different size or date shows under "Substituir no cluster" in
the preview: after you accept it, the cluster's version is moved into `<remote_root>/trash/` (the same checks as
"Apagar…": refused while one of your jobs runs in that folder, and it needs `cluster.jobs_command`), and only then
does the local file go up, still with `--ignore-existing`. If the move is refused or fails, nothing is sent. The push
of a whole folder never replaces anything.

## Cluster mode

The **Cluster** button (or *Cluster ▸ Modo cluster*) swaps the tree and grid for the remote files (red background),
and the top bar shows **MODO CLUSTER · host** with **Sair do modo cluster** (or `Esc`, outside a text field).
Listings are kept in memory per session and refreshed in the background after 60 s. Context menu:

- **Baixar** (download) — the usual pull, with preview.
- **Plotar** (plot) — copies the folder (less `sync.exclude`) into the local `tmp_remote/` and plots from there; each
  new plot overwrites the copy **without asking** (only there). The preview shows only for a file over 100 MB.
- **Submeter…** (submit) — see below.
- **Cancelar simulação…** (cancel) — see below.
- **Apagar…** (delete) — moves to the trash, does not delete.
- **Abrir terminal aqui** (open terminal here) — one item: a terminal on this computer, logged in to the cluster with
  `ssh`, in the folder (of a file: the folder that holds it). You type the password or the key's passphrase there.
- **Abrir no cluster** (open on the cluster) — one file: the same terminal, with the file open in `nano`
  (`cluster.editor_command`), to fix it on the cluster itself. The terminal closes with the editor.

The terminal is `cluster.terminal` (empty: the first found of `x-terminal-emulator`, `konsole`, `gnome-terminal`,
`xfce4-terminal`, `xterm`). It never uses Lain's shared connection, so it stays open after Lain closes; a failed login
waits for Enter before the window closes. Linux only for now.

### Submit

```mermaid
sequenceDiagram
    actor U as User
    participant L as Lain
    participant C as Cluster
    U->>L: Submit… (.qsub)
    L->>C: rsync --list-only (folder)
    L->>C: jobs_command (fresh queue)
    alt a job of yours runs in this folder (<name>.o<id>) or a Lain-submitted job is still queued
        L-->>U: notice, nothing is sent
    else free
        L-->>U: dialog with the exact commands
        U->>L: Submit
        L->>C: queue + listing again
        L->>C: cd folder && chmod a+x script && qsub script
        C-->>L: "Your job <id> …"
        L->>L: writes submitted_jobs.log
    end
```

If a job of yours with the same `#$ -N` is already running or waiting anywhere, a dialog asks first ("Voltar" /
*Back* is the default). `submitted_jobs.log` (in the data folder) remembers Lain-submitted jobs still in the queue.

When the connection drops or times out before `qsub` answers, Lain looks for the new job in the queue. If it cannot
tell, a warning says that the job **may have been submitted**: check the queue before submitting again.

### Cancel

Never by guessing: a **fresh queue** right before acting decides.

```mermaid
stateDiagram-v2
    [*] --> Query: fresh queue
    Query --> Running: job with <name>.o<id> in the folder
    Query --> Waiting: job queued, not started
    Running --> Exit: touch prefix.EXIT (one per prefix of the SCF/relax/vc-relax inputs; folder menu or "Stop" button of the queue popup)
    Waiting --> Qdel: qdel id ("Cancel" button of the queue popup)
    Exit --> [*]: pw.x stops at its next check
    Qdel --> [*]
```

A **running** job is stopped only by creating `<prefix>.EXIT` (the cluster administrator's rule); `qdel` applies only
to a **waiting** job, by ID. In a script from "Criar cálculo", which
[checks every step](create-calc/index.md#check-step), the job ends after the stopped pw.x and the e-mail reports the
failure. In an older or hand-written script, the next commands still run (nscf, bands.x, projwfc.x…).

In the queue popup (the jobs indicator on the top bar), a job of yours that Lain submitted is known to the
[history](#history): clicking its name opens its folder in the current mode, as in the "History" panel, and, when it
is **running**, the row's **Stop** button leads to the folder's own "Cancelar simulação…" (fresh queue, `<name>.o<id>` in
the folder, dialog with the folder and the command). When the folder no longer holds the job (moved, renamed),
nothing is created and a notice says why. A job Lain did not submit has no known folder: stop it from its folder's
menu in cluster mode. A job of yours **waiting** has the **Cancel** button (`qdel`). The popup's
footer says when the queue was read and how often it is read again (`cluster.jobs_poll_seconds`), and **History**
opens the [history panel](#history).

### Delete (trash)

`<root>/project/PDOS` becomes `trash/project/PDOS_2026-10-30_14-02-11/`. Blocked when a job of yours runs in the
folder (or below), or a Lain-submitted job is still queued; no sync starts until the `mv` ends. Lain **never** really
deletes: empty `trash/` from a terminal on the cluster.

### History

Every job Lain submits becomes a row of the history (`<local_root>/Metadados/historico.sqlite`), followed on every
answer of the queue: waiting, running, done, failed or undefined. With a cluster configured, the sidebar's
**History** button shows the list in the left panel, the newest submission first (also **Cluster › Run history**);
clicking it again hides the panel, and "Back to the tree" returns to the explorer.

- **Click a row**: opens the simulation's folder **in the current mode**: the local folder in local mode, the cluster's
  in cluster mode. When it was deleted, the nearest parent opens and a notice says so. A folder outside the
  selected project does not open: select that project or "All".
- **Remove from history**: deletes the record only; no file, local or on the cluster, is touched.
- **Refresh status**: decides the row's state again (the queue and, once the job left it, the folder's outputs on the
  cluster). Useful when the state came out wrong, the results changed or the simulation was rerun by hand. Needs
  `cluster.jobs_command`.
- **Details…**: every stored field of the row, with "Copy".
- **Clear history** (header button): after asking, deletes the finished runs; the ones queued or running stay.

The chips above the list (**All**, **Running**, **Queued**, **Done**, **Failed** and, only when there is one,
**Undefined**) count the runs in each state and filter the list; the chosen one is remembered. A failure shows, in
red, the stored reason (for example "CRASH file") and, when the local copy of the log that judged it exists, the
**Open** link opens that file in the viewer (also from the row's menu). Nothing is downloaded from the cluster for
it.

A new submission from the same folder is always a new row: fixing the error and running again does not change the
"Failed" of the earlier attempt.

## Security summary

- An unknown host key is always refused (`StrictHostKeyChecking=yes` forced).
- Password only via `SSH_ASKPASS`; never in argv or log.
- Push never overwrites; pull goes through a dry run and a preview.
- The cluster is production: **no test** in the project reaches it (tests use a local `paramiko` SSH server).
