"""Plain text as LaTeX (spec 146): a folder's name, a figure's name or a line of the user's notes may
hold any character, and the document still compiles with plain ``pdflatex``.

Letters stay as they are typed, so ``main.tex`` reads well: the preamble declares the characters of
the document that LaTeX does not know (``declarations``), as symbols when there is one and as their
code (``[U+4E2D]``) when there is none.
"""

from __future__ import annotations

import re
import unicodedata

# What T1 and TS1 fonts print without help: Latin with accents and common signs.
_NATIVE = frozenset(map(chr, range(0xA0, 0x100))) | frozenset(
    "ĂăĄąĆćČčĎďĐđĘęĚěĞğİıĹĺĽľŁłŃńŇňŊŋŐőŒœŔŕŘřŚśŞşŠšŢţŤťŮůŰűŸŹźŻżŽžȘșȚț–—‘’‚“”„†‡•…‰‹›€™"
)
_GREEK = "αβγδεζηθικλμνξπρστυφχψωϵϑϕϱΓΔΘΛΞΠΣΥΦΨΩ"
_GREEK_COMMANDS = (
    r"\alpha \beta \gamma \delta \varepsilon \zeta \eta \theta \iota \kappa \lambda \mu "
    r"\nu \xi \pi \rho \sigma \tau \upsilon \varphi \chi \psi \omega \epsilon \vartheta "
    r"\phi \varrho \Gamma \Delta \Theta \Lambda \Xi \Pi \Sigma \Upsilon \Phi \Psi \Omega"
)
# A symbol in math mode; in text it goes inside ``\ensuremath``.
MATH = {
    **dict(zip(_GREEK, _GREEK_COMMANDS.split(), strict=True)),
    **{c: rf"\mathrm{{{x}}}" for c, x in zip("ΑΒΕΖΗΙΚΜΝΟΡΤΧο", "ABEZHIKMNOPTXo", strict=True)},
    "ς": r"\varsigma",
    "µ": r"\mu",
    "ℏ": r"\hbar",
    "ħ": r"\hbar",
    "ℓ": r"\ell",
    "ℵ": r"\aleph",
    "−": "-",
    "×": r"\times",
    "÷": r"\div",
    "±": r"\pm",
    "∓": r"\mp",
    "·": r"\cdot",
    "⋅": r"\cdot",
    "∙": r"\bullet",
    "∘": r"\circ",
    "°": r"^{\circ}",
    "∗": "*",
    "≤": r"\le",
    "≥": r"\ge",
    "⩽": r"\le",
    "⩾": r"\ge",
    "≪": r"\ll",
    "≫": r"\gg",
    "≲": r"\lesssim",
    "≳": r"\gtrsim",
    "≈": r"\approx",
    "≃": r"\simeq",
    "≅": r"\cong",
    "≠": r"\neq",
    "≡": r"\equiv",
    "∼": r"\sim",
    "∝": r"\propto",
    "∞": r"\infty",
    "∂": r"\partial",
    "∇": r"\nabla",
    "∫": r"\int",
    "∑": r"\sum",
    "∏": r"\prod",
    "√": r"\surd",
    "∈": r"\in",
    "∉": r"\notin",
    "∅": r"\emptyset",
    "∩": r"\cap",
    "∪": r"\cup",
    "⊂": r"\subset",
    "⊆": r"\subseteq",
    "∧": r"\wedge",
    "∨": r"\vee",
    "¬": r"\neg",
    "∀": r"\forall",
    "∃": r"\exists",
    "⊥": r"\perp",
    "∥": r"\parallel",
    "‖": r"\|",
    "∠": r"\angle",
    "⊕": r"\oplus",
    "⊗": r"\otimes",
    "⊙": r"\odot",
    "†": r"\dagger",
    "‡": r"\ddagger",
    "⟨": r"\langle",
    "⟩": r"\rangle",
    "→": r"\rightarrow",
    "←": r"\leftarrow",
    "↔": r"\leftrightarrow",
    "⇒": r"\Rightarrow",
    "⇐": r"\Leftarrow",
    "⇔": r"\Leftrightarrow",
    "↑": r"\uparrow",
    "↓": r"\downarrow",
    "↦": r"\mapsto",
    "⟶": r"\longrightarrow",
    "′": r"^{\prime}",
    "″": r"^{\prime\prime}",
    "□": r"\square",
    "☐": r"\square",
    "■": r"\blacksquare",
    "▪": r"\blacksquare",
    "▲": r"\blacktriangle",
    "△": r"\triangle",
    "▼": r"\blacktriangledown",
    "◆": r"\blacklozenge",
    "★": r"\bigstar",
    "☆": r"\star",
    "●": r"\bullet",
    "○": r"\circ",
    "◦": r"\circ",
    "✓": r"\checkmark",
    "✔": r"\checkmark",
    "☑": r"\checkmark",
    "✅": r"\checkmark",
    "✗": r"\times",
    "✘": r"\times",
    "❌": r"\times",
}
SUPERSCRIPTS = dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱᵀ", "0123456789+-=()niT", strict=True))
SUBSCRIPTS = dict(zip("₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑᵢₙₓ", "0123456789+-=()aeinx", strict=True))
# Text without a math symbol: spaces, hyphens and the lines of a folder tree drawn in a note.
_TEXT = {
    " ": r"\enspace{}",
    " ": r"\quad{}",
    " ": r"\,",
    " ": r"\,",
    " ": r"\,",
    "‐": "-",
    "‑": "-",
    "‒": "--",
    "―": "---",
    "•": r"\textbullet{}",
    "‛": "'",
    "‟": "''",
    "⁄": "/",
    "␣": r"\textvisiblespace{}",
    "�": "?",
    **dict.fromkeys("─━╌┄", "{}-{}"),
    **dict.fromkeys("│┃║", r"\textbar{}"),
    **dict.fromkeys("├└┌┐┘┤┬┴┼╰╭╮╯╠╚", "+"),
}
_DROPPED = frozenset("​‌‍⁠﻿︎️­")  # they print nothing
_ACCENTS = {  # a combining mark that did not join its letter (``M̄``)
    "̀": r"\`",
    "́": r"\'",
    "̂": r"\^",
    "̃": r"\~",
    "̄": r"\=",
    "̅": r"\=",
    "̆": r"\u",
    "̇": r"\.",
    "̈": r"\"",
    "̊": r"\r",
    "̌": r"\v",
    "̧": r"\c",
}
_ESCAPES = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "%": r"\%",
    "_": r"\_",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    '"': r"\textquotedbl{}",
    "`": r"\textasciigrave{}",
    "[": "{[}",  # after ``\\`` or ``\item`` a bare one opens an argument
    "]": "{]}",
}
_LIGATURES = frozenset("-<>,'")  # two in a row would print one other sign


