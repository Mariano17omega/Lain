"""The ready-made texts of a figure in the exported document (spec 146 R5, R8): what they are made of
and the articles they cite. The texts themselves are next to the modules (``explanations.py``,
``methods.py``); ``core/plotting/document/`` writes them.

Both are Markdown with LaTeX formulas between ``$``. A method is a list of blocks, each with its
equations, so that what several figures share (the Boltzmann transport, the Slack model) is written
once and cited by the others. In the text of a block:

- a paragraph with only ``[[name]]`` places the equation ``name`` (several names: one under the other);
- ``[[name]]`` inside a sentence cites it by its number, and ``[@key; @other]`` cites articles;
- ``[=name]`` is a value given to ``fill``: the limits come from the constants the code uses.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MethodBlock:
    title: str  # what the others call it when it is written already
    text: str
    equations: tuple[tuple[str, str], ...] = ()  # (name, LaTeX), the same in every language


def fill(text: str, **values: str) -> str:
    """``text`` with its ``[=name]`` replaced (``str.format`` would read the braces of LaTeX)."""
    for name, value in values.items():
        text = text.replace(f"[={name}]", value)
    return text


def _doi(number: str) -> str:
    return f"[doi:{number}](https://doi.org/{number})"


def _arxiv(number: str) -> str:
    return f"[arXiv:{number}](https://arxiv.org/abs/{number})"


# The articles, by the key the methods cite (Markdown).
REFERENCES = {
    "giannozzi2009": "P. Giannozzi et al., *QUANTUM ESPRESSO: a modular and open-source software "
    "project for quantum simulations of materials*, J. Phys.: Condens. Matter **21**, 395502 "
    f"(2009). {_doi('10.1088/0953-8984/21/39/395502')}",
    "giannozzi2017": "P. Giannozzi et al., *Advanced capabilities for materials modelling with "
    "Quantum ESPRESSO*, J. Phys.: Condens. Matter **29**, 465901 (2017). "
    f"{_doi('10.1088/1361-648X/aa8f79')}",
    "souza2001": "I. Souza, N. Marzari, D. Vanderbilt, *Maximally localized Wannier functions for "
    "entangled energy bands*, Phys. Rev. B **65**, 035109 (2001). "
    f"{_arxiv('cond-mat/0108084')}, {_doi('10.1103/PhysRevB.65.035109')}",
    "yates2007": "J. R. Yates, X. Wang, D. Vanderbilt, I. Souza, *Spectral and Fermi surface "
    "properties from Wannier interpolation*, Phys. Rev. B **75**, 195121 (2007). "
    f"{_arxiv('cond-mat/0702554')}, {_doi('10.1103/PhysRevB.75.195121')}",
    "pizzi2020": "G. Pizzi et al., *Wannier90 as a community code: new features and applications*, "
    f"J. Phys.: Condens. Matter **32**, 165902 (2020). {_doi('10.1088/1361-648X/ab51ff')}",
    "pizzi2014": "G. Pizzi, D. Volja, B. Kozinsky, M. Fornari, N. Marzari, *BoltzWann: A code for "
    "the evaluation of thermoelectric and electronic transport properties with a "
    "maximally-localized Wannier functions basis*, Comput. Phys. Commun. **185**, 422 (2014). "
    f"{_arxiv('1305.1587')}, {_doi('10.1016/j.cpc.2013.09.015')}",
    "toher2014": "C. Toher et al., *High-throughput computational screening of thermal conductivity, "
    "Debye temperature, and Grüneisen parameter using a quasiharmonic Debye model*, Phys. Rev. B "
    f"**90**, 174107 (2014). {_arxiv('1407.7789')}, {_doi('10.1103/PhysRevB.90.174107')}",
    "slack1979": "G. A. Slack, *The thermal conductivity of nonmetallic crystals*, Solid State Phys. "
    "**34**, 1 (1979).",
    "morelli2006": "D. T. Morelli, G. A. Slack, *High lattice thermal conductivity solids*, in High "
    f"Thermal Conductivity Materials, Springer, 37–68 (2006). {_doi('10.1007/0-387-25100-6_2')}",
    "julian1965": "C. L. Julian, *Theory of heat conduction in rare-gas crystals*, Phys. Rev. "
    f"**137**, A128 (1965). {_doi('10.1103/PhysRev.137.A128')}",
    "anderson1963": "O. L. Anderson, *A simplified method for calculating the Debye temperature from "
    "elastic constants*, J. Phys. Chem. Solids **24**, 909 (1963). "
    f"{_doi('10.1016/0022-3697(63)90067-2')}",
    "belomestnykh2004": "V. N. Belomestnykh, *The acoustical Grüneisen constants of solids*, Tech. "
    f"Phys. Lett. **30**, 91 (2004). {_doi('10.1134/1.1666949')}",
}
