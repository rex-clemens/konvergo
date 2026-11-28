import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QTableWidgetItem  # noqa: E402

from konvergo.gui.app import MainWindow  # noqa: E402
from konvergo.project import Project  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_window_opens_on_example_and_computes(app, session):
    win = MainWindow(session)
    assert win.result is not None and win.result.simulation.ok
    assert win.gamme_table.rowCount() == 4
    assert win.program_text.toPlainText().startswith("%")
    assert win.project.path is None  # l'exemple installé n'est jamais modifié


def test_invalid_input_shows_errors_instead_of_crashing(app, session):
    win = MainWindow(session)
    win.table.setItem(0, 0, QTableWidgetItem("abc"))
    win.compute()
    assert win.result is None
    assert "non numérique" in win.summary.toPlainText()
    win.table.setItem(0, 0, QTableWidgetItem("35"))  # plus grand que le tronçon suivant
    win.compute()
    assert win.result is None
    assert "croissants" in win.summary.toPlainText()


def test_save_writes_project_and_outputs(app, session, tmp_path):
    win = MainWindow(session)
    win.project.path = tmp_path / "p"
    win.save_project()
    assert Project.load(tmp_path / "p").name == win.project.name
    assert (tmp_path / "p" / "out" / "O0001.nc").exists()
    assert (tmp_path / "p" / "out" / "gamme.md").exists()