def clean(text: str) -> str:
    """``text`` without what no font prints: accents joined to their letters, controls as spaces,
    undecodable bytes of a file name as the replacement sign."""
    found = []
    for char in unicodedata.normalize("NFC", text):
        if char in _DROPPED:
            continue
        kind = unicodedata.category(char)
        found.append(" " if kind == "Cc" else "�" if kind == "Cs" else char)
    return "".join(found)


def latex_text(text: str) -> str:
    """``text`` as it is, for LaTeX's text mode."""
    found: list[str] = []
    previous = ""
    for char in clean(text):
        if char in _ACCENTS:
            base = found.pop() if found else "{}"
            found.append(f"{_ACCENTS[char]}{{{base}}}")
        elif char in _ESCAPES:
            found.append(_ESCAPES[char])
        elif char in _LIGATURES and char == previous:
            found.append("{}" + char)
        else:
            found.append(char)
        previous = char
    return "".join(found)


def latex_path(text: str) -> str:
    """``latex_text`` of a path or a long name: a line may break after a ``/``, ``_`` or ``-``."""
    return re.sub(r"(/|\\_|-)(?=.)", r"\1\\allowbreak{}", latex_text(text))


def code_point(char: str) -> str:
    return f"[U+{ord(char):04X}]"


def _definition(char: str) -> str:
    if char in MATH:
        return rf"\ensuremath{{{MATH[char]}}}"
    if char in SUPERSCRIPTS:
        return rf"\textsuperscript{{{SUPERSCRIPTS[char]}}}"
    if char in SUBSCRIPTS:
        return rf"\textsubscript{{{SUBSCRIPTS[char]}}}"
    return _TEXT.get(char) or code_point(char)


def declarations(document: str) -> list[str]:
    """The preamble lines for the characters of ``document`` that LaTeX does not know."""
    unknown = sorted({c for c in document if ord(c) > 0x7F and c not in _NATIVE})
    return [rf"\DeclareUnicodeCharacter{{{ord(c):04X}}}{{{_definition(c)}}}" for c in unknown]
