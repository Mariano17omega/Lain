"""The queue popup as the redesign draws it (spec 137 R1): "Parar" and "Cancelar" written on the
buttons, the host and the icons of the header, and the footer with when the listing was fetched and
"Histórico". What the buttons do and when they are disabled is ``test_jobs_popup_history.py``'s and
``test_job_cancel_ui.py``'s. The cluster is the fakes of ``test_job_cancel_ui.py``: no network."""

from qe_studio.ui.widgets.cluster.jobs_popup import CANCEL
from test_job_cancel_ui import cluster, open_popup, window  # noqa: F401 (fixtures)
from test_jobs_popup_history import know, no_evaluation


def test_the_buttons_say_the_action(qtbot, window, monkeypatch):  # noqa: F811
    no_evaluation(monkeypatch)
    know(qtbot, window, ("24000", "Bands-kao-b"))
    popup = open_popup(qtbot, window)
    (stop,) = popup.stop_buttons
    assert stop.text() == "Parar" and stop.property("variant") == "danger"
    assert popup.cancel_buttons
    assert {button.text() for button in popup.cancel_buttons} == {"Cancelar"}
    assert all(button.property("variant") == "danger" for button in popup.cancel_buttons)
    width = popup.tree.header().sectionSize(CANCEL)  # the column fits the widest button
    assert all(b.sizeHint().width() < width for b in [stop, *popup.cancel_buttons])


def test_the_header_and_the_footer(qtbot, window):  # noqa: F811
    popup = open_popup(qtbot, window)
    qtbot.waitUntil(lambda: popup.updated.text().startswith("Atualizado às "), timeout=5000)
    assert popup.title.text() == "Fila do cluster"
    assert popup.host.text() == window.config.cluster.host
    seconds = window.config.cluster.jobs_poll_seconds
    assert popup.updated.text().endswith(f" · a cada {seconds} s")
    assert popup.refresh_button.toolTip() == "Atualizar"
    popup.close_button.click()
    assert not popup.isVisible()


def test_historico_in_the_footer_shows_the_history(qtbot, window):  # noqa: F811
    popup = open_popup(qtbot, window)
    assert not popup.history_button.isHidden()
    with qtbot.waitSignal(window.run_history.loaded, timeout=5000):
        popup.history_button.click()
    assert not popup.isVisible()
    assert window.panel_layout.left_shown("history")
