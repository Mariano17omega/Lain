"""A terminal of the user's own logged in to the cluster (spec 116): "Abrir terminal aqui" and
"Abrir no cluster" of the cluster mode.

Qt-free; nothing here starts a process or reads the cluster. ``terminal_prefix`` turns
``cluster.terminal`` (or, empty, the first of ``CANDIDATES`` on the ``PATH``) into the local
program and the option that makes it run a command; ``shell_line`` and ``editor_line`` build what
the cluster runs, from the fixed ``cd``, ``exec "$SHELL" -l`` and ``cluster.editor_command`` of
``config.yaml``, with the folder and the name checked and quoted as every remote command
(``core/remote/actions.py``); ``terminal_argv`` puts it together with the terminal's ssh options
(``rsync.terminal_ssh_command``: no shared connection, so Lain's shutdown never ends the session)
and ``terminal_env`` gives the terminal an environment without Lain's password.

The options of ``gnome-terminal`` (``--``) and ``xfce4-terminal`` (``-x``) are the ones their
``--help`` documents; they were not tried on the development machine (KDE: ``konsole -e``, and
``x-terminal-emulator``, ``xterm -e``).
"""

from __future__ import annotations

import os
import shlex
import shutil
from pathlib import PurePosixPath
from typing import NamedTuple

from ...i18n import _
from ..config import AppConfig, ClusterConfig
from ..sync.askpass import SECRET_ENV
from ..sync.rsync import terminal_ssh_command
from .actions import checked_dir, checked_name

# The terminals tried when ``cluster.terminal`` is empty, in order, with the option after which
# every argument is the command to run.
CANDIDATES: tuple[tuple[str, str], ...] = (
    ("x-terminal-emulator", "-e"),
    ("konsole", "-e"),
    ("gnome-terminal", "--"),
    ("xfce4-terminal", "-x"),
    ("xterm", "-e"),
)
NONE_FOUND = _(
    'Nenhum terminal encontrado: defina cluster.terminal no config.yaml (por exemplo, "konsole -e").'
)
FAILED = _("A conexão com o cluster terminou com o código {code}. Tecle Enter para fechar.")
# Runs the ssh given as its arguments and, when it fails (a refused login or key, a lost
# connection), says so and waits for Enter: the window does not vanish with the error. The message
# comes as two arguments (before and after the code), never written into the script.
WRAPPER = (
    'b=$1; a=$2; shift 2; "$@"; c=$?; '
    'if [ "$c" -ne 0 ]; then printf \'%s%s%s\\n\' "$b" "$c" "$a"; read -r _; fi; exit "$c"'
)
WRAPPER_NAME = "lain-terminal"  # the ``$0`` of the wrapper
ASKPASS_ENV = ("SSH_ASKPASS", "SSH_ASKPASS_REQUIRE", SECRET_ENV)


class TerminalLocated(NamedTuple):
    argv: tuple[str, ...]  # the program and its option; empty: ``problem`` says why
    problem: str  # "" when ``argv`` is set


def terminal_prefix(configured: str) -> TerminalLocated:
    """The local terminal of ``cluster.terminal`` (empty: the first of ``CANDIDATES`` found), or why
    there is none. Never raises."""
    if not configured.strip():
        for program, option in CANDIDATES:
            if shutil.which(program):
                return TerminalLocated((program, option), "")
        return TerminalLocated((), NONE_FOUND)
    try:
        argv = tuple(shlex.split(configured))
    except ValueError:
        argv = (configured.strip(),)
    if not argv or not shutil.which(argv[0]):
        program = argv[0] if argv else configured
        return TerminalLocated((), _("Terminal não encontrado: {program}.").format(program=program))
    return TerminalLocated(argv, "")


def shell_line(config: AppConfig, remote_dir: str) -> str:
    """What the cluster runs for "Abrir terminal aqui": the user's login shell in ``remote_dir``.
    ``ValueError`` (``checked_dir``) for a folder that cannot enter a command."""
    return f'cd {checked_dir(config, remote_dir)} && exec "$SHELL" -l'


def editor_line(config: AppConfig, remote_file: str) -> str:
    """What the cluster runs for "Abrir no cluster": ``cluster.editor_command`` on the file, in its
    folder. ``ValueError`` (``checked_dir``, ``checked_name``) for a path that cannot enter one."""
    path = PurePosixPath(remote_file)
    folder = checked_dir(config, str(path.parent))
    name = shlex.quote(checked_name(path.name))
    return f"cd {folder} && {config.cluster.editor_command} {name}"


def wrapped(command: list[str]) -> list[str]:
    """``command`` run by ``WRAPPER``: it waits for Enter when ``command`` fails."""
    before, _code, after = FAILED.partition("{code}")
    return ["sh", "-c", WRAPPER, WRAPPER_NAME, before, after, *command]


def terminal_argv(config: AppConfig, prefix: tuple[str, ...], line: str) -> list[str]:
    """The local terminal (``prefix``, from ``terminal_prefix``) running the terminal's ssh to the
    cluster with ``line`` (``shell_line`` or ``editor_line``). No password in it."""
    cluster = config.cluster
    ssh = [*terminal_ssh_command(cluster, config.sync.ssh_binary), cluster.account, line]
    return [*prefix, *wrapped(ssh)]


def terminal_env(cluster: ClusterConfig, base: dict[str, str] | None = None) -> dict[str, str]:
    """The terminal's environment: this process's (or ``base``) without the askpass of Lain nor the
    password's variable (``cluster.password_env``): what runs in the terminal never sees it."""
    env = dict(os.environ if base is None else base)
    for name in (*ASKPASS_ENV, cluster.password_env):
        if name:
            env.pop(name, None)
    return env
