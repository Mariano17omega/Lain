"""The run history (spec 118): every job Lain submits, in ``<local_root>/Metadados/historico.sqlite``.

- ``store``: the SQLite table (``HistoryStore``, ``Run``) and its tokens.
- ``dates``: the dates of the queue, of QE's outputs and of the computer, in one format.
- ``lifecycle``: what an answer of the queue changes in the active rows (pure).
- ``evaluate``: the state of a job that left the queue, read in its folder on the cluster.
- ``update``: the three ways in: the submission, an answer of the queue, "Atualizar status".
- ``folders``: the local folder of a row, or the nearest one still there (spec 119).

Qt-free; ``evaluate``, ``update`` and ``folders.local_target`` block (ssh, rsync, SQLite, the
disk): workers only.
"""
