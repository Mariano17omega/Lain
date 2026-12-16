"""Every description and method of spec 146 in one document, in a language, compiled:

    python tests/every_text.py pt_BR|en DIR

The texts are translated when their modules are imported, so each language needs a process of its
own (``test_figure_texts.py`` runs this one). It prints the first error of LaTeX, or nothing."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from datetime import date
from pathlib import Path


def every_block() -> Iterator[list]:
    """The blocks of each module of methods: the constants, and those built with the limits."""
    from qe_studio.core.calculations import methods
    from qe_studio.core.calculations.figure_text import MethodBlock
    from qe_studio.core.calculations.wannier90 import methods as wannier
    from qe_studio.core.calculations.wannier90 import methods_kappa

    built = {
        methods: [methods._window_gap(), *methods.PDOS_GROUPS.values()],
        wannier: [
            wannier._gaps(),
            wannier._marks(True),
            wannier._marks(False),
            wannier._lost_digits(),
        ],
        methods_kappa: [],
    }
    for module, others in built.items():
        constants = [
            value
            for value in vars(module).values()
            if isinstance(value, MethodBlock) and value not in others
        ]
        yield [*constants, *others]


def document():
    from qe_studio.core.calculations import REGISTRY
    from qe_studio.core.plotting.document.markdown import own_markdown
    from qe_studio.core.plotting.document.methods import MethodWriter
    from qe_studio.core.plotting.document.tex import Document

    doc = Document("Textos", date(2026, 12, 12))
    doc.heading(0, "Descrições")
    for module in REGISTRY:
        doc.heading(1, module.display_name)
        doc.add(own_markdown(module.explanation))
    writer = MethodWriter()
    for number, blocks in enumerate(every_block()):
        doc.heading(0, f"Métodos {number}")
        # a method of two groups cites the equations of the one before
        doc.add(rf"\begin{{figure}}[H]\caption{{x}}\label{{fig:{number}}}\end{{figure}}")
        doc.add(writer.write(dict.fromkeys(blocks), f"fig:{number}"))
        doc.add(writer.write(blocks[:3], f"fig:{number}-again"))
    doc.add(writer.references())
    return doc


if __name__ == "__main__":
    language, folder = sys.argv[1], Path(sys.argv[2])
    from qe_studio import i18n

    i18n.install(language)
    from qe_studio.core.plotting.document.latex import compile_pdf, find_latex

    folder.mkdir(parents=True, exist_ok=True)
    (folder / "main.tex").write_text(document().source()[0], encoding="utf-8")
    program = find_latex()
    assert program is not None
    if (error := compile_pdf(program, folder)) is not None:
        print(f"{folder / 'main.tex'}:{error.line}: {error.text}")
    elif "undefined" in (log := (folder / "main.log").read_text(errors="replace")):
        print("\n".join(line for line in log.splitlines() if "undefined" in line))
