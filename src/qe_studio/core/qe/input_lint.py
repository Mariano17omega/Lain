"""Tolerant reader and write-only checker of QE inputs (spec 11 R1, R2).

``lint`` never raises and keeps tokenizing after an error, so a broken input still gives the viewer,
the extract strip and the diff something to work with. It checks how things are *written* (quotes,
``/``, ``=``, parentheses, logicals, numbers, namelist and card names), not what the parameters
mean: that is ``input_semantics.check_input`` (spec 104), which the viewer shows. An unknown
parameter name is advanced validation, left for later.

The line-level rules live in ``input_lexer``; this module adds the ones that need the whole file.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from ...i18n import _
from .input_lexer import (
    CARD_OPTIONS,
    KNOWN_CARDS,
    CardHeader,
    Entry,
    Kind,
    LexState,
    LintIssue,
    NamelistOpen,
    Severity,
    scan_line,
)
from .pw_input import PROGRAM_NAMELISTS, deduce_program

__all__ = ["Card", "Entry", "InputDoc", "LintIssue", "lint", "neighbour_issue"]

# What a namelist of a program Lain does not know (ph.x…) is compared with for a typo hint. Without
# pp.x's: ``&INPUTPH`` is one edit from ``&INPUTPP`` and would be told to be it (spec 29 R5.2).
_ALL_NAMELISTS = frozenset().union(
    *(known for program, known in PROGRAM_NAMELISTS.items() if program != "pp")
)
# The one card pw.x reads again without stopping with "two occurrences".
_REPEATABLE_CARDS = frozenset({"ADDITIONAL_K_POINTS"})
# Cards whose rows pw.x reads by counting the fields of the line (``QE:Modules/read_cards.f90``:
# ATOMIC_POSITIONS 442-491, ATOMIC_FORCES 602, OCCUPATIONS 1035, ATOMIC_VELOCITIES 1258). A ``#`` that is
# not in the first column starts no comment there: ``read_line`` skips only lines that start with it
# (``Modules/parser.f90:125``) and ``field_count`` stops only at ``!``, so it is a field (L-08). The
# other cards read their numbers from a list and ignore what follows.
_FIELD_COUNTED_CARDS = frozenset(
    {"ATOMIC_POSITIONS", "ATOMIC_FORCES", "OCCUPATIONS", "ATOMIC_VELOCITIES"}
)


@dataclass(frozen=True)
class Card:
    name: str  # uppercase
    option: str  # lowercase, no braces or parentheses; "" when absent
    line: int  # 1-based line of the card name
    lines: tuple[str, ...]  # body: comments and blank lines dropped


@dataclass
class InputDoc:
    program: str | None = None
    # Entries of the first occurrence of each namelist (pw.x ignores a repeated one), by lowercase name.
    namelists: dict[str, list[Entry]] = field(default_factory=dict)
    namelist_lines: dict[str, int] = field(default_factory=dict)  # line of each ``&name``
    cards: list[Card] = field(default_factory=list)
    issues: list[LintIssue] = field(default_factory=list)

    def get(self, namelist: str, key: str) -> Entry | None:
        """The entry of ``key``; the last one when it is repeated, as Fortran reads it."""
        for entry in reversed(self.namelists.get(namelist, ())):
            if entry.key == key.lower():
                return entry
        return None

    def card(self, name: str) -> Card | None:
        return next((card for card in self.cards if card.name == name), None)


def _distance(a: str, b: str) -> int:
    """Levenshtein distance (names here are a dozen characters, so the plain version will do)."""
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        row = [i]
        for j, cb in enumerate(b, 1):
            row.append(min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = row
    return previous[-1]


def _closest(name: str, candidates: Iterable[str]) -> str | None:
    """The candidate within 2 edits of ``name`` (1 for names of up to 3 letters, or nearly any
    short word would match ``dos`` and ``fcp``). An exact match is not a suggestion."""
    best, best_distance = None, 99
    for candidate in sorted(candidates):
        distance = _distance(name, candidate)
        limit = 1 if len(candidate) <= 3 else 2
        if 0 < distance <= limit and distance < best_distance:
            best, best_distance = candidate, distance
    return best


@dataclass
class _CardBuild:
    header: CardHeader
    line: int
    body: list[str] = field(default_factory=list)

    def build(self) -> Card:
        option = self.header.option.lower()
        return Card(self.header.name, option, self.line, tuple(self.body))


def _lint(text: str) -> InputDoc:
    doc = InputDoc()
    state = LexState()
    opened: list[tuple[str, NamelistOpen, int]] = []  # every ``&name``: lowercase, token, line
    unclosed: tuple[str, NamelistOpen, int] | None = None
    reading: str | None = None  # namelist whose entries are kept (None: a repeated one)
    building: _CardBuild | None = None
    headers: list[tuple[CardHeader, int]] = []

    def rule(line: int, start: int, end: int, message: str, severity: Severity = "error") -> None:
        doc.issues.append(LintIssue(line, start, end, severity, message))

    def unclosed_issue(item: tuple[str, NamelistOpen, int]) -> None:
        __, token, line = item
        name = token.name.upper()
        rule(line, token.start, token.end, _("&{name} não foi fechada com '/'").format(name=name))

    for number, raw in enumerate(text.split("\n"), 1):
        line = raw[:-1] if raw.endswith("\r") else raw
        scan = scan_line(line, state, number)
        doc.issues.extend(scan.issues)

        if scan.opens is not None or scan.card is not None:
            if unclosed is not None:  # the next namelist or a card ends it without a ``/``
                unclosed_issue(unclosed)
                unclosed = None
            if building is not None:
                doc.cards.append(building.build())
                building = None

        if scan.opens is not None:
            name = scan.opens.name.lower()
            item = (name, scan.opens, number)
            repeated = name in doc.namelists
            opened.append(item)
            if repeated:
                reading = None
                rule(
                    number,
                    scan.opens.start,
                    scan.opens.end,
                    _("&{upper} repetida: o pw.x lê só a primeira").format(upper=name.upper()),
                    "warning",
                )
            else:
                reading = name
                doc.namelists[name] = []
                doc.namelist_lines[name] = number
            unclosed = item
        if scan.entries and reading is not None:
            doc.namelists[reading].extend(scan.entries)
        if scan.closed:
            unclosed = None
            reading = None

        if scan.card is not None:
            building = _CardBuild(scan.card, number)
            headers.append((scan.card, number))
        elif building is not None:
            if scan.body is not None:
                building.body.append(scan.body)
            if building.header.name in _FIELD_COUNTED_CARDS:
                for token in scan.tokens:
                    if token.kind is Kind.COMMENT and token.start > 0 and line[token.start] == "#":
                        message = _(
                            "O QE só ignora '#' na coluna 1: em {card} ele conta como campo e o pw.x para; comente com '!'"
                        ).format(card=building.header.name)
                        rule(number, token.start, token.end, message)
        state = scan.state

    if unclosed is not None:
        unclosed_issue(unclosed)
    if building is not None:
        doc.cards.append(building.build())

    keys = {name: [entry.key for entry in entries] for name, entries in doc.namelists.items()}
    doc.program = deduce_program((name for name, __, __ in opened), keys)
    _check_names(doc, opened, headers, rule)
    doc.issues.sort(key=lambda issue: (issue.line, issue.col_start, issue.col_end))
    return doc


def _check_names(doc: InputDoc, opened, headers, rule) -> None:
    """Rules 8–10: unknown namelists and cards, invalid card options. They need the program, so
    they stay off for ph.x, pp.x, neb.x… (``program is None``), except for a namelist that is
    nearly a known one."""
    program = doc.program
    # pw2wannier90.x has pp.x's namelist: no table of its own, which would join ``_ALL_NAMELISTS``.
    table = "pp" if program == "pw2wannier90" else program
    known = PROGRAM_NAMELISTS[table] if table else frozenset()
    seen: set[str] = set()
    for name, token, line in opened:
        if name in seen or name in known:
            seen.add(name)
            continue
        seen.add(name)
        suggestion = _closest(name, known or _ALL_NAMELISTS)
        if program is None and suggestion is None:
            continue
        message = _("Namelist desconhecida &{upper}").format(upper=name.upper())
        if suggestion:
            message += _(" (quis dizer &{upper}?)").format(upper=suggestion.upper())
        rule(line, token.start, token.end, message)
    if program is None:
        return
    read_cards: set[str] = set()
    for header, line in headers:
        if not header.known:
            suggestion = _closest(header.name, KNOWN_CARDS)
            message = _("Card desconhecido {name}").format(name=header.name)
            if suggestion:
                message += _(" (quis dizer {suggestion}?)").format(suggestion=suggestion)
            rule(line, header.start, header.end, message)
            continue
        if header.joined:
            message = _("Falta um espaço entre {name} e a opção: o pw.x ignora o card").format(
                name=header.name
            )
            rule(line, header.start, header.end, message)
        if program == "pw" and header.name in read_cards - _REPEATABLE_CARDS:
            message = _("Card {name} repetido: o pw.x interrompe o cálculo").format(
                name=header.name
            )
            rule(line, header.start, header.end, message)
        read_cards.add(header.name)
        options = CARD_OPTIONS.get(header.name)
        if options and header.option and header.option.lower() not in options:
            message = _("Opção inválida para {name}: {option}").format(
                name=header.name, option=header.option
            )
            rule(line, header.option_start, header.option_end, message)


def lint(text: str) -> InputDoc:
    """Read ``text`` as a QE input. Never raises: whatever it cannot read is simply not there."""
    try:
        return _lint(text)
    except Exception:  # noqa: BLE001 - the viewer must open any file; tests call ``_lint`` bare
        return InputDoc()


def neighbour_issue(issues: list[LintIssue], line: int, forward: bool = True) -> LintIssue | None:
    """The next (or previous) issue on another line than ``line``, wrapping around the file.
    ``issues`` must be sorted, as ``lint`` leaves them."""
    if not issues:
        return None
    if forward:
        return next((i for i in issues if i.line > line), issues[0])
    return next((i for i in reversed(issues) if i.line < line), issues[-1])
