"""Spec 147 R5: the script of the convergence test runs in bash and makes its inputs.

As in ``test_qsub_steps.py``, the script is the one "Criar cálculo" writes, with the cluster's paths
swapped for stand-ins in ``tmp_path``: a fake pw.x, an ``mpiexec`` that reads its standard input as
Hydra's does, a ``sendMail`` and a ``sleep`` that only write their calls down. Nothing here reaches the
cluster.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from qe_studio.core.calc_create.scf_info import ScfInfo
from qe_studio.core.calc_create.series import EcutSeries
from qe_studio.core.calc_create.types import by_id
from qe_studio.core.calc_create.types.convergence_fields import KMESHES, KPOINTS, VARY
from qe_studio.core.calc_create.writer import create_folder
from qe_studio.core.viewer.qsub_lint import lint_script
from test_qsub_steps import CRASHED, HOSTS, INTEL, MPI, NOT_CONVERGED, QE_BIN, SENDMAIL, STOPPED

from calc_helpers import AL_SCF, JOBS, al, from_text

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="runs the script in bash")

TYPE = by_id("convergence")
AL_TEXT = AL_SCF.read_text()
BASE = "scf_al.in"
# The user's own tests: the cutoffs of 40 to 130 Ry with ecutrho = 8 x ecutwfc, and six meshes.
PAIRS = [
    *[("40", "320"), ("50", "400"), ("60", "480"), ("70", "560"), ("80", "640")],
    *[("90", "720"), ("100", "800"), ("110", "880"), ("120", "960"), ("130", "1040")],
]
MESHES = ["2 1 1 0 0 0", "3 2 1 0 0 0", "4 2 1 0 0 0", "5 3 2 0 0 0", "6 4 3 0 0 0", "8 5 2 0 0 0"]
# It takes ``<prefix>.EXIT`` as pw.x does, prints ``fakes/<input>`` or an energy that tells the runs
# apart (how many ran before), in the line of ``QE:PW/src/electrons.f90``.
PW = r"""#!/bin/bash
while [ $# -gt 0 ]; do
    if [ "$1" = "-i" ]; then input=$2; fi
    shift
done
echo "pw.x $input" >> calls.txt
mkdir -p tmp && echo "$input" >> tmp/al.save
name=$(basename "$input")
if [ -f "fakes/$name" ]; then cat "fakes/$name"; exit 0; fi
printf '     total energy              =     -99.00000000 Ry\n'
printf '!    total energy              =     -%d.25000000 Ry\n' "$(grep -c pw.x calls.txt)"
printf '\n   JOB DONE.\n'
"""
MPIEXEC = '#!/bin/bash\ncat > /dev/null\nexec "$@"\n'
STUBS = 'sendMail() { echo "$*" >> mails.txt; }\nsleep() { echo "sleep $1" >> calls.txt; }\n'


@dataclass(frozen=True)
class Run:
    status: int
    log: str
    folder: Path

    def lines(self, name: str) -> list[str]:
        path = self.folder / name
        return path.read_text().splitlines() if path.exists() else []

    @property
    def ran(self) -> list[str]:
        return [line.split()[1] for line in self.lines("calls.txt") if line.startswith("pw.x")]

    @property
    def mails(self) -> list[str]:
        return self.lines("mails.txt")

    def made(self) -> dict[str, str]:
        with_ends = {p.name: p.read_bytes().decode() for p in (self.folder / "inputs").iterdir()}
        return dict(sorted(with_ends.items()))


def folder_of(tmp_path: Path, scf: ScfInfo, values: dict) -> Path:
    """The folder "Criar cálculo" makes, its script changed to run here."""
    plan = TYPE.plan(scf, values, JOBS, "avancado")
    assert plan.ok, plan.errors
    folder = create_folder(tmp_path, TYPE, "Al", plan).folder
    programs = tmp_path / "bin"
    programs.mkdir(exist_ok=True)
    for name, text in (("pw.x", PW), ("mpiexec", MPIEXEC)):
        (programs / name).write_text(text)
        (programs / name).chmod(0o755)
    (tmp_path / "stubs.sh").write_text(STUBS)
    (tmp_path / "hosts").write_text(HOSTS)
    script = folder / "convergence.qsub"
    text = script.read_text()
    for line in (MPI, SENDMAIL, *INTEL):
        assert text.count(line) == 1, line
    text = text.replace(QE_BIN, f"{programs}/").replace(MPI, f'MPICOMMAND="{programs}/mpiexec"')
    text = text.replace(SENDMAIL, f'source "{tmp_path / "stubs.sh"}"')
    for line in INTEL:
        text = text.replace(line, ":")
    assert not [line for line in text.split("\n") if "/opt/" in line and not line.startswith("#")]
    script.write_text(text)
    return folder


def submit(folder: Path, fakes: dict[str, str] | None = None, locale: str = "C") -> Run:
    """Run the script in ``folder``; ``fakes``: an input of the series → what its pw.x prints."""
    for name in ("calls.txt", "mails.txt"):
        (folder / name).unlink(missing_ok=True)
    shutil.rmtree(folder / "fakes", ignore_errors=True)
    (folder / "fakes").mkdir()
    for name, text in (fakes or {}).items():
        (folder / "fakes" / name).write_text(text)
    env = {
        "PATH": os.environ["PATH"],
        "PE_HOSTFILE": str(folder.parent / "hosts"),
        "LC_ALL": locale,
    }
    result = subprocess.run(
        ["bash", "convergence.qsub"],
        cwd=folder,
        env=env,
        input="a line\n" * 50,  # what an ``mpiexec`` in a ``while read`` loop would eat
        capture_output=True,
        text=True,
        timeout=50,
    )
    return Run(result.returncode, result.stdout + result.stderr, folder)


def cutoffs(start=40, stop=130, step=10, factor=8.0) -> dict:
    return dict(ecut_start=start, ecut_stop=stop, ecut_step=step, ecut_factor=factor)


def meshes(*lines: str) -> dict:
    return {VARY: KPOINTS, KMESHES: "\n".join(lines)}


def edit(folder: Path, name: str, old: str, new: str) -> None:
    path = folder / name
    text = path.read_bytes().decode()
    assert text.count(old) == 1, old
    path.write_bytes(text.replace(old, new).encode())


# -- a job that goes well --------------------------------------------------------------------------
def test_the_ten_cutoffs_of_the_users_example(tmp_path):
    folder = folder_of(tmp_path, al(), cutoffs())
    base = (folder / BASE).read_text()
    run = submit(folder)
    assert run.status == 0 and run.log == HOSTS  # only the machines: the history reads it as done
    assert run.mails == ["Running ...", "Job done 0"]
    assert run.ran == [f"inputs/ecutwfc{ecut}.in" for ecut, _rho in PAIRS]
    assert run.made() == {
        f"ecutwfc{ecut}.in": base.replace("ecutwfc = 40,", f"ecutwfc = {ecut},").replace(
            "ecutrho = 320,", f"ecutrho = {rho},"
        )
        for ecut, rho in sorted(PAIRS, key=lambda pair: f"ecutwfc{pair[0]}.in")
    }
    assert (folder / BASE).read_text() == base == run.made()["ecutwfc40.in"]
    table = [f"{ecut}\t-{n}.25000000" for n, (ecut, _rho) in enumerate(PAIRS, 1)]
    assert run.lines("total_energy_vs_ecutwfc.txt") == table
    outputs = sorted(path.name for path in (folder / "outputs").iterdir())
    assert outputs == sorted(f"ecutwfc{ecut}.out" for ecut, _rho in PAIRS)
    assert list((folder / "tmp").iterdir()) == []  # emptied once every run passed


def test_the_six_meshes_of_the_users_example(tmp_path):
    folder = folder_of(tmp_path, al(), meshes(*MESHES))
    base = (folder / BASE).read_text()
    run = submit(folder)
    assert run.status == 0 and run.log == HOSTS and run.mails[-1] == "Job done 0"
    labels = [mesh.replace(" ", "_") for mesh in MESHES]
    assert run.ran == [f"inputs/kpt{label}.in" for label in labels]
    for mesh, label in zip(MESHES, labels, strict=True):
        assert run.made()[f"kpt{label}.in"] == base.replace("2 1 1 0 0 0", mesh)
        assert (folder / "outputs" / f"kpt{label}.out").is_file()
    table = [f"{label}\t-{n}.25000000" for n, label in enumerate(labels, 1)]
    assert run.lines("total_energy_vs_kpoints.txt") == table


def test_a_random_pause_comes_before_every_pw_x(tmp_path):
    for values in (cutoffs(40, 60), meshes(*MESHES[:3])):
        calls = submit(folder_of(tmp_path, al(), values)).lines("calls.txt")
        assert [call.split()[0] for call in calls] == ["sleep", "pw.x"] * 3
        assert all(0 <= int(call.split()[1]) <= 9 for call in calls[::2])


@pytest.mark.parametrize(
    "numbers", [(40, 125, 10, 8), (40, 45, 2.5, 4.5), (40, 41, 0.1, 4.5), (45, 65, 10, 320 / 45)]
)
@pytest.mark.parametrize("locale", ["C", "pt_BR.UTF-8"])
def test_the_script_computes_what_the_window_shows(tmp_path, numbers, locale):
    folder = folder_of(tmp_path, al(), cutoffs(*numbers))
    run = submit(folder, locale=locale)
    start, stop, step, factor = numbers
    series = EcutSeries(start, stop, step, float(f"{factor:.10g}"))
    pairs = [series.pair(index) for index in range(series.count)]
    assert run.ran == [f"inputs/ecutwfc{ecut}.in" for ecut, _rho in pairs]
    for ecut, rho in pairs:
        text = run.made()[f"ecutwfc{ecut}.in"]
        assert f"ecutwfc = {ecut}," in text and f"ecutrho = {rho}," in text


NO_RHO = AL_TEXT.replace("    ecutrho = 143,\n", "")
ONE_LINE = NO_RHO.replace("ecutwfc = 100,", "ECUTWFC=1.0D2,ecutrho = 143, ! ecutwfc = 1, Ry")
TWICE = NO_RHO.replace("ecutwfc = 100,", "ecutwfc = 100, ecutwfc = 90\n  ecutrho = +143")
GAMMA = AL_TEXT.split("K_POINTS")[0] + "K_POINTS gamma\n"
COMMENTED = AL_TEXT.replace("10 10 10 0 0 0", "\n! the mesh\n  10 10  10 0 0 0 ! dense\n")


@pytest.mark.parametrize(
    "text",
    [AL_TEXT, NO_RHO, ONE_LINE, TWICE, GAMMA, COMMENTED, AL_TEXT.replace("\n", "\r\n")],
    ids=["plain", "no-ecutrho", "one-line", "twice", "gamma", "commented", "crlf"],
)
def test_an_input_differs_from_the_base_only_in_the_series(tmp_path, text):
    """Word by word, so the rest of a line that holds two keys is compared too."""
    for values, words in ((cutoffs(40, 50, 10), 2), (meshes("1 2 3", "4 5 6 1 1 1"), 6)):
        folder = folder_of(tmp_path, from_text(text), values)
        base = (folder / BASE).read_bytes().decode()
        run = submit(folder)
        assert run.status == 0, run.log
        first, second = sorted(run.made().values(), key=lambda made: made != base)
        assert first == base
        assert second.count("\n") == base.count("\n") and second.count("\r") == base.count("\r")

        def split(made: str) -> list[str]:
            return made.replace("=", " = ").replace(",", " , ").split()

        changed = [(a, b) for a, b in zip(split(base), split(second), strict=True) if a != b]
        if words == 2:
            assert sorted(changed) == [("320", "400"), ("40", "50")]
        else:
            assert changed == [("1", "4"), ("2", "5"), ("3", "6"), *[("0", "1")] * 3]


# -- a job that stops ------------------------------------------------------------------------------
@pytest.mark.parametrize("output", [NOT_CONVERGED, STOPPED, CRASHED], ids=["scf", "exit", "crash"])
def test_the_third_scf_that_fails_stops_the_series(tmp_path, output):
    """``STOPPED`` is "Cancelar" in the middle of the series: the others do not run."""
    run = submit(folder_of(tmp_path, al(), cutoffs()), {"ecutwfc60.in": output})
    assert len(run.ran) == 3 and run.status == 1
    assert run.lines("total_energy_vs_ecutwfc.txt") == ["40\t-1.25000000", "50\t-2.25000000"]
    assert run.mails == ["Running ...", "Job failed: outputs/ecutwfc60.out 1"]
    assert run.log == HOSTS + "Job failed: outputs/ecutwfc60.out (status 1)\n"
    assert (run.folder / "outputs" / "ecutwfc60.out").read_text() == output
    assert (run.folder / "tmp" / "al.save").is_file()


@pytest.mark.parametrize(
    "new",
    ["", "! ecutwfc = 40", "ecutwfc = 40, ecutwfc = 50", "ecutwfc = 2*40", "ecutwfc =\n40,"],
    ids=["gone", "comment", "twice", "repeat", "next-line"],
)
def test_a_base_whose_cutoff_is_not_found_stops_before_pw_x(tmp_path, new):
    folder = folder_of(tmp_path, al(), cutoffs())
    edit(folder, BASE, "ecutwfc = 40,", new)
    run = submit(folder)
    assert run.lines("calls.txt") == [] and run.status == 1  # no pause either
    assert len(run.mails) == 2 and run.mails[1].startswith("Job failed: inputs/ecutwfc40.in")
    assert run.log.startswith(HOSTS + "Job failed: inputs/ecutwfc40.in")


@pytest.mark.parametrize(
    "old, new",
    [
        ("K_POINTS automatic", "K_POINTS gamma"),
        ("2 1 1 0 0 0", "2 1 1"),
        ("K_POINTS automatic\n2 1 1 0 0 0", ""),
    ],
)
def test_a_base_whose_mesh_is_not_found_stops_before_pw_x(tmp_path, old, new):
    folder = folder_of(tmp_path, al(), meshes(*MESHES))
    edit(folder, BASE, old, new)
    run = submit(folder)
    assert run.lines("calls.txt") == [] and run.status == 1
    assert run.mails[1].startswith("Job failed: inputs/kpt2_1_1_0_0_0.in")


@pytest.mark.parametrize(
    "old, new",
    [
        ("ECUT_STEP=10", "ECUT_STEP=0"),
        ("ECUT_STEP=10", "ECUT_STEP=-10"),
        ("ECUT_STEP=10", "ECUT_STEP="),
        ("ECUT_STEP=10", "ECUT_STEP=2,5"),  # awk alone would read 2
        ("ECUT_START=40", "ECUT_START=140"),
        ("ECUT_START=40", "ECUT_START=abc"),
        ("ECUTRHO_FACTOR=8", "ECUTRHO_FACTOR=1"),
    ],
)
def test_wrong_cutoffs_at_the_top_stop_before_the_first_run(tmp_path, old, new):
    folder = folder_of(tmp_path, al(), cutoffs())
    edit(folder, "convergence.qsub", f"{old}\n", f"{new}\n")
    run = submit(folder)
    assert run.lines("calls.txt") == [] and run.status == 1
    assert run.mails[1].startswith("Job failed: invalid ECUT_START")


@pytest.mark.parametrize("new", ["8 5", "8 5 2 0 0 2", "0 5 2", "8 5 x", "8,5,2", ""])
def test_a_wrong_last_mesh_at_the_top_stops_before_the_first_run(tmp_path, new):
    folder = folder_of(tmp_path, al(), meshes(*MESHES))
    edit(folder, "convergence.qsub", '"8 5 2 0 0 0"', f'"{new}"')
    run = submit(folder)
    assert run.lines("calls.txt") == [] and run.status == 1
    assert run.mails[1] == "Job failed: invalid mesh in KMESHES 1"


def test_a_run_without_an_energy_is_a_failure(tmp_path):
    run = submit(folder_of(tmp_path, al(), cutoffs()), {"ecutwfc50.in": "\n   JOB DONE.\n"})
    assert len(run.ran) == 2 and run.mails[1].startswith("Job failed: outputs/ecutwfc50.out: no")
    assert run.lines("total_energy_vs_ecutwfc.txt") == ["40\t-1.25000000"]


# -- submitting again ------------------------------------------------------------------------------
def test_other_values_at_the_top_keep_the_files_of_the_first_run(tmp_path):
    folder = folder_of(tmp_path, al(), cutoffs(40, 60))
    submit(folder)
    edit(folder, "convergence.qsub", "ECUT_START=40\n", "ECUT_START=60\n")
    edit(folder, "convergence.qsub", "ECUT_STOP=60\n", "ECUT_STOP=70 # one more\n")
    again = submit(folder)
    assert again.ran == ["inputs/ecutwfc60.in", "inputs/ecutwfc70.in"]
    assert list(again.made()) == [f"ecutwfc{ecut}.in" for ecut in (40, 50, 60, 70)]
    table = ["60\t-1.25000000", "70\t-2.25000000"]
    assert again.lines("total_energy_vs_ecutwfc.txt") == table


def outputs_of(folder: Path) -> list[str]:
    return sorted(path.name for path in (folder / "outputs").iterdir())


def test_another_factor_moves_the_earlier_series_aside(tmp_path):
    """Two ecutrho in one folder would be drawn as one curve."""
    folder = folder_of(tmp_path, al(), cutoffs(40, 60))
    submit(folder)
    table = (folder / "total_energy_vs_ecutwfc.txt").read_text()
    edit(folder, "convergence.qsub", "ECUTRHO_FACTOR=8\n", "ECUTRHO_FACTOR=4\n")
    edit(folder, "convergence.qsub", "ECUT_STOP=60\n", "ECUT_STOP=50\n")
    second = submit(folder)
    assert second.status == 0, second.log
    first = folder / "previous_series_1"
    assert outputs_of(first) == [f"ecutwfc{ecut}.out" for ecut in (40, 50, 60)]
    assert "ecutrho = 320," in (first / "inputs" / "ecutwfc40.in").read_text()
    assert (first / "total_energy_vs_ecutwfc.txt").read_text() == table
    assert outputs_of(folder) == ["ecutwfc40.out", "ecutwfc50.out"]
    assert list(second.made()) == ["ecutwfc40.in", "ecutwfc50.in"]

    edit(folder, "convergence.qsub", "ECUTRHO_FACTOR=4\n", "ECUTRHO_FACTOR=10\n")
    assert submit(folder).status == 0
    assert outputs_of(folder / "previous_series_2") == ["ecutwfc40.out", "ecutwfc50.out"]
    assert outputs_of(first) == [f"ecutwfc{ecut}.out" for ecut in (40, 50, 60)]


def test_the_same_factor_written_another_way_keeps_one_series(tmp_path):
    folder = folder_of(tmp_path, al(), cutoffs(40, 50))
    submit(folder)
    edit(folder, "convergence.qsub", "ECUTRHO_FACTOR=8\n", "ECUTRHO_FACTOR=8.0\n")
    edit(folder, "convergence.qsub", "ECUT_STOP=50\n", "ECUT_STOP=60\n")
    assert submit(folder).status == 0
    assert not (folder / "previous_series_1").exists() and len(outputs_of(folder)) == 3


@pytest.mark.parametrize("values", [cutoffs(40, 50), meshes(*MESHES[:2])], ids=["ecut", "kpoints"])
def test_another_base_input_moves_the_earlier_series_aside(tmp_path, values):
    folder = folder_of(tmp_path, al(), values)
    submit(folder)
    before = outputs_of(folder)
    edit(folder, BASE, "prefix='al',", "prefix='al', verbosity='high',")
    again = submit(folder)
    assert again.status == 0, again.log
    assert outputs_of(folder / "previous_series_1") == before == outputs_of(folder)


def test_other_meshes_with_the_same_base_join_the_series(tmp_path):
    folder = folder_of(tmp_path, al(), meshes(*MESHES[:2]))
    submit(folder)
    edit(folder, "convergence.qsub", '"3 2 1 0 0 0"', '"4 2 1 0 0 0"')
    assert submit(folder).status == 0
    assert not (folder / "previous_series_1").exists() and len(outputs_of(folder)) == 3


def test_a_missing_base_input_moves_nothing(tmp_path):
    folder = folder_of(tmp_path, al(), cutoffs(40, 50))
    submit(folder)
    before = outputs_of(folder)
    (folder / BASE).unlink()
    again = submit(folder)
    assert again.status == 1 and again.ran == []
    assert not (folder / "previous_series_1").exists() and outputs_of(folder) == before


def test_three_numbers_are_a_mesh_at_the_top_too(tmp_path):
    folder = folder_of(tmp_path, al(), meshes(*MESHES[:2]))
    edit(folder, "convergence.qsub", '"3 2 1 0 0 0"', '"03 2 1"')
    run = submit(folder)
    assert run.ran == ["inputs/kpt2_1_1_0_0_0.in", "inputs/kpt3_2_1_0_0_0.in"]


def test_the_scripts_pass_the_write_checks():
    for values in (cutoffs(), meshes(*MESHES)):
        assert lint_script(TYPE.plan(al(), values, JOBS).files[0].text) == []
