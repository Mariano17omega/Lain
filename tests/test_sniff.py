import os

import numpy as np
import pytest

from qe_studio.core import sniff as sniff_module
from qe_studio.core.qe.summary.scan import Scanner
from qe_studio.core.sniff import FileKind, SniffCache, looks_like_input
from synthetic import make_gnu, make_long_header_pw

from conftest import FIXTURES, copy_fixture

# pp.x's stdout as QE 7.3 writes it (``postproc.f90:299`` names the program ``POST-PROC``, with a
# hyphen). There is no real 7.x pp.x output among the fixtures, so the lines are written by hand.
PP_BANNER = "\n     Program POST-PROC v.7.3 starts on  9Nov2026 at 10: 2:31 \n\n"
PP_BODY = "     Calling punch_plot, plot_num =   0\n     Writing data to be plotted to file si.rho.dat\n\n"
PP_CLOCK = "     POST-PROC    :      0.15s CPU      0.15s WALL\n\n\n"
PP_END = (
    "   This run was terminated on:  10: 2:32   9Nov2026            \n\n"
    "=------------------------------------------------------------------------------=\n"
    "   JOB DONE.\n"
    "=------------------------------------------------------------------------------=\n"
)
PP_OUTPUT = PP_BANNER + PP_BODY + PP_CLOCK + PP_END


@pytest.mark.parametrize(
    ("rel", "kind", "calculation"),
    [
        ("al_bands/al.scf.in", FileKind.PW_IN, "scf"),
        ("al_bands/al.scf.out", FileKind.PW_OUT, "scf"),
        ("al_bands/al.band.in", FileKind.PW_IN, "bands"),
        ("al_bands/al.band.out", FileKind.PW_OUT, "bands"),
        ("al_bands/bands.in", FileKind.BANDSX_IN, None),
        ("al_bands/bands.out", FileKind.BANDSX_OUT, None),
        ("al_bands/bands.dat", FileKind.FILBAND, None),
        ("al_bands/bands.dat.gnu", FileKind.GNU_DATA, None),
        ("al_pdos_flat/al.nscf.out", FileKind.PW_OUT, "nscf"),
        ("al_pdos_flat/al.projwfc.in", FileKind.PROJWFC_IN, None),
        ("al_pdos_flat/al.projwfc.out", FileKind.PROJWFC_OUT, None),
        ("al_pdos_flat/pdos.dat.pdos_tot", FileKind.PDOS_TOT, None),
        ("al_pdos_flat/pdos.dat.pdos_atm#1(Al)_wfc#1(s)", FileKind.PDOS_ATM, None),
        ("qe731_ni_spin_pdos/ni.pdos.out", FileKind.PROJWFC_OUT, None),
        ("si_relax/si.rel.out", FileKind.PW_OUT, "relax"),
    ],
)
def test_fixture_kinds(rel, kind, calculation):
    result = SniffCache().sniff(FIXTURES / rel)
    assert result.kind is kind
    assert result.calculation == calculation


def test_band_data_shapes():
    cache = SniffCache()
    assert cache.sniff(FIXTURES / "al_bands/bands.dat.gnu").shape == (16, 91)
    assert cache.sniff(FIXTURES / "al_bands/bands.dat").shape == (16, 91)
    bandsx = cache.sniff(FIXTURES / "al_bands/bands.out").bandsx
    assert bandsx.gnu_name == "bands.dat.gnu"


def test_big_gnu_is_detected_without_loading_it(tmp_path, monkeypatch):
    """Spec 14 R5.1: no size limit, and the sniff streams instead of ``loadtxt``."""
    path = tmp_path / "bands.dat.gnu"
    shape = make_gnu(path, mb=80)
    assert path.stat().st_size > 80 * 2**20

    def no_loadtxt(*args, **kwargs):
        raise AssertionError("the sniff must not loadtxt a .gnu")

    monkeypatch.setattr(np, "loadtxt", no_loadtxt)
    result = SniffCache().sniff(path)
    assert result.kind is FileKind.GNU_DATA
    assert result.shape == shape


