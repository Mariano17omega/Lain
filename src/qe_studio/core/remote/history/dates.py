"""The dates of the run history (spec 118 R2.4): ``YYYY-MM-DD HH:MM:SS``, with no time zone.

The queue writes ``10/15/2026 17:53:02`` and QE's outputs end with ``This run was terminated on:
19: 8:34  25Nov2026``, both by the cluster's clock; a date Lain "noticed" is the computer's own. None
is converted (spec 118, decision 2). Pure.
"""

from __future__ import annotations

import re
from datetime import datetime

FORMAT = "%Y-%m-%d %H:%M:%S"
# The last line of pw.x, bands.x, projwfc.x… (as ``core/qe/summary/scan.py`` reads it)
TERMINATED = re.compile(r"terminated on:\s+(\d+:\s*\d+:\s*\d+)\s+(\d{1,2}[A-Za-z]{3}\d{4})")
_QSTATUS = re.compile(r"^\s*(\d{1,2})/(\d{1,2})/(\d{4})\s+(\d{1,2}):(\d{2}):(\d{2})\s*$")
_CLOCK = re.compile(r"^\s*(\d+):\s*(\d+):\s*(\d+)\s*$")
_DAY = re.compile(r"^\s*(\d{1,2})([A-Za-z]{3})(\d{4})\s*$")
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def _text(year: int, month: int, day: int, hour: int, minute: int, second: int) -> str:
    parts = (year, month, day, hour, minute, second)
    try:
        return datetime(*parts).strftime(FORMAT)
    except ValueError as exc:  # 13/45/2026, 25:00:00…
        raise ValueError(f"not a date: {parts}") from exc


def from_qstatus(text: str) -> str:
    """``10/15/2026 17:53:02`` (the queue's ``MM/DD/YYYY``) → ``2026-10-15 17:53:02``."""
    match = _QSTATUS.match(text)
    if match is None:
        raise ValueError(f"not a date of the queue: {text!r}")
    month, day, year, hour, minute, second = map(int, match.groups())
    return _text(year, month, day, hour, minute, second)


def from_output(clock: str, day: str) -> str:
    """``19: 8:34`` and ``25Nov2026`` (QE's spaces and English month) → ``2026-11-25 19:08:34``."""
    time_match, day_match = _CLOCK.match(clock), _DAY.match(day)
    if time_match is None or day_match is None:
        raise ValueError(f"not a date of an output: {clock!r} {day!r}")
    month = day_match[2].lower()
    if month not in _MONTHS:
        raise ValueError(f"not a month: {day_match[2]!r}")
    hour, minute, second = map(int, time_match.groups())
    return _text(
        int(day_match[3]), _MONTHS.index(month) + 1, int(day_match[1]), hour, minute, second
    )


def last_terminated(text: str) -> str | None:
    """The date of the last "This run was terminated on" line of ``text``; None without one."""
    found = None
    for match in TERMINATED.finditer(text):
        try:
            found = from_output(match[1], match[2])
        except ValueError:
            continue
    return found


def noticed(now: datetime) -> str:
    """The computer's ``now``, in the history's format."""
    return now.strftime(FORMAT)


def latest(ended: str | None, started: str | None, submitted: str) -> str:
    """The date a row shows (spec 119 R1.3): its end, else its start, else its submission."""
    return ended or started or submitted


def short(text: str) -> str:
    """``2026-11-29 09:05:00`` → ``29/11 09:05``; a text that is not a date, as it is."""
    try:
        return datetime.strptime(text, FORMAT).strftime("%d/%m %H:%M")
    except ValueError:
        return text
