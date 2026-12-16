"""The form fields of the "Wannier90 (BoltzWann)" type (spec 111) and the keys of its files.

The NSCF tab asks for ``nbnd`` and the mesh, which is also the ``.win``'s ``mp_grid`` and ``kpoints``.
The ``.win`` tab first asks for three optional folders (spec 112): the bands run, the PDOS run and the
bulk's thermo_pw run, each read in a worker (``core/calc_create/wannier/sources.py``). Then the keys of
the user's protocol: ``boltz_2d_dir`` and BoltzWann's ``kmesh`` (from the structure), with the bulk's SCF
when the system is a slab, ``num_wann``, the band path and the six energies.

``num_wann``, the band path and the energies are ``auto``: an empty field is what the plan computes (the
PDOS gives ``num_wann``, the bands folder the path, the gap edges the energies, ``windows.py``), which the
window shows filled; with nothing to compute from, the plan asks for the value. The four paths go into
``fingerprint.md`` under fixed keys (``source_key``), where the plots read them back.

Last, "Projeções iniciais" (spec 126), three radio buttons since spec 142: random; SCDM with its μ and σ,
shown only with SCDM and ``auto`` as well (the PDOS folder's projectabilities give them when Vitale's rule
holds, ``wannier/scdm.py``); or the orbitals of the PDOS, with the read-only table of the species and
orbitals in the outer window that the plan fills (``wannier90_orbitals.py``).
"""

from __future__ import annotations

import dataclasses

from ....i18n import N_, _
from ..scf_info import ScfInfo
from ..wannier.geometry import BOLTZ_DIRECTIONS, BULK, default_boltz_kmesh, periodicity
from ..wannier.sources import read_bands_folder, read_pdos_folder, read_thermo_folder
from ..wannier.windows import FROZ_MAX, FROZ_MIN, MU_MAX, MU_MIN, WIN_MAX, WIN_MIN
from .base import FormField
from .fields import kmesh_field, nbnd_field

__all__ = [
    "BANDS_DIR",
    "BOLTZ_2D_DIR",
    "BOLTZ_KMESH",
    "BULK_SCF",
    "FILL",
    "FOLDERS",
    "KPATH",
    "MESH",
    "NBND",
    "NSCF",
    "NUM_WANN",
    "PDOS",
    "PDOS_DIR",
    "PDOS_ORBITALS",
    "PROJECTIONS",
    "PROJECTION_CHOICES",
    "PW2WAN",
    "RANDOM",
    "SCDM",
    "SCDM_MU",
    "SCDM_SIGMA",
    "SHIFT_IGNORED",
    "THERMO_DIR",
    "WIN",
    "energy_labels",
    "folder_fields",
    "num_wann_label",
    "nscf_fields",
    "projection_fields",
    "scdm_labels",
    "win_fields",
]

# The keys of the inputs (the tabs).
NSCF = "nscf"
PW2WAN = "pw2wan"
WIN = "win"
# The ids of the fields.
NBND = "nbnd"
MESH = "kmesh"  # ``kmesh_field``'s id: the NSCF's mesh (BoltzWann's has another id)
BOLTZ_2D_DIR = "boltz_2d_dir"
BOLTZ_KMESH = "boltz_kmesh"
NUM_WANN = "num_wann"
KPATH = "kpath"  # the same id as the band path of the Bandas type
BANDS_DIR = "bands_dir"
PDOS_DIR = "pdos_dir"
THERMO_DIR = "thermo_dir"
BULK_SCF = "bulk_scf"
FOLDERS = (BANDS_DIR, PDOS_DIR, THERMO_DIR)
PROJECTIONS = "projections"
SCDM_MU = "scdm_mu"  # the keys of the pw2wan.in, as the ids of their fields
SCDM_SIGMA = "scdm_sigma"
PDOS_ORBITALS = "pdos_orbitals"  # the table of the orbitals of the PDOS (spec 142)
# The choices of "Projeções iniciais": Portuguese tokens that are also data (the window shows ``_()``).
RANDOM, SCDM = N_("Aleatórias (random)"), N_("SCDM (auto_projections)")
PDOS = N_("Orbitais da PDOS")
PROJECTION_CHOICES = (RANDOM, SCDM, PDOS)

SHIFT_IGNORED = _(
    "A lista do NSCF é centrada em Γ, como a do kmesh.pl: o deslocamento do SCF não é usado"
)
AUTO_HINT = _("vazio = calculado do E_F do SCF")
FOLDERS_HINT = _("vazio = calculado das pastas de bandas ou PDOS")
FILL = _("Preencha {label}")


def nscf_fields(scf: ScfInfo) -> list[FormField]:
    """``nbnd`` (the ``.win``'s ``num_bands`` too) and the mesh of the NSCF, both in the ``padrao``
    mode."""
    nbnd = nbnd_field(
        scf,
        NSCF,
        _(
            "O .win usa o mesmo número (num_bands): o pw2wannier90.x passa todas as bandas do NSCF "
            "ao Wannier90"
        ),
    )
    mesh = kmesh_field(scf, NSCF, required=True)
    return [
        dataclasses.replace(nbnd, standard=True),
        dataclasses.replace(
            mesh,
            label=_("Malha do NSCF e do Wannier90 (mp_grid)"),
            standard=True,
            tooltip=_(
                "n1 n2 n3: o NSCF recebe a lista completa da malha (K_POINTS crystal, como o "
                "kmesh.pl) e o .win a mesma lista (kpoints) e o mp_grid. Os deslocamentos não são "
                "usados"
            ),
        ),
    ]