def test_big_output_with_a_long_header(tmp_path):
    """Spec 14 R5.2: above 16 MB the facts printed once come from a 256 KB head."""
    path = make_long_header_pw(tmp_path / "scf.out", mb=20, header_kb=100)
    assert path.stat().st_size > 16 * 2**20
    pw = SniffCache().sniff(path).pw
    assert pw is not None
    assert pw.n_kpoints == 47 and pw.n_electrons == 3.0
    assert pw.calculation == "scf" and pw.fermi == 8.0584 and pw.job_done


def test_head_and_tail_are_cut_at_line_ends(tmp_path, monkeypatch):
    """A line split by the head or tail boundary is dropped, never read in part."""
    monkeypatch.setattr(sniff_module, "FULL_READ_LIMIT", 0)
    monkeypatch.setattr(sniff_module, "PW_HEAD_BYTES", 60)
    monkeypatch.setattr(sniff_module, "PW_TAIL_BYTES", 70)
    path = tmp_path / "scf.out"
    path.write_text(
        "     Program PWSCF v.7.3.1 starts on\n"
        "     number of k points=  123\n"  # crosses byte 60: dropped from the head
        + "     filler line\n" * 20
        + "     the Fermi energy is    12.3456 ev\n"  # crosses the tail start: dropped
        + "     Self-consistent Calculation\n   JOB DONE.\n"
    )
    pw = SniffCache().sniff(path).pw
    assert pw is not None
    assert pw.version == "7.3.1" and pw.n_kpoints is None and pw.fermi is None
    assert pw.job_done


def test_unknown_files(tmp_path):
    cache = SniffCache()
    script = tmp_path / "plot.gnu"
    script.write_text('set term png\nplot "x" u 1:2 w l\n')
    binary = tmp_path / "al.wfc1"
    binary.write_bytes(b"\x00\x01\x02" * 100)
    empty = tmp_path / "job.o12345"
    empty.write_text("")
    image = tmp_path / "bands.png"
    image.write_bytes(b"\x89PNG")
    for path in (script, binary, empty, image):
        assert cache.sniff(path).kind is FileKind.UNKNOWN


def test_kresolved_pdos_warns(tmp_path):
    path = tmp_path / "si.k.pdos_atm#1(Si)_wfc#1(s)"
    path.write_text("# ik    E (eV)  ldos(E)   pdos(E)\n 1 -5.0 0.1 0.1\n")
    result = SniffCache().sniff(path)
    assert result.kind is FileKind.PDOS_ATM
    assert any("resolvida em k" in w for w in result.warnings)


def test_incomplete_run_warns(tmp_path):
    path = tmp_path / "scf.out"
    path.write_text("     Program PWSCF v.7.1 starts on\n     Self-consistent Calculation\n")
    result = SniffCache().sniff(path)
    assert result.calculation == "scf"
    assert result.job_done is False
    assert result.warnings


def test_cache_invalidates_on_change(tmp_path):
    cache = SniffCache()
    path = tmp_path / "x.in"
    path.write_text("&control\n calculation='scf'\n/\n")
    assert cache.sniff(path).calculation == "scf"
    path.write_text("&control\n calculation='bands'\n/\n&system\n/\n")
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10**9))
    assert cache.sniff(path).calculation == "bands"


def test_plot_settings_files_are_never_read(tmp_path, monkeypatch):
    from qe_studio.core import sniff as sniff_module
    from qe_studio.core.calculations.bands import BandsParams
    from qe_studio.core.detection import detect_folder
    from qe_studio.core.plotting.plot_file import write_plot_file

    from conftest import copy_fixture

    folder = copy_fixture("al_bands", tmp_path)
    before = [r.badge for r in detect_folder(folder, sniff=SniffCache().sniff)]
    path = write_plot_file(folder, "bands", BandsParams())

    def no_reading(*_args, **_kwargs):
        raise AssertionError("a .plot file must not be read by the sniffer")

    monkeypatch.setattr(sniff_module, "_read_head", no_reading)
    assert sniff_module.sniff(path).kind is FileKind.UNKNOWN
    monkeypatch.undo()
    assert [r.badge for r in detect_folder(folder, sniff=SniffCache().sniff)] == before


