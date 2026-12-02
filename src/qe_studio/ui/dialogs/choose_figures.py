"""The dialog "Quais gráficos?" (spec 114 R4.3): with ``plot.ask_figures: true``, which figures of a
calculation with several (Wannier90) "Gerar gráfico" opens.

A checkbox per figure; one that cannot open (a folder it needs is missing) is unchecked and disabled,
the reason in its tooltip. Interface only: the caller says what is checked first (the last choice) and
keeps the answer. Modal: read after ``exec()``, then ``deleteLater()``.
"""

from __future__ import annotations

from collections.abc import Collection

from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...i18n import _
from ..widgets.common import set_variant


class ChooseFiguresDialog(QDialog):
    def __init__(
        self,
        figures: list[tuple[str, str, str]],
        checked: Collection[str],
        parent: QWidget | None = None,
    ):
        """``figures``: (kind, name, reason it cannot open or "") in order; ``checked``: the kinds
        checked first."""
        super().__init__(parent)
        self.setWindowTitle(_("Quais gráficos?"))
        self.setModal(True)  # no WA_DeleteOnClose: the answer is read after ``exec``
        self.chosen: list[str] | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(set_variant(QLabel(_("Quais gráficos abrir?")), "dialogTitle"))
        self.boxes: dict[str, QCheckBox] = {}
        for kind, name, reason in figures:
            box = QCheckBox(name)
            box.setChecked(not reason and kind in checked)
            box.setEnabled(not reason)
            box.setToolTip(reason)
            box.toggled.connect(self._update)
            layout.addWidget(box)
            self.boxes[kind] = box
        row = QHBoxLayout()
        for text, state in ((_("Todos"), True), (_("Nenhum"), False)):
            button = QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _c=False, on=state: self._set_all(on))
            row.addWidget(button)
        row.addStretch(1)
        cancel = QPushButton(_("Cancelar"))
        cancel.clicked.connect(self.reject)
        self.plot_button = set_variant(QPushButton(_("Plotar")), "primary")
        self.plot_button.setDefault(True)
        self.plot_button.clicked.connect(self._plot)
        row.addWidget(cancel)
        row.addWidget(self.plot_button)
        layout.addLayout(row)
        self._update()

    def _set_all(self, on: bool) -> None:
        for box in self.boxes.values():
            if box.isEnabled():
                box.setChecked(on)

    def _update(self) -> None:
        self.plot_button.setEnabled(any(box.isChecked() for box in self.boxes.values()))

    def _plot(self) -> None:
        self.chosen = [kind for kind, box in self.boxes.items() if box.isChecked()]
        self.accept()


def ask_figures(
    parent: QWidget, figures: list[tuple[str, str, str]], checked: Collection[str]
) -> list[str] | None:
    """The kinds to open, in order; None for "Cancelar"."""
    dialog = ChooseFiguresDialog(figures, checked, parent)
    dialog.exec()
    chosen = dialog.chosen
    dialog.deleteLater()
    return chosen
