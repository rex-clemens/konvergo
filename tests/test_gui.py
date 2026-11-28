import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from konvergo.gui.app import MainWindow  # noqa: E402
from konvergo.gui.dialogs import MaterialDialog  # noqa: E402
from konvergo.library import Library  # noqa: E402
from konvergo.model.document import PartModel  # noqa: E402
from konvergo.project import Calculation, Project  # noqa: E402
from konvergo.turning.part import Stock, TurnedPart  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def turning_project(tmp_path):
    p = Project("Ma pièce", "C45", "tour-2axes-generique", Stock(40, 120, 1.0), TurnedPart([]), quantity=1)
    p.save(tmp_path / "ma-piece")
    return p


@pytest.fixture
def part_project(tmp_path):
    p = Project("Mon support", "S235", "tour-2axes-generique", Stock(0, 0, 0), TurnedPart([]),
                kind="part", model=PartModel())
    p.save(tmp_path / "support")
    return p


def test_starts_without_document_like_a_windows_app(app, session):
    win = MainWindow(session)
    assert win.project is None and win.stack.currentIndex() == 0
    menus = [a.text().replace("&", "") for a in win.menuBar().actions()]
    assert menus == ["Fichier", "Édition", "Affichage", "Insertion", "Outils", "Aide"]
    assert not win.actions_["save"].isEnabled()


def test_build_turned_part_from_scratch_with_all_features(app, session, turning_project):
    win = MainWindow(session)
    win.open_path(turning_project.path)
    assert win.result is None                     # pièce vide
    win.add_section()                             # Ø20
    win.add_section()                             # Ø26
    win.add_groove()
    win.add_hole()
    win.add_thread()
    win.refresh()
    p = win.project.part
    assert len(p.sections) == 2 and p.grooves and p.holes and p.threads
    assert win.result is not None and win.result.simulation.ok, win.result and win.result.simulation.errors
    assert win.viewer._mesh is not None
    phases = [op.name for op in win.result.plan.operations]
    assert any("Gorges" in n for n in phases) and any("Filetage" in n for n in phases)
    assert win._find_item(("groove", 0)) is not None


def test_model_part_from_scratch_insert_edit_and_errors(app, session, part_project):
    win = MainWindow(session)
    win.open_path(part_project.path)
    assert win.actions_["feat:box"].isEnabled() and not win.actions_["t:section"].isEnabled()
    win.insert_feature("box")
    win.refresh()
    v_box = win.result.model.volume_mm3
    win.insert_feature("hole")                     # placé au centre du dessus du bloc
    win.refresh()
    assert win.result.model.ok and win.result.model.volume_mm3 < v_box
    # une valeur invalide : l'erreur est montrée sans planter, puis corrigée
    win.project.model.features[1].params["diameter"] = "diametre_inconnu"
    win.refresh()
    assert not win.result.model.log[1].ok
    assert win.messages.topLevelItemCount() >= 1
    win.project.model.params["diametre_inconnu"] = "6"
    win.refresh()
    assert win.result.model.ok
    # réordonner et désactiver
    win.tree.setCurrentItem(win._find_item(("feature", 1)))
    win.toggle_suppress()
    win.refresh()
    assert win.result.model.log[1].suppressed
    assert win.result.model.volume_mm3 == pytest.approx(v_box)


def test_results_follow_every_change(app, session):
    """Régression : changer la matière doit changer les résultats (plus de résultats périmés)."""
    win = MainWindow(session)
    win.open_example("arbre-etage")
    cost = win.result.plan.costs["unit_cost"]
    win.project.material = "AlMg1SiCu"
    win.refresh()
    assert win.result.plan.material_id == "AlMg1SiCu"
    assert win.result.plan.costs["unit_cost"] != cost


def test_proofs_follow_the_part(app, session):
    win = MainWindow(session)
    win.open_example("arbre-etage")
    win.proofs.set_calculations([Calculation("Torsion", "rdm.contrainte_torsion_arbre",
                                             {"T": 50000, "d": "part.sections[0].diameter"}, 40)])
    win._proofs_changed()
    win.refresh()
    assert win.result.calculations[0].ok
    win.project.part.sections[0].diameter = 16
    win.refresh()
    assert not win.result.calculations[0].ok


def test_invalid_turning_shows_errors_in_messages(app, session):
    win = MainWindow(session)
    win.open_example("arbre-etage")
    win.project.part.sections[0].diameter = 35
    win.refresh()
    assert win.result is None
    texts = [win.messages.topLevelItem(i).text(1) for i in range(win.messages.topLevelItemCount())]
    assert any("croître" in t for t in texts)


def test_save_writes_outputs_for_both_kinds(app, session, turning_project, part_project):
    win = MainWindow(session)
    win.open_path(turning_project.path)
    win.add_section()
    assert win.save_project()
    assert (turning_project.path / "out" / "O0001.nc").exists()
    win.open_path(part_project.path)
    win.insert_feature("box")
    assert win.save_project()
    assert (part_project.path / "out" / "piece.step").exists()
    assert len(Project.load(part_project.path).model.features) == 1


def test_personal_material_is_saved_and_usable(app, isolated_home):
    dlg = MaterialDialog(Library.load())
    dlg.key_edit.setText("MonInox")
    dlg.name.setText("Inox 304L perso")
    dlg._save()
    assert Library.load().material("MonInox")["name"] == "Inox 304L perso"
