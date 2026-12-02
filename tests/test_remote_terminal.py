"""A terminal of the user's own on the cluster (spec 116 R1, R2): the ssh options, the command the
cluster runs, the local terminal, the environment and the wrapper. No network, no terminal window."""

import stat
import subprocess
import sys

import pytest

from qe_studio.core.config import parse_config
from qe_studio.core.remote.terminal import (
    CANDIDATES,
    FAILED,
    NONE_FOUND,
    editor_line,
    shell_line,
    terminal_argv,
    terminal_env,
    terminal_prefix,
    wrapped,
)
from qe_studio.core.sync import mux
from qe_studio.core.sync.askpass import SECRET_ENV
from qe_studio.core.sync.rsync import ssh_command, terminal_ssh_command

ROOT = "/home/u/runs"


def config(root: str = ROOT, **cluster):
    settings = {"host": "hpc.example", "user": "u", **cluster}
    return parse_config({"paths": {"remote_root": root}, "cluster": settings})


def options(argv: list[str]) -> list[str]:
    return [argv[i + 1] for i, word in enumerate(argv) if word == "-o"]


# -- R1: the ssh options ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "cluster",
    [
        {"multiplex": True},
        {"multiplex": True, "auth": "password"},
        {"multiplex": True, "key_path": "/home/u/.ssh/id_lain"},
    ],
)
def test_the_terminal_ssh_has_no_batch_mode_nor_shared_connection(cluster):
    settings = config(**cluster).cluster
    argv = terminal_ssh_command(settings, "ssh")
    opts = options(argv)
    assert argv[0] == "ssh" and "-t" in argv
    assert argv[argv.index("-p") + 1] == "22"
    assert "StrictHostKeyChecking=yes" in opts
    assert "ControlMaster=no" in opts and "ControlPath=none" in opts
    assert {"ConnectTimeout=10", "ServerAliveInterval=15", "ServerAliveCountMax=3"} <= set(opts)
    assert "BatchMode=yes" not in opts
    assert not any(o.startswith(("NumberOfPasswordPrompts", "ControlPersist")) for o in opts)
    assert str(mux.control_dir()) not in " ".join(argv)
    assert ("-i" in argv) == ("key_path" in cluster)
    assert ("IdentitiesOnly=yes" in opts) == ("key_path" in cluster)
    # The ssh of Lain's own commands is the one of always.
    assert "BatchMode=yes" in options(ssh_command(config().cluster, "ssh"))


# -- R2: what the cluster runs ---------------------------------------------------------------------
@pytest.mark.parametrize(
    ("root", "folder", "word"),
    [
        (ROOT, f"{ROOT}/ilita/Bands", f"{ROOT}/ilita/Bands"),
        ("~/runs", "~/runs/ilita", "~/runs/ilita"),  # the ~ left to the shell
        ("/home/u/my runs", "/home/u/my runs/ilita", "'/home/u/my runs'/ilita"),
    ],
)
def test_the_shell_line_enters_the_folder(root, folder, word):
    assert shell_line(config(root), folder) == f'cd {word} && exec "$SHELL" -l'


def test_the_shell_line_refuses_what_cannot_enter_a_command():
    with pytest.raises(ValueError, match="Nome não suportado"):
        shell_line(config(), f"{ROOT}/a b")
    with pytest.raises(ValueError, match="não está em paths.remote_root"):
        shell_line(config(), "/tmp/elsewhere")


@pytest.mark.parametrize(
    ("root", "file", "line"),
    [
        (ROOT, f"{ROOT}/ilita/scf.in", f"cd {ROOT}/ilita && nano scf.in"),
        ("~/runs", "~/runs/scf.in", "cd ~/runs && nano scf.in"),
        ("/home/u/my runs", "/home/u/my runs/x/a.qsub", "cd '/home/u/my runs'/x && nano a.qsub"),
    ],
)
def test_the_editor_line_opens_the_file(root, file, line):
    assert editor_line(config(root), file) == line
    assert editor_line(config(root, editor_command=" vim "), file) == line.replace("nano", "vim")


def test_the_editor_line_refuses_a_name_with_a_space():
    with pytest.raises(ValueError, match="Nome não suportado"):
        editor_line(config(), f"{ROOT}/ilita/my scf.in")


# -- R2: the local terminal ------------------------------------------------------------------------
def fake_programs(folder, *names: str) -> None:
    for name in names:
        program = folder / name
        program.write_text("#!/bin/sh\n", encoding="utf-8")
        program.chmod(program.stat().st_mode | stat.S_IXUSR)


@pytest.mark.skipif(sys.platform == "win32", reason="executables on the PATH, as on Linux")
def test_the_terminal_is_found_on_the_path(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert terminal_prefix("") == ((), NONE_FOUND)
    assert terminal_prefix("konsole -e").problem == "Terminal não encontrado: konsole."
    fake_programs(tmp_path, "xterm", "gnome-terminal", "meu-term")
    assert terminal_prefix("") == (("gnome-terminal", "--"), "")  # the first of the list found
    assert terminal_prefix("  ") == (("gnome-terminal", "--"), "")
    assert terminal_prefix("meu-term --run") == (("meu-term", "--run"), "")
    assert terminal_prefix("'meu-term") == ((), "Terminal não encontrado: 'meu-term.")
    assert [program for program, _option in CANDIDATES][:2] == ["x-terminal-emulator", "konsole"]


def test_the_terminal_argv_has_the_account_and_the_line_last():
    settings = config()
    line = shell_line(settings, f"{ROOT}/ilita")
    argv = terminal_argv(settings, ("konsole", "-e"), line)
    assert argv[:4] == ["konsole", "-e", "sh", "-c"]
    assert argv[-2:] == ["u@hpc.example", line]
    assert "ControlPath=none" in argv
    assert not any("ASKPASS" in word or "PASSWORD" in word for word in argv)


def test_the_terminal_env_drops_the_password():
    settings = config(auth="password", password_env="MINHA_SENHA").cluster
    base = {
        "HOME": "/home/u",
        "QE_STUDIO_SSH_PASSWORD": "segredo",
        "MINHA_SENHA": "segredo",
        "SSH_ASKPASS": "/x/askpass.sh",
        "SSH_ASKPASS_REQUIRE": "force",
        SECRET_ENV: "segredo",
    }
    assert terminal_env(settings, base) == {"HOME": "/home/u", "QE_STUDIO_SSH_PASSWORD": "segredo"}
    default = config(auth="password").cluster  # password_env: QE_STUDIO_SSH_PASSWORD
    assert terminal_env(default, base) == {"HOME": "/home/u", "MINHA_SENHA": "segredo"}


@pytest.mark.skipif(sys.platform == "win32", reason="a POSIX sh")
def test_the_wrapper_waits_only_after_a_failure():
    before, _code, after = FAILED.partition("{code}")
    ok = subprocess.run(wrapped(["true"]), input="\n", capture_output=True, text=True, timeout=10)
    assert ok.returncode == 0 and ok.stdout == ""
    failed = subprocess.run(
        wrapped(["sh", "-c", "exit 255"]), input="\n", capture_output=True, text=True, timeout=10
    )
    assert failed.returncode == 255
    assert failed.stdout == f"{before}255{after}\n"
    # A message with shell characters is printed as it is: it is an argument, not script.
    argv = wrapped(["false"])
    argv[4], argv[5] = "%s $(id) '", " %d"
    odd = subprocess.run(argv, input="\n", capture_output=True, text=True, timeout=10)
    assert odd.stdout == "%s $(id) '1 %d\n"