def _energy(key: str, label: str, tooltip: str, from_scf: bool) -> FormField:
    """One of the six energies, always ``auto``: the rule computes it from the SCF's output or the
    folders, and the plan asks for it when neither can (spec 112)."""
    return FormField(
        key,
        label,
        "float",
        None,
        group=WIN,
        tooltip=tooltip,
        standard=True,
        hint=AUTO_HINT if from_scf else FOLDERS_HINT,
        auto=True,
    )


def num_wann_label() -> str:
    return _("Funções de Wannier (num_wann)")


def energy_labels(scf: ScfInfo) -> dict[str, str]:
    """The label of each energy field, by ``.win`` key (what "Preencha" names)."""
    return {form_field.id: form_field.label for form_field in _energy_fields(scf)}


def _energy_fields(scf: ScfInfo) -> list[FormField]:
    from_scf = scf.scf_fermi is not None
    return [
        _energy(
            MU_MIN,
            _("μ mínimo (boltz_mu_min, eV)"),
            _(
                "boltz_mu_min: o menor potencial químico do BoltzWann. Regra: a borda de baixo - 1.5 eV"
            ),
            from_scf,
        ),
        _energy(
            MU_MAX,
            _("μ máximo (boltz_mu_max, eV)"),
            _(
                "boltz_mu_max: o maior potencial químico do BoltzWann. Regra: a borda de cima + 1.0 eV"
            ),
            from_scf,
        ),
        _energy(
            FROZ_MIN,
            _("Janela congelada, mínimo (dis_froz_min, eV)"),
            _(
                "dis_froz_min: os estados entre dis_froz_min e dis_froz_max ficam exatos. Regra: "
                "boltz_mu_min - 10 kT a 900 K, para a cauda de Fermi de μ caber nela"
            ),
            from_scf,
        ),
        _energy(
            FROZ_MAX,
            _("Janela congelada, máximo (dis_froz_max, eV)"),
            _("dis_froz_max. Regra: boltz_mu_max + 10 kT a 900 K"),
            from_scf,
        ),
        _energy(
            WIN_MIN,
            _("Janela externa, mínimo (dis_win_min, eV)"),
            _(
                "dis_win_min: os estados que o desemaranhamento pode misturar ficam entre "
                "dis_win_min e dis_win_max. Regra: dis_froz_min - 5 eV"
            ),
            from_scf,
        ),
        _energy(
            WIN_MAX,
            _("Janela externa, máximo (dis_win_max, eV)"),
            _("dis_win_max. Regra: dis_froz_max + 4 eV"),
            from_scf,
        ),
    ]


def folder_fields() -> list[FormField]:
    """The three optional folders that fill the ``.win`` (spec 112 R1)."""
    return [
        FormField(
            BANDS_DIR,
            _("Pasta do cálculo de bandas"),
            "folder",
            group=WIN,
            standard=True,
            data=read_bands_folder,
            source_key="bands",
            tooltip=_(
                "As bordas do gap e o caminho de bandas preenchem o .win. Vai para o fingerprint.md "
                "(caixa do passo 1), de onde os gráficos a leem"
            ),
        ),
        FormField(
            PDOS_DIR,
            _("Pasta do cálculo de PDOS"),
            "folder",
            group=WIN,
            standard=True,
            data=read_pdos_folder,
            source_key="pdos",
            tooltip=_(
                "O num_wann e os orbitais saem da PDOS, na janela externa; sem a pasta de bandas, as "
                "bordas do gap também. Vai para o fingerprint.md (caixa do passo 1)"
            ),
        ),
        FormField(
            THERMO_DIR,
            _("Pasta do thermo_pw (bulk)"),
            "folder",
            group=WIN,
            standard=True,
            data=read_thermo_folder,
            source_key="thermo_pw",
            tooltip=_("Usada nos gráficos (κ_L e ZT). Só registrada no fingerprint.md"),
        ),
    ]


def scdm_labels() -> dict[str, str]:
    """The labels of μ and σ of SCDM, by field id (what "Preencha" names)."""
    return {
        SCDM_MU: _("μ do SCDM (scdm_mu, eV)"),
        SCDM_SIGMA: _("σ do SCDM (scdm_sigma, eV)"),
    }