@pytest.mark.parametrize(
    ("rel", "expected"),
    [
        ("al_bands/al.scf.in", True),
        ("al_bands/bands.in", True),
        ("al_pdos_flat/al.projwfc.in", True),
        ("al_bands/al.scf.out", False),
        # bands.x filband: its head is ` &plot nbnd=…, nks=… /`, which is not an input.
        ("al_bands/bands.dat", False),
        ("al_bands/bands.dat.gnu", False),
        ("al_pdos_flat/pdos.dat.pdos_tot", False),
    ],
)
def test_looks_like_input_on_fixtures(rel, expected):
    assert looks_like_input(FIXTURES / rel) is expected


def test_looks_like_input_accepts_a_pp_input_and_refuses_a_filband(tmp_path):
    """Spec 29 R5.2: pp.x's `&INPUTPP` + `&PLOT` is an input, the bands.x `&plot nbnd=…` head is not."""
    pp = tmp_path / "pp_Al_charge.in"
    pp.write_text("&INPUTPP\nprefix = 'Al',\nplot_num = 0\n/\n&PLOT\nnfile = 1,\niflag = 3\n/\n")
    filband = tmp_path / "band"
    filband.write_text(" &plot nbnd=   8, nks=  60 /\n  0.0 0.0 0.0\n")
    assert looks_like_input(pp)
    assert not looks_like_input(filband)
    # L-01: pp.x inputs have a kind (spec 29 R5.3 left them UNKNOWN). Only `&INPUTPP` decides: a
    # bare `&PLOT` is also what a chdens-only input looks like, and stays unrecognised.
    sniffed = SniffCache().sniff(pp)
    assert (sniffed.kind, sniffed.program, sniffed.calculation) == (FileKind.PP_IN, "pp", None)
    plot_only = tmp_path / "plot_only.in"
    plot_only.write_text("&PLOT\nnfile = 1,\niflag = 3\n/\n")
    assert SniffCache().sniff(plot_only).kind is FileKind.UNKNOWN


def test_a_pp_output_is_recognised(tmp_path):
    """L-01: the banner's ``POST-PROC`` has a hyphen, which the program regex used to refuse."""
    done = tmp_path / "pp_Si_charge.out"
    done.write_text(PP_OUTPUT)
    sniffed = SniffCache().sniff(done)
    assert (sniffed.kind, sniffed.program, sniffed.job_done) == (FileKind.PP_OUT, "POST-PROC", True)
    assert sniffed.is_output and sniffed.warnings == () and sniffed.pw is None
    cut = tmp_path / "cut.out"
    cut.write_text(PP_BANNER + PP_BODY)
    unfinished = SniffCache().sniff(cut)
    assert (unfinished.kind, unfinished.job_done) == (FileKind.PP_OUT, False)
    assert unfinished.warnings


@pytest.mark.parametrize("program", ["PWSCF", "BANDS", "PROJWFC", "DOS", "POST-PROC"])
def test_the_banner_regexes_of_sniff_and_summary_agree(program):
    """The program name is read twice (``sniff`` and the summary scanner): one class of characters."""
    line = f"     Program {program} v.7.3.1 starts on  3Jan2025 at  9:46:28 \n"
    match = sniff_module._PROGRAM.search(line)
    assert match is not None and match.group(1) == program
    scanner = Scanner()
    scanner.feed(1, line)
    assert scanner.facts.program == program


