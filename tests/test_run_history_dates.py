"""The dates of the run history (spec 118 R2.4, R8.2): one format, no time zone."""

from datetime import datetime

import pytest

from qe_studio.core.remote.history.dates import (
    from_output,
    from_qstatus,
    last_terminated,
    noticed,
)


def test_the_queue_s_date():
    assert from_qstatus("10/15/2026 17:53:02") == "2026-10-15 17:53:02"
    assert from_qstatus("1/5/2026 7:03:09") == "2026-01-05 07:03:09"


def test_the_date_of_an_output_with_qe_s_spaces():
    assert from_output("19: 8:34", "25Nov2026") == "2026-11-25 19:08:34"
    assert from_output(" 9:10: 2", "3Jan2027") == "2027-01-03 09:10:02"


@pytest.mark.parametrize("text", ["", "15/10/2026", "13/45/2026 17:53:02", "10/15/2026 25:00:00"])
def test_what_is_not_a_date_of_the_queue_is_refused(text):
    with pytest.raises(ValueError):
        from_qstatus(text)


@pytest.mark.parametrize(
    ("clock", "day"), [("19:8", "25Nov2026"), ("19: 8:34", "25Foo2026"), ("1:2:3", "32Nov2026")]
)
def test_what_is_not_a_date_of_an_output_is_refused(clock, day):
    with pytest.raises(ValueError):
        from_output(clock, day)


def test_the_last_end_of_an_output_counts():
    text = (
        "     This run was terminated on:  19: 8:34  25Nov2026\n"
        "garbage\n"
        "     This run was terminated on:   9:10: 2  26Nov2026\n"
    )
    assert last_terminated(text) == "2026-11-26 09:10:02"
    assert last_terminated("JOB DONE.\n") is None


def test_a_noticed_date_is_the_computer_s():
    assert noticed(datetime(2026, 11, 29, 8, 5, 1)) == "2026-11-29 08:05:01"