def projection_fields() -> list[FormField]:
    """The choice of the initial projections, as radio buttons, and the fields of each: with SCDM its μ
    and σ (spec 126 R2, R3), with the orbitals of the PDOS their table (spec 142 R1, R2), all in the
    ``padrao`` mode: the choice is the protocol's. The PDOS folder may turn the third choice off
    (``CalcType.field_data``)."""
    labels = scdm_labels()
    with_scdm = ((PROJECTIONS, (SCDM,)),)
    hint = _("vazio = calculado da pasta de PDOS")
    return [
        FormField(
            PROJECTIONS,
            _("Projeções iniciais"),
            "choice",
            RANDOM,
            group=WIN,
            choices=PROJECTION_CHOICES,
            standard=True,
            depends_on=(PDOS_DIR,),
            radio=True,
            tooltip=_(
                "Aleatórias: o bloco projections só com random. SCDM: o pw2wannier90.x tira as "
                "projeções iniciais da matriz densidade. Orbitais da PDOS: uma linha por espécie com "
                "os orbitais que a PDOS mostra na janela externa, depois do random. As janelas "
                "continuam"
            ),
        ),
        FormField(
            PDOS_ORBITALS,
            _("Orbitais da PDOS na janela externa"),
            "table",
            None,
            group=WIN,
            standard=True,
            shown_when=((PROJECTIONS, (PDOS,)),),
            auto=True,
            tooltip=_(
                "Uma espécie entra com um orbital quando algum átomo dela o tem com 1 % ou mais dos "
                "estados da janela externa. Funções: 2l+1 vezes os átomos da espécie, como o Wannier90 "
                "as põe"
            ),
        ),
        FormField(
            SCDM_MU,
            labels[SCDM_MU],
            "float",
            None,
            group=WIN,
            standard=True,
            shown_when=with_scdm,
            hint=hint,
            auto=True,
            tooltip=_(
                "scdm_mu: o centro da erfc que pesa os estados no SCDM, na escala dos autovalores e das "
                "janelas (não relativo ao E_F). Regra de Vitale: μ_fit - 3 σ_fit, do ajuste de "
                "½ erfc((ε - μ_fit)/σ_fit) às projetabilidades do projwfc.x da pasta de PDOS"
            ),
        ),
        FormField(
            SCDM_SIGMA,
            labels[SCDM_SIGMA],
            "float",
            None,
            group=WIN,
            standard=True,
            shown_when=with_scdm,
            hint=hint,
            auto=True,
            tooltip=_(
                "scdm_sigma: a largura da erfc, maior que zero. Regra de Vitale: σ_fit. A regra vale "
                "só quando o NSCF da PDOS chega aos estados de projetabilidade baixa"
            ),
        ),
    ]


def win_fields(scf: ScfInfo) -> list[FormField]:
    """The folders, then the keys of the ``.win`` the user's protocol sets (``num_bands`` follows
    ``nbnd``), then the initial projections."""
    found = periodicity(scf.crystal) if scf.crystal is not None else BULK
    return [
        *folder_fields(),
        FormField(
            BOLTZ_2D_DIR,
            _("Direção não periódica (boltz_2d_dir)"),
            "choice",
            found.direction,
            group=WIN,
            choices=BOLTZ_DIRECTIONS,
            standard=True,
            tooltip=_(
                "boltz_2d_dir: a direção cartesiana em que o sistema não é periódico (x, y ou z num "
                "slab; no num bulk). O BoltzWann inverte só o bloco 2×2 das outras duas ao calcular o "
                "Seebeck. O padrão sai do vácuo da estrutura do SCF"
            ),
        ),
        FormField(
            BULK_SCF,
            _("SCF do bulk"),
            "scf_file",
            group=WIN,
            standard=True,
            shown_when=((BOLTZ_2D_DIR, ("x", "y", "z")),),
            source_key="bulk_scf",
            tooltip=_(
                "A estrutura do bulk para a correção de superfície dos gráficos; vazio = o input do "
                "pw.x da pasta do thermo_pw. Só registrado no fingerprint.md"
            ),
        ),
        FormField(
            BOLTZ_KMESH,
            _("Malha do BoltzWann (kmesh)"),
            "text",
            default_boltz_kmesh(found),
            group=WIN,
            tooltip=_(
                "kmesh: a malha em que o BoltzWann interpola as bandas, ao longo dos vetores "
                "recíprocos: l m n, ou um só número para m m m. Com vácuo, 1 no eixo do vácuo"
            ),
        ),
        FormField(
            NUM_WANN,
            num_wann_label(),
            "int",
            None,
            group=WIN,
            standard=True,
            hint=_("vazio = contado na pasta de PDOS"),
            auto=True,
            tooltip=_(
                "num_wann: o número de funções de Wannier, de 1 a num_bands (o nbnd do NSCF). Com a "
                "pasta de PDOS, a soma dos orbitais com 1 % ou mais dos estados da janela externa"
            ),
        ),
        FormField(
            KPATH,
            _("Caminho das bandas (kpoint_path)"),
            "kpath",
            None,
            group=WIN,
            standard=True,
            hint=_("Vazio = o caminho da pasta de bandas: editar o fixa"),
            auto=True,
            tooltip=_(
                "kpoint_path: o caminho em que o wannier90.x interpola as bandas (bands_plot = true). "
                "Cada trecho entre dois pontos vira uma linha; um salto (X|U) não. Escreva uma linha por "
                "ponto, como no K_POINTS crystal_b: k1 k2 k3, pontos até o próximo e ! rótulo"
            ),
        ),
        *_energy_fields(scf),
        *projection_fields(),
    ]