def test_looks_like_input_rescues_what_sniff_gives_up_on(tmp_path):
    # ASE raises on a quote before the `=`: sniff says UNKNOWN, the viewer still shows an input.
    broken = tmp_path / "broken.in"
    broken.write_text("&control\n pre'fix = 'x'\n/\n&system\n/\n")
    assert SniffCache().sniff(broken).kind is FileKind.UNKNOWN
    assert looks_like_input(broken)
    odd_suffix = tmp_path / "si.pw"
    odd_suffix.write_text("&control\n/\n")
    assert looks_like_input(odd_suffix)


def test_looks_like_input_refuses_look_alikes(tmp_path):
    page = tmp_path / "page.html"
    page.write_text("&nbsp; not an input\n")
    binary = tmp_path / "blob"
    binary.write_bytes(b"&control\n\x00\x01")
    notes = tmp_path / "notes.txt"
    notes.write_text("just words\n! total energy\n")
    assert not looks_like_input(page)
    assert not looks_like_input(binary)
    assert not looks_like_input(notes)
    assert not looks_like_input(tmp_path / "missing.in")


def test_a_file_that_breaks_a_parser_is_unknown_and_logged_once(tmp_path, monkeypatch, caplog):
    """One odd file must not zero its folder (spec 27-8 R5): it is UNKNOWN, cached as such."""
    from qe_studio.core.detection import detect_folder

    def broken(head, tail):
        raise ValueError("saída estranha")

    folder = copy_fixture("al_bands", tmp_path)
    monkeypatch.setattr(sniff_module, "parse_pw_output", broken)
    cache = SniffCache()
    with caplog.at_level("ERROR", logger=sniff_module.__name__):
        results = detect_folder(folder, sniff=cache.sniff)
        assert cache.sniff(folder / "al.scf.out").kind is FileKind.UNKNOWN
        assert cache.sniff(folder / "al.band.out").kind is FileKind.UNKNOWN
    assert [r.kind for r in results] == ["bands"]  # the .gnu and the bands.x files still count
    logged = [r.getMessage() for r in caplog.records]
    assert sorted(logged) == [f"sniff failed: {folder / n}" for n in ("al.band.out", "al.scf.out")]
    assert cache.sniff(folder / "bands.dat.gnu").kind is FileKind.GNU_DATA


def test_a_cancelled_sniff_is_not_swallowed(tmp_path, monkeypatch):
    from qe_studio.core import cancel

    def cancelled(head, tail):
        raise cancel.Cancelled

    path = tmp_path / "a.out"
    path.write_text("     Program PWSCF v.7.3.1 starts on  1Jan2025\n")
    monkeypatch.setattr(sniff_module, "parse_pw_output", cancelled)
    with pytest.raises(cancel.Cancelled):
        SniffCache().sniff(path)


# -- thermo_pw and Wannier90 (spec 107) --------------------------------------------------------
W90 = "qe71_ilite_wannier"
THERMO = "qe71_ilite_thermo"
THERMO_BANNER = "\n     Program THERMO_PW v.7.1 starts on 24Nov2026 at 10: 2:31 \n\n"


@pytest.mark.parametrize(
    ("rel", "kind", "program", "calculation"),
    [
        (f"{W90}/ilite.pw2wan.in", FileKind.PW2WAN_IN, "pw2wannier90", None),
        (f"{THERMO}/thermo_control", FileKind.THERMO_IN, "thermo", None),
        (f"{THERMO}/scf.in", FileKind.PW_IN, "pw", "relax"),
        (f"{THERMO}/scf-base.in", FileKind.PW_IN, "pw", "scf"),
        (f"{W90}/ilite.win", FileKind.W90_WIN, None, None),
        (f"{W90}/ilite_seebeck.dat", FileKind.BOLTZ_DATA, None, None),
    ],
)
def test_thermo_pw_and_wannier90_kinds(rel, kind, program, calculation):
    sniffed = SniffCache().sniff(FIXTURES / rel)
    assert (sniffed.kind, sniffed.program, sniffed.calculation) == (kind, program, calculation)
    assert not sniffed.has_run_state and sniffed.job_done is None


