"""A local SSH server that can move items into the cluster's trash (spec 84) and answer the queue:
shared by the trash tests and the file push tests (spec 117). Never the cluster.

The server's ``qstatus`` prints what the test writes in ``queue.txt``; ``mkdir``, ``test`` and ``mv`` are
one Python script (``FS``) that acts only inside the served folder and whose ``mv`` refuses a target
that exists.
"""

import sys
from pathlib import Path

from ssh_server import LocalSSHServer, ServerKeys

FS = """\
import os, sys
from pathlib import Path

ROOT = Path({root!r}).resolve()


def inside(arg):
    path = (Path.cwd() / arg).resolve()
    if not path.is_relative_to(ROOT):
        sys.exit("fs: outside the served folder: " + arg)
    return path


op, args = sys.argv[1], sys.argv[2:]
if op == "mkdir" and args[:1] == ["-p"]:
    for arg in args[1:]:
        inside(arg).mkdir(parents=True, exist_ok=True)
elif op == "test" and args[:2] == ["!", "-e"] and len(args) == 3:
    sys.exit(1 if os.path.lexists(inside(args[2])) else 0)
elif op == "mv" and len(args) == 2:
    source, target = inside(args[0]), inside(args[1])
    if os.path.lexists(target):
        sys.exit("mv: target exists: " + args[1])
    source.rename(target)
else:
    sys.exit("fs: not supported: " + " ".join(sys.argv[1:]))
"""


def queue(running: str = "") -> str:
    """What ``qstatus`` prints: ``running`` lines, no job waiting."""
    return f"Running jobs:\n{running}\nWaiting jobs:\n"


def trash_server(keys: ServerKeys, tmp_path: Path, root: Path) -> tuple[LocalSSHServer, Path]:
    """``(server, queue_file)``: a server of ``root`` with ``qstatus`` (an empty queue at first),
    ``mkdir``, ``test`` and ``mv``. The caller closes it."""
    workdir = tmp_path / "ssh"
    workdir.mkdir()
    queue_file = tmp_path / "queue.txt"
    queue_file.write_text(queue())
    (tmp_path / "qstatus.py").write_text(
        f"import sys\nsys.stdout.write(open({str(queue_file)!r}).read())\n"
    )
    (tmp_path / "fs.py").write_text(FS.format(root=str(root)))
    fs = [sys.executable, str(tmp_path / "fs.py")]
    commands = {
        "qstatus": [sys.executable, str(tmp_path / "qstatus.py")],
        "mkdir": [*fs, "mkdir"],
        "test": [*fs, "test"],
        "mv": [*fs, "mv"],
    }
    return LocalSSHServer(root, keys, workdir, commands=commands), queue_file


def moves(server: LocalSSHServer) -> list[str]:
    """The commands with an ``mv`` the server ran."""
    return [command for command in server.commands() if " mv " in command]
