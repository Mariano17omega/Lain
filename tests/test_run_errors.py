"""Spec 50 R2: the run error of a folder (a CRASH file, a job stdout log with content). Only the
latest run counts: the highest job number."""

import os

import pytest

from qe_studio.core.files.file_kinds import is_job_log
from qe_studio.core.files.job_log import stdout_job_id
from qe_studio.core.files.run_errors import SAME_RUN_SECONDS, RunError, run_error
from qe_studio.core.sniff import SniffCache

from conftest import FIXTURES

HOST = "ther02 32 physica.q@ther02 UNDEFINED\n"


def put(folder, name, text=""):
    (folder / name).write_text(text)


def test_a_clean_folder_has_no_error(tmp_path):
    put(tmp_path, "scf.in", "&control\n/")
    put(tmp_path, "scf.out", "JOB DONE.")
    assert run_error(tmp_path) is None


@pytest.mark.parametrize("text", ["", "forrtl: severe\n"])
def test_a_crash_file_counts_whatever_its_size(tmp_path, text):
    put(tmp_path, "CRASH", text)
    assert run_error(tmp_path) == RunError("crash", "CRASH")


def test_an_empty_job_log_is_no_error_one_with_content_is(tmp_path):
    put(tmp_path, "job.o123")
    assert run_error(tmp_path) is None
    put(tmp_path, "job.o123", "x")
    assert run_error(tmp_path) == RunError("job_log", "job.o123")


def test_the_stderr_log_does_not_count(tmp_path):
    put(tmp_path, "job.e123", "mpirun: warning")
    assert run_error(tmp_path) is None


def test_a_job_array_log_counts(tmp_path):
    put(tmp_path, "job.o123.1", "boom")
    assert run_error(tmp_path) == RunError("job_log", "job.o123.1")


def test_crash_wins_over_a_job_log(tmp_path):
    put(tmp_path, "job.o1", "boom")
    put(tmp_path, "CRASH")
    assert run_error(tmp_path) == RunError("crash", "CRASH")


def test_of_several_logs_the_highest_job_number_decides(tmp_path):
    put(tmp_path, "job.o9", "a")
    put(tmp_path, "job.o10", "b")  # before job.o9 by name, after it by number
    assert run_error(tmp_path) == RunError("job_log", "job.o10")


@pytest.mark.parametrize("latest", ["", HOST])
def test_a_later_run_that_went_well_clears_an_earlier_error(tmp_path, latest):
    put(tmp_path, "job.o9", "Segmentation fault\n")
    put(tmp_path, "job.o10", latest)
    assert run_error(tmp_path, SniffCache().sniff) is None


def test_the_latest_job_decides_whatever_its_name(tmp_path):
    put(tmp_path, "scf.o100", "Segmentation fault\n")
    put(tmp_path, "bands.o105")
    assert run_error(tmp_path) is None
    put(tmp_path, "scf.o106", "Segmentation fault\n")
    assert run_error(tmp_path) == RunError("job_log", "scf.o106")


def test_every_task_of_the_latest_array_job_counts(tmp_path):
    put(tmp_path, "job.o122.1", "an older run")
    put(tmp_path, "job.o123.1")
    put(tmp_path, "job.o123.2", "boom")
    put(tmp_path, "job.o123.3", "boom")
    assert run_error(tmp_path) == RunError("job_log", "job.o123.2")


def test_a_directory_or_a_broken_link_is_not_the_latest_log(tmp_path):
    put(tmp_path, "job.o5", "boom")
    (tmp_path / "job.o6").mkdir()
    (tmp_path / "job.o7").symlink_to(tmp_path / "nowhere")
    assert run_error(tmp_path) == RunError("job_log", "job.o5")


def dated(folder, name, mtime, text=""):
    put(folder, name, text)
    os.utime(folder / name, (mtime, mtime))


START = 1_700_000_000


def test_a_crash_file_older_than_the_latest_log_was_left_by_an_earlier_run(tmp_path):
    dated(tmp_path, "CRASH", START - SAME_RUN_SECONDS - 1)
    dated(tmp_path, "job.o2", START)
    assert run_error(tmp_path) is None
    dated(tmp_path, "job.o2", START, "boom")  # the log of the latest run still counts
    assert run_error(tmp_path) == RunError("job_log", "job.o2")


@pytest.mark.parametrize("delay", [-SAME_RUN_SECONDS, 0, 3600])
def test_a_crash_file_of_the_latest_run_counts(tmp_path, delay):
    dated(tmp_path, "job.o1", START - 86_400)
    dated(tmp_path, "job.o2", START)
    dated(tmp_path, "CRASH", START + delay)
    assert run_error(tmp_path) == RunError("crash", "CRASH")


