"""The formulas of a user's note (spec 146 R7), checked before LaTeX sees them.

A formula goes into ``main.tex`` as the user typed it, and TeX is a language: an ``\\input`` in a note
that came from the cluster would read a file of this computer, and one wrong name would cost the whole
PDF. So only the commands of mathematics below pass, in a formula whose braces and pairs close; any
other one comes out as the text it is. What still fails (``x^a^b``) stops LaTeX at its line, and
``export`` runs it again with that note's formulas as text.
"""

from __future__ import annotations

import re

from .text import MATH, SUBSCRIPTS, SUPERSCRIPTS, clean

_COMMAND_NAMES = """
    alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi
    varpi rho varrho sigma varsigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi
    Pi Sigma Upsilon Phi Psi Omega digamma varkappa hbar hslash ell Re Im aleph beth imath jmath wp
    partial nabla infty emptyset varnothing forall exists nexists neg lnot top bot angle triangle
    prime backprime circ dagger ddagger star ast bullet cdot cdotp times div pm mp oplus
    ominus otimes odot wedge vee cap cup setminus land lor
    le leq ge geq ll gg lesssim gtrsim leqslant geqslant neq ne approx approxeq simeq cong sim equiv
    propto doteq asymp prec succ in ni notin subset supset subseteq supseteq perp parallel mid nmid
    vdash models
    to rightarrow leftarrow leftrightarrow Rightarrow Leftarrow Leftrightarrow longrightarrow
    longleftarrow longleftrightarrow Longrightarrow Longleftarrow Longleftrightarrow implies iff
    mapsto uparrow downarrow updownarrow hookrightarrow rightharpoonup rightleftharpoons gets
    sum prod coprod int iint iiint oint bigcup bigcap bigoplus bigotimes lim limsup liminf sup inf
    max min arg det dim exp ln log lg sin cos tan cot sec csc sinh cosh tanh coth arcsin arccos arctan
    ker gcd deg hom Pr limits nolimits
    frac dfrac tfrac cfrac sqrt binom dbinom tbinom overline underline overbrace underbrace hat
    widehat tilde widetilde bar vec dot ddot dddot acute grave check breve mathring overrightarrow
    overleftarrow overset underset stackrel substack xrightarrow xleftarrow boxed
    mathrm mathbf mathit mathsf mathtt mathcal mathbb mathfrak boldsymbol pmb text textrm
    textbf textit operatorname displaystyle textstyle scriptstyle scriptscriptstyle
    left right middle big Big bigg Bigg bigl bigr Bigl Bigr biggl biggr Biggl Biggr langle rangle
    lvert rvert lVert rVert lfloor rfloor lceil rceil vert Vert backslash lbrace rbrace lbrack rbrack
    quad qquad ldots cdots vdots ddots dots dotsc dotsb colon square blacksquare checkmark
    begin end hline nonumber notag
"""
# Not among them: ``\\mathscr`` (another package) and ``\\tag`` (the document numbers its equations).
_COMMANDS = frozenset(_COMMAND_NAMES.split())
_SIGNS = frozenset("\\,;:!{}|%#&_$ \n")  # ``\\``, ``\,``, ``\{``…
_INSIDE_NAMES = (
    "matrix pmatrix bmatrix Bmatrix vmatrix Vmatrix smallmatrix cases array aligned alignedat "
    "gathered split"
)
_INSIDE = frozenset(_INSIDE_NAMES.split())
_WHOLE = {  # environments that cannot be inside a formula, and the one that can
    "align": "aligned",
    "align*": "aligned",
    "eqnarray": "aligned",
    "eqnarray*": "aligned",
    "gather": "gathered",
    "gather*": "gathered",
}
_OUTER = re.compile(r"\\(begin|end)\{(equation\*?|displaymath|math)\}")
_ENVIRONMENT = re.compile(r"\\(begin|end)\{([^{}]*)\}")
_COMMAND = re.compile(r"\\([A-Za-z]+|.|\n)", re.S)
_SPLITS = {"left": 1, "right": -1}
_SUPERSCRIPT_RUN = re.compile(f"[{''.join(map(re.escape, SUPERSCRIPTS))}]+")
_SUBSCRIPT_RUN = re.compile(f"[{''.join(map(re.escape, SUBSCRIPTS))}]+")


def checked_formula(source: str) -> str | None:
    """``source`` (without its ``$``) ready for LaTeX's math mode; None when it may not go there."""
    text = _OUTER.sub("", clean_lines(source)).strip()
    text = _ENVIRONMENT.sub(
        lambda m: rf"\{m[1]}{{{_WHOLE.get(m[2], m[2])}}}",
        text,
    )
    if not text or "^^" in text or not _known(text) or not _closed(text):
        return None
    return _signs(text)


def clean_lines(source: str) -> str:
    """The formula's lines without the empty ones, which end a paragraph and so the formula."""
    return "\n".join(clean(line) for line in source.splitlines() if line.strip())


def _known(text: str) -> bool:
    commands = _COMMAND.findall(text)
    return all(name in _COMMANDS or name in _SIGNS for name in commands)


def _closed(text: str) -> bool:
    """Do the braces, the environments and ``\\left … \\right`` close, with no sign of TeX's own
    (a comment, a parameter, a column mark) outside its place?"""
    environments = 0
    braces = 0
    sides = 0
    open_names: list[str] = []
    position = 0
    while position < len(text):
        char = text[position]
        if char == "\\":
            if (found := _ENVIRONMENT.match(text, position)) is not None:
                if found[1] == "begin":
                    if found[2] not in _INSIDE:
                        return False
                    open_names.append(found[2])
                elif not open_names or open_names.pop() != found[2]:
                    return False
                environments = len(open_names)
                position = found.end()
                continue
            command = _COMMAND.match(text, position)
            if command is None or command[1] in ("begin", "end"):
                return False  # a lone ``\`` at the end, or an environment without a name
            sides += _SPLITS.get(command[1], 0)
            if sides < 0:
                return False
            position = command.end()
            continue
        if char in "%#$" or (char == "&" and not environments):
            return False
        braces += (char == "{") - (char == "}")
        if braces < 0:
            return False
        position += 1
    return braces == 0 and sides == 0 and not open_names


def _signs(text: str) -> str | None:
    """The Unicode signs of ``text`` as commands; None with one that mathematics does not have."""
    text = _SUPERSCRIPT_RUN.sub(lambda m: f"^{{{_digits(m[0], SUPERSCRIPTS)}}}", text)
    text = _SUBSCRIPT_RUN.sub(lambda m: f"_{{{_digits(m[0], SUBSCRIPTS)}}}", text)
    words = r"\text" in text or r"\operatorname" in text or r"\mathrm" in text
    found = []
    for char in text:
        if ord(char) < 0x80:
            found.append(char)
        elif char in MATH:
            found.append(f"{MATH[char]} ")
        elif char == "\u00a0":
            found.append(" ")
        elif char == "Å":
            found.append(r"\text{Å}")
        elif char.isalpha() and words:
            found.append(char)
        else:
            return None
    return "".join(found)


def _digits(run: str, table: dict[str, str]) -> str:
    return "".join(table[char] for char in run)
