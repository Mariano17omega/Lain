"""The lines of the user's ``diagnostico.txt`` (spec 113 R4.1, R4.3), from a ``WannierDataset``.

First, what the ``.wout`` says of the convergence (spec 125, ``convergence.py``). Then, as the
script printed them (``plot_wannier_pure.py:392-755``): the E_F of each source, the
windows, τ, the volumes, the bulk, the bands against DFT, the DOS, the transport checks and the
maxima, Slack and ZT; Slack now by both averages of the sound velocities, with the density check
(spec 122, ``kappa_slack.py``), and the 2D layer's when there is one (specs 123, 149, ``kappa_layer.py``). What it stopped on with ``raise`` (the volume of the ``.win`` against
BoltzWann's, high-symmetry points that differ, a temperature outside the grid, thermo_pw's atoms) is
a warning here. The figures (spec 114) show the lines that concern them. Numbers with a decimal
point, as everywhere in Lain.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from ....i18n import _
from ...analysis.dos_compare import gap_integral, gaussian_sigmas
from .convergence import convergence_lines
from .data import POINTS_TOL, T_REF, TOL_SPURIOUS
from .kappa_layer import layer_lines
from .kappa_slack import density_lines, kappa_on_grid, slack_lines

if TYPE_CHECKING:
    from .data import WannierDataset

__all__ = ["DEFAULT_DEGAUSS", "GROUPS", "VOLUME_TOL", "diagnostic_groups", "diagnostics"]

VOLUME_TOL = 0.05  # Å³: the .win and BoltzWann describe the same cell (``:422``)
SIGN_TOL = 1e-3  # the relative error of the sign check above which it is a warning
DEFAULT_DEGAUSS = 0.01  # Ry, the script's fallback (``:524``)


def _list(values: list[str]) -> str:
    return ", ".join(values) if values else _("nenhum")


def _signed(value: float) -> str:
    return f"{value:+.3f}"


def _fermi(ds: WannierDataset) -> list[str]:
    lines = []
    if ds.fermi is not None and ds.fermi_file is not None:
        lines.append(
            _("E_F (Wannier90/BoltzWann, {name}) = {value} eV").format(
                name=ds.fermi_file.name, value=f"{ds.fermi:.4f}"
            )
        )
    else:
        lines.append(_("Sem a E_F na pasta (saída NSCF ou SCF do pw.x): energias absolutas"))
    if ds.dft is not None and ds.dft.fermi is not None:
        lines.append(
            _("E_F (bandas DFT, {name}) = {value} eV").format(
                name=ds.dft.folder.name, value=f"{ds.dft.fermi:.4f}"
            )
        )
    if ds.projwfc is not None and ds.projwfc.fermi is not None:
        lines.append(
            _("E_F (projwfc, {name}) = {value} eV").format(
                name=ds.projwfc.folder.name, value=f"{ds.projwfc.fermi:.4f}"
            )
        )
    outer, frozen = ds.outer_window, ds.frozen_window
    if outer is not None and frozen is not None:
        a, b, c, d = (f"{value:.3f}" for value in (*outer, *frozen))
        lines.append(
            _("Janelas (E − E_F): externa [{a}, {b}], congelada [{c}, {d}] eV").format(
                a=a, b=b, c=c, d=d
            )
        )
    elif outer is not None:
        a, b = (f"{value:.3f}" for value in outer)
        lines.append(
            _("Janela externa (E − E_F): [{a}, {b}] eV; sem janela congelada").format(a=a, b=b)
        )
    return lines


def _tau(ds: WannierDataset) -> list[str]:
    tau = f"{ds.tau_fs:g}"
    line = _(
        "τ usado pelo BoltzWann = {tau} fs (σ, σS, K, κ_e e PF ∝ τ; S e ZT_e não dependem de τ)"
    ).format(tau=tau)
    if ds.tau_source == "default":
        return [line, _("τ não encontrado no .wpout nem no .win: o padrão do Wannier90")]
    return [line]


def _cell(ds: WannierDataset) -> list[str]:
    lines = []
    normal = ds.transport.normal
    if normal == "no":
        lines.append(_("boltz_2d_dir = no: os tensores 3×3"))
    else:
        lines.append(
            _("boltz_2d_dir = {normal}: o bloco {axes} do plano").format(
                normal=normal, axes=ds.transport.axes
            )
        )
    try:
        v_cell = abs(float(np.linalg.det(ds.win.cell())))
    except ValueError as exc:
        return [*lines, str(exc)]
    volume = ds.boltz_dos.volume if ds.boltz_dos is not None else None
    if volume is not None and abs(volume - v_cell) > VOLUME_TOL:
        lines.append(
            _("O volume do .win ({win} Å³) difere do volume do BoltzWann ({boltz} Å³)").format(
                win=f"{v_cell:.2f}", boltz=f"{volume:.2f}"
            )
        )
    elif volume is not None:
        lines.append(
            _("Volume da célula: {win} Å³ no .win, {boltz} Å³ no BoltzWann").format(
                win=f"{v_cell:.2f}", boltz=f"{volume:.2f}"
            )
        )
    return lines


def _bulk(ds: WannierDataset) -> list[str]:
    lines = []
    bulk, surface = ds.bulk, ds.surface
    if bulk is not None and ds.bulk_file is not None:
        lines.append(
            _(
                "Bulk ({name}): {nat} átomos, n_prim = {n_prim}, M̄ = {mass} u, "
                "V/átomo = {volume} Å³"
            ).format(
                name=ds.bulk_file.name,
                nat=bulk.nat,
                n_prim=bulk.n_prim,
                mass=f"{bulk.m_avg:.4f}",
                volume=f"{bulk.v_atom:.3f}",
            )
        )
    if surface is not None:
        lines.append(
            _(
                "Correção de superfície: ×{factor} ({n} átomos do bulk, V_material = {material} Å³, "
                "V_célula = {cell} Å³; {adsorbate} átomos fora)"
            ).format(
                factor=f"{surface.factor:.4f}",
                n=surface.n_material,
                material=f"{surface.v_material:.2f}",
                cell=f"{surface.v_cell:.2f}",
                adsorbate=surface.adsorbate,
            )
        )
    if ds.is_surface and surface is None:
        lines.append(_("Superfície sem a estrutura do bulk: sem a correção de superfície"))
    elif not ds.is_surface:
        lines.append(_("Sem vácuo nem boltz_2d_dir: um bulk, sem correção de superfície"))
    return lines


def _bands(ds: WannierDataset) -> list[str]:
    lines = []
    bands = ds.w90_bands
    if bands is not None and ds.num_wann is not None and bands.n_bands != ds.num_wann:
        lines.append(
            _("{name} tem {n} bandas, num_wann = {num_wann}").format(
                name=f"{ds.seed}_band.dat", n=bands.n_bands, num_wann=ds.num_wann
            )
        )
    scale, dft = ds.x_scale, ds.dft
    if scale is not None and dft is not None and dft.alat is not None and ds.w90_bands is not None:
        lines.append(
            _("alat = {alat} Å; fim do caminho: DFT {dft}, Wannier90 {w90} (2π/alat)").format(
                alat=f"{dft.alat:.5f}",
                dft=f"{dft.x[-1]:.4f}",
                w90=f"{ds.w90_bands.x[-1] * scale:.4f}",
            )
        )
        lines += _points(ds, scale)
    gaps = [f"[{_signed(a)}, {_signed(b)}]" for a, b in ds.gaps]
    lines.append(_("Gaps DFT (E − E_F, eV): {gaps}").format(gaps=_list(gaps)))
    lines += _path(ds)
    for check in ds.spurious:
        if check.source == "eig" and check.mesh_index is not None:
            source = _(".eig (k da malha nº {n})").format(n=check.mesh_index + 1)
        else:
            source = _("bandas DFT (fora da malha)")
        deviation = check.max_deviation * 1000
        lines.append(
            _(
                "{label} contra {source}: estados na janela congelada DFT {dft} / Wannier90 {w90}; "
                "max |ΔE| dos estados DFT congelados = {deviation} meV; espúrios (E − E_F): "
                "{spurious}"
            ).format(
                label=check.label,
                source=source,
                dft=check.n_frozen_dft,
                w90=check.n_frozen_w90,
                deviation=f"{deviation:.1f}",
                spurious=_list([_signed(e) for e in check.spurious]),
            )
        )
    return lines


def _path(ds: WannierDataset) -> list[str]:
    """The comparison along the whole DFT path (spec 121)."""
    check, dft = ds.path_check, ds.dft
    if check is None or dft is None:
        return []
    return [
        _(
            "Ao longo do caminho DFT ({n} pontos k): {w90} estados do Wannier90 sem par DFT e "
            "{dft} estados DFT da janela congelada sem par no Wannier90 (> {tol} meV)"
        ).format(
            n=len(dft.x), w90=len(check.w90), dft=len(check.dft), tol=f"{TOL_SPURIOUS * 1000:.0f}"
        )
    ]


def _points(ds: WannierDataset, scale: float) -> list[str]:
    if ds.dft is None or not ds.labels:
        return []
    ticks = ds.dft.ticks
    x_labels = np.array([label.x for label in ds.labels]) * scale
    if len(ticks) == len(x_labels):
        worst = float(np.abs(ticks - x_labels).max())
        if worst <= POINTS_TOL:
            return [
                _("Pontos de alta simetria concordam (max |Δx| = {worst})").format(
                    worst=f"{worst:.1e}"
                )
            ]
    return [
        _(
            "Os pontos de alta simetria do DFT ({dft}) e do Wannier90 ({w90}) diferem: caminhos "
            "diferentes?"
        ).format(
            dft=", ".join(f"{x:.4f}" for x in ticks),
            w90=", ".join(f"{x:.4f}" for x in x_labels),
        )
    ]


def _dos(ds: WannierDataset) -> list[str]:
    dos = ds.boltz_dos
    if dos is None:
        return []
    lines = []
    if ds.num_wann is not None:
        lines.append(
            _(
                "∫DOS do BoltzWann = {value} estados/célula (esperado 2·num_wann = {expected}: "
                "a DOS inclui o fator de spin 2)"
            ).format(value=f"{float(dos.dos.sum()) * dos.step:.2f}", expected=2 * ds.num_wann)
        )
    projwfc = ds.projwfc
    if projwfc is None or dos.smearing is None:
        return lines
    degauss = projwfc.degauss
    if degauss is None:
        degauss = DEFAULT_DEGAUSS
        lines.append(
            _("degauss não encontrado na saída do projwfc.x: usado {value} Ry").format(
                value=f"{degauss:g}"
            )
        )
    s_qe, s_bw, s_extra = gaussian_sigmas(degauss, dos.smearing)
    lines.append(
        _(
            "Alargamento: projwfc degauss = {degauss} Ry → σ = {s_qe} eV; BoltzWann {width} eV → "
            "σ = {s_bw} eV; alargamento extra do BoltzWann σ = {s_extra} eV"
        ).format(
            degauss=f"{degauss:g}",
            s_qe=f"{s_qe:.4f}",
            width=f"{dos.smearing:g}",
            s_bw=f"{s_bw:.4f}",
            s_extra=f"{s_extra:.4f}",
        )
    )
    if ds.fermi is None or projwfc.fermi is None:
        return lines
    for a, b in ds.gaps:
        found = (
            _gap_text(dos.energy - ds.fermi, dos.dos, s_bw, a, b),
            _gap_text(projwfc.energy - projwfc.fermi, projwfc.dos, s_qe, a, b),
        )
        lines.append(
            _("∫DOS no gap [{a}, {b}] eV: BoltzWann {bw}; projwfc {qe}").format(
                a=_signed(a), b=_signed(b), bw=found[0], qe=found[1]
            )
        )
    return lines


def _gap_text(energy: np.ndarray, dos: np.ndarray, sigma: float, a: float, b: float) -> str:
    found = gap_integral(energy, dos, sigma, a, b)
    if found is None:
        return _("gap < 6σ ({width} eV), não integrado").format(width=f"{6 * sigma:.2f}")
    start, end, value = found
    return _("em [{start}, {end}] = {value}").format(
        start=_signed(start), end=_signed(end), value=f"{value:.3f}"
    )


def _reference(ds: WannierDataset) -> tuple[int, list[str]]:
    """The index of ``T_REF`` in the grid (the nearest, with a warning when not on it)."""
    transport = ds.transport
    j = transport.nearest_temperature(T_REF)
    used = float(transport.temperature[j])
    if np.isclose(used, T_REF):
        return j, []
    message = _("T = {t} K não está na grade do BoltzWann: usada {used} K")
    return j, [message.format(t=f"{T_REF:g}", used=f"{used:g}")]


def _maxima(ds: WannierDataset, values: np.ndarray, j: int, message: str, spec: str) -> list[str]:
    """The maximum over μ at the temperature ``j`` of each diagonal of ``values``, formatted with
    ``spec`` (the script's: ``.3f`` for ZT_e, ``.3g`` for ZT)."""
    lines = []
    mu = ds.transport.mu - (ds.fermi or 0.0)
    temperature = f"{ds.transport.temperature[j]:g}"
    for i, axis in enumerate(ds.transport.axes):
        column = values[:, j, i]
        if not np.isfinite(column).any():
            continue
        best = int(np.nanargmax(column))
        lines.append(
            message.format(
                c=axis + axis,
                t=temperature,
                z=format(float(column[best]), spec),
                mu=_signed(float(mu[best])),
            )
        )
    return lines


def _transport(ds: WannierDataset) -> list[str]:
    t = ds.transport
    mu = t.mu - (ds.fermi or 0.0)
    axis = _("μ − E_F") if ds.fermi is not None else _("μ")
    lines = [
        _("Grade: {nmu} μ de {mu0} a {mu1} eV ({axis}), {nt} T de {t0} a {t1} K").format(
            nmu=len(mu),
            mu0=_signed(float(mu[0])),
            mu1=_signed(float(mu[-1])),
            axis=axis,
            nt=len(t.temperature),
            t0=f"{t.temperature[0]:g}",
            t1=f"{t.temperature[-1]:g}",
        ),
        _(
            "Pontos (μ, T) com σ singular ou S = 0 (gap, desenhados como zero): {n} de {total}"
        ).format(n=int(t.bad.sum()), total=t.bad.size),
        _(
            "Convenção de sinal: S_arquivo = −σ⁻¹·(σS)_arquivo, erro relativo máx = {error} → "
            "σS físico = −(σS)_arquivo"
        ).format(error=f"{t.sign_error:.1e}"),
    ]
    if t.sign_error > SIGN_TOL:
        lines.append(
            _("O sinal do σS não confere com o S do arquivo (erro relativo {error})").format(
                error=f"{t.sign_error:.1e}"
            )
        )
    lines.append(
        _(
            "κ_e com cancelamento numérico (κ_e ≤ 1e-6·K, inclui negativos): {n} valores tomados como zero"
        ).format(n=int(t.noise.sum()))
    )
    for name, components in ds.off_plane.items():
        if components:
            listed = ", ".join(f"{key} = {value:.1e}" for key, value in components)
            lines.append(
                _(
                    "Componentes fora do plano de {name} (relativas ao maior da diagonal): {list}"
                ).format(name=name, list=listed)
            )
    if t.zte_infinite:
        lines.append(_("ZT_e: {n} pontos com κ_e = 0 (tomados como zero)").format(n=t.zte_infinite))
    j, reference = _reference(ds)
    lines += reference
    lines += _maxima(ds, t.zte, j, _("ZT_e,{c} máx a {t} K = {z} em μ − E_F = {mu} eV"), ".3f")
    return lines


def _thermo(ds: WannierDataset) -> list[str]:
    thermo, bulk = ds.thermo, ds.bulk
    if thermo is None:
        return []
    lines = []
    name = ds.thermo_file.name if ds.thermo_file is not None else ""
    sound, hill = thermo.sound, thermo.hill
    # The V_P, V_G, ν and atoms of a layer's run are of its supercell, vacuum included (spec 149).
    of_bulk = not ds.layer_run
    if of_bulk and sound and hill and sound.vp is not None and sound.vg is not None:
        lines.append(
            _(
                "thermo_pw ({name}, Voigt-Reuss-Hill): V_P = {vp} m/s, V_G = {vg} m/s, ν = {nu}"
            ).format(
                name=name, vp=f"{sound.vp:.2f}", vg=f"{sound.vg:.2f}", nu=f"{hill.poisson:.4f}"
            )
        )
    if not thermo.job_done:
        lines.append(_("O thermo_pw não terminou (sem JOB DONE)"))
    atoms = thermo.atoms_per_cell
    if of_bulk and bulk is not None and atoms is not None and atoms not in (bulk.nat, bulk.n_prim):
        lines.append(_("O thermo_pw tem {n} átomos e o bulk {m}").format(n=atoms, m=bulk.nat))
    lines += density_lines(ds)
    # Both averages (spec 122 R3); the maxima of the ZT total with the default, the directional one.
    values = kappa_on_grid(ds, "directional")
    lines += slack_lines(ds) + layer_lines(ds)
    if values is None or bulk is None:
        return lines
    j, __ = _reference(ds)
    transport = ds.transport
    if ds.is_surface and ds.surface is not None:
        transport = transport.scaled(ds.surface.factor)
    lines += _maxima(
        ds,
        transport.zt(values),
        j,
        _("ZT_{c} total máx a {t} K = {z} em μ − E_F = {mu} eV"),
        ".3g",
    )
    return lines


def _missing(ds: WannierDataset) -> list[str]:
    texts = {
        "bands": _("Sem a pasta de bandas: sem a comparação DFT × Wannier90"),
        "pdos": _("Sem a pasta de PDOS: sem a DOS do projwfc"),
        "bulk": _("Sem a estrutura do bulk: sem a correção de superfície e sem κ_L"),
        "thermo_pw": _("Sem a saída do thermo_pw: sem κ_L e sem ZT total"),
    }
    return [texts[key] for key in ds.missing if key in texts]


GROUPS = (
    "convergence",
    "fermi",
    "tau",
    "cell",
    "bulk",
    "bands",
    "dos",
    "transport",
    "thermo",
    "missing",
)


def diagnostic_groups(ds: WannierDataset) -> dict[str, list[str]]:
    """The lines by subject (``GROUPS``, the script's order): a figure shows those that touch it
    (spec 114 R1.6)."""
    parts = (
        convergence_lines,
        _fermi,
        _tau,
        _cell,
        _bulk,
        _bands,
        _dos,
        _transport,
        _thermo,
        _missing,
    )
    return {name: part(ds) for name, part in zip(GROUPS, parts, strict=True)}


def diagnostics(ds: WannierDataset) -> list[str]:
    """Every line, in the script's order, then what is missing."""
    return [line for lines in diagnostic_groups(ds).values() for line in lines]