def test_only_the_folder_itself_is_read(tmp_path):
    inner = tmp_path / "inner"
    inner.mkdir()
    put(inner, "CRASH")
    put(inner, "job.o1", "boom")
    assert run_error(tmp_path) is None


def test_a_directory_is_not_a_crash_file_nor_a_log(tmp_path):
    (tmp_path / "CRASH").mkdir()
    (tmp_path / "job.o9").mkdir()
    assert run_error(tmp_path) is None


def test_a_missing_folder_or_a_file_is_no_error(tmp_path):
    assert run_error(tmp_path / "nao_existe") is None
    put(tmp_path, "file.txt", "x")
    assert run_error(tmp_path / "file.txt") is None


def test_a_log_holding_a_finished_qe_output_is_no_error(tmp_path):
    """A job without ``> scf.out`` prints pw.x into its log: finished, its grid row reads OK."""
    text = (FIXTURES / "al_bands" / "al.scf.out").read_text(encoding="utf-8")
    put(tmp_path, "job.o1", text)
    assert run_error(tmp_path, SniffCache().sniff) is None
    assert run_error(tmp_path) == RunError("job_log", "job.o1")  # no sniff: any content counts


def test_a_log_holding_a_truncated_qe_output_or_plain_text_is_an_error(tmp_path):
    text = (FIXTURES / "al_bands" / "al.scf.out").read_text(encoding="utf-8")
    put(tmp_path, "job.o1", text[: text.index("JOB DONE")])  # killed at the walltime
    assert run_error(tmp_path, SniffCache().sniff) == RunError("job_log", "job.o1")
    put(tmp_path, "job.o2", "Segmentation fault\n")
    assert run_error(tmp_path, SniffCache().sniff) == RunError("job_log", "job.o2")


def test_a_log_that_only_lists_the_machines_of_the_job_is_no_error(tmp_path):
    """Spec 85: the new scripts ``cat "$PE_HOSTFILE"`` into the log of a job that went well."""
    put(tmp_path, "run.qsub", "#!/bin/bash\n#$ -N job\n#$ -pe physica 32\n")
    put(tmp_path, "job.o1", HOST)
    assert run_error(tmp_path, SniffCache().sniff) is None
    assert run_error(tmp_path) == RunError("job_log", "job.o1")  # no sniff: any content counts


def test_a_log_with_other_than_the_machines_of_the_job_is_an_error(tmp_path):
    put(tmp_path, "run.qsub", "#!/bin/bash\n#$ -N job\n#$ -pe physica 64\n")
    put(tmp_path, "job.o1", HOST)  # one machine, 64 cores take two
    assert run_error(tmp_path, SniffCache().sniff) == RunError("job_log", "job.o1")
    put(tmp_path, "job.o1", HOST * 2)
    assert run_error(tmp_path, SniffCache().sniff) is None
    put(tmp_path, "job.o1", HOST * 2 + "Segmentation fault\n")
    assert run_error(tmp_path, SniffCache().sniff) == RunError("job_log", "job.o1")


def test_crash_wins_over_a_clean_log(tmp_path):
    put(tmp_path, "job.o1", HOST)
    put(tmp_path, "CRASH")
    assert run_error(tmp_path, SniffCache().sniff) == RunError("crash", "CRASH")


def test_a_clean_log_does_not_hide_a_later_one_with_an_error(tmp_path):
    put(tmp_path, "job.o1", HOST)
    put(tmp_path, "job.o2", "Segmentation fault\n")
    assert run_error(tmp_path, SniffCache().sniff) == RunError("job_log", "job.o2")


def test_a_broken_link_named_like_a_log_is_skipped(tmp_path):
    (tmp_path / "job.o5").symlink_to(tmp_path / "nowhere")
    put(tmp_path, "job.o6", "boom")
    assert run_error(tmp_path) == RunError("job_log", "job.o6")


def test_the_tooltip_names_the_file(tmp_path):
    assert RunError("crash", "CRASH").tooltip == "Erro de simulação: arquivo CRASH"
    assert RunError("job_log", "job.o7").tooltip == (
        "Erro de simulação: job.o7 não corresponde às máquinas do job"
    )


@pytest.mark.parametrize(
    ("name", "stdout"),
    [
        ("job.o123", True),
        ("JOB.O123", True),
        ("job.o123.4", True),
        ("job.o123-4", True),
        ("job.e123", False),
        ("job.out", False),
        ("o123", False),
        ("job.o", False),
    ],
)
def test_job_stdout_is_the_o_half_of_the_job_log(name, stdout):
    assert stdout_job_id(name) == (123 if stdout else None)


def test_the_stderr_half_stays_a_job_log_for_the_file_panels(tmp_path):
    assert is_job_log(tmp_path / "job.e123") and stdout_job_id("job.e123") is None
