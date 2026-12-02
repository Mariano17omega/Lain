"""The notes on whether the wannier90.x run converged and how localised its functions are (spec 125
R2), from the ``.wout`` of the ``.win``'s seed (``core/qe/wannier90/wout.py``). Every figure shows
them; none stops a figure from opening.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ....i18n import _

if TYPE_CHECKING:
    from .data import WannierDataset

__all__ = ["CHANGE_MAX", "convergence_lines"]

# Without Wannier90's own message, a total spread that changed more than this (relative) between its
# last two printed iterations has not converged: 0.01 %.
CHANGE_MAX = 1e-4


def convergence_lines(ds: WannierDataset) -> list[str]:
    path, wout = ds.wout_file, ds.wout
    if path is None:
        return [
            _(
                "Sem a saída do wannier90.x (.wout): a convergência da Wannierização não foi "
                "conferida"
            )
        ]
    if wout is None:  # there, but unreadable: a "read" note says it
        return []
    name = path.name
    lines = []
    if not wout.finished:
        message = _(
            "O {name} não tem o estado final das funções de Wannier: o wannier90.x terminou?"
        )
        lines.append(message.format(name=name))
    if wout.disentangled and wout.dis_converged is False:
        message = _(
            "O desemaranhamento não convergiu ({name}): fora da janela congelada o subespaço não "
            "é o ótimo e a interpolação perde precisão. Aumente dis_num_iter"
        )
        lines.append(message.format(name=name))
    if not wout.finished:
        return lines
    if not wout.converged and wout.change is not None and wout.change[0] > CHANGE_MAX:
        change, iterations = wout.change
        message = _(
            "A wannierização não convergiu ({name}): o espalhamento ainda mudou {change} % nas "
            "últimas {iterations} iterações. Aumente num_iter e use conv_window"
        )
        lines.append(message.format(name=name, change=f"{100 * change:.1f}", iterations=iterations))
    spreads = wout.spreads
    if spreads is not None:
        values = (spreads.omega_i, spreads.omega_d, spreads.omega_od, spreads.total)
        i, d, od, total = (f"{value:.1f}" for value in values)
        message = _(
            "Espalhamentos ({name}): Ω_I = {i}, Ω_D = {d}, Ω_OD = {od}, total = {total} Å²; "
            "maior função: {largest} Å²"
        )
        largest = f"{spreads.largest:.1f}"
        lines.append(message.format(name=name, i=i, d=d, od=od, total=total, largest=largest))
    return lines