@pytest.mark.parametrize(
    "key", ["seedname = 'si'", "wan_mode = 'standalone'", "write_unk = .true."]
)
def test_a_key_of_its_own_makes_an_inputpp_pw2wannier90(tmp_path, key):
    """Spec 107 R1.4: one such key decides, even next to pp.x's ``plot_num``."""
    path = tmp_path / "x.in"
    path.write_text(f"&inputpp\n prefix = 'si'\n plot_num = 0\n {key}\n/\n")
    assert SniffCache().sniff(path).kind is FileKind.PW2WAN_IN


@pytest.mark.parametrize(
    ("name", "kind"), [("ilite.wout", FileKind.W90_OUT), ("ilite.wpout", FileKind.POSTW90_OUT)]
)
def test_wannier90_outputs_report_their_run(tmp_path, name, kind):
    done = SniffCache().sniff(FIXTURES / W90 / name)
    assert (done.kind, done.job_done, done.warnings) == (kind, True, ())
    assert done.has_run_state and not done.is_output  # no QE summary for them
    text = (FIXTURES / W90 / name).read_text()
    cut = tmp_path / name
    cut.write_text(text[: text.index("TIMING INFORMATION")])
    unfinished = SniffCache().sniff(cut)
    assert (unfinished.kind, unfinished.job_done) == (kind, False)
    assert unfinished.warnings == ('execução incompleta (sem "All done")',)


@pytest.mark.parametrize("lines", [100, 4000], ids=["small", "above the read limit"])
def test_wannier90_end_is_read_from_the_tail(tmp_path, lines):
    banner = "             |                   WANNIER90                       |\n"
    filler = (" Cycle: 1 " + "." * 90 + "\n") * lines
    path = tmp_path / "x.wout"
    path.write_text(banner + filler + " All done: wannier90 exiting\n")
    assert SniffCache().sniff(path).job_done is True


def test_a_preprocessing_run_of_wannier90_is_finished(tmp_path):
    banner = "             |                   WANNIER90                       |\n"
    end = "\n Exiting... ilite.nnkp written.\n"
    path = tmp_path / "x.wout"
    path.write_text(banner + end)
    assert SniffCache().sniff(path).job_done is True
    path = tmp_path / "x.wpout"  # postw90.x never writes it: only its own end counts
    path.write_text(banner + " *------- POSTW90 -------*\n" + end)
    assert SniffCache().sniff(path).job_done is False


@pytest.mark.parametrize(
    ("end", "done"), [("   JOB DONE.\n", True), ("", False)], ids=["done", "cut"]
)
def test_a_thermo_pw_output(tmp_path, end, done):
    path = tmp_path / "scf-thermo.out"
    path.write_text(THERMO_BANNER + "     Computing the elastic constants\n" + end)
    sniffed = SniffCache().sniff(path)
    assert (sniffed.kind, sniffed.program) == (FileKind.THERMO_OUT, "THERMO_PW")
    assert sniffed.is_output and sniffed.job_done is done


@pytest.mark.parametrize(
    "text",
    [
        "num_wann 10\nbegin projections\nrandom\nend projections\n",
        "  NUM_WANN : 4\n  Begin Unit_Cell_Cart\n",
        "num_wann = XXX\nbegin kpoints\n",  # a template still to be filled in
    ],
)
def test_win_spellings(tmp_path, text):
    path = tmp_path / "x.win"
    path.write_text(text)
    assert SniffCache().sniff(path).kind is FileKind.W90_WIN


@pytest.mark.parametrize(
    "text",
    [
        "num_wann = 4\nnum_bands = 8\n",  # no block
        "begin kpoints\n0 0 0\nend kpoints\n",  # no num_wann
        "! num_wann = 4\n# begin kpoints\nbegin kpoints\n",
        "num_wann = 4\n!begin kpoints\n",
        "num_wann is the number of functions\nbegin kpoints\n",
    ],
)
def test_not_a_win(tmp_path, text):
    path = tmp_path / "notes.txt"
    path.write_text(text)
    assert SniffCache().sniff(path).kind is FileKind.UNKNOWN
