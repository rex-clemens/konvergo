import os

import pytest

pytest.importorskip("PySide6")
if not os.environ.get("KONVERGO_GL_TESTS"):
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


def needs_real_gl(app):
    """Le rendu OpenGL hors écran plante (violation d'accès) sur la plateforme « offscreen » des tests."""
    if app.platformName() == "offscreen":
        pytest.skip("rendu OpenGL testé dans un vrai contexte graphique (KONVERGO_GL_TESTS=1)")


def show(app, win):
    win.show()
    for _ in range(5):
        app.processEvents()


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
    assert menus == ["Fichier", "Édition", "Affichage", "Insertion", "Ateliers", "Outils", "Aide"]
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


# ---------------------------------------------------------------- ateliers
def test_workbenches_switch_toolbars(app, session, part_project):
    win = MainWindow(session)
    win.open_path(part_project.path)
    for key in ("maillage", "simulation", "mouvement", "studio", "conception"):
        win.set_workbench(key)
        assert win.workbench == key
        assert win.actions_[f"wb:{key}"].isChecked()
    win.set_workbench("simulation")
    texts = [a.text() for a in win.insert_tb.actions()]
    assert any("statique" in t for t in texts)


def test_simulation_runs_in_separate_process_and_shows_results(app, session):
    pytest.importorskip("gmsh")
    win = MainWindow(session)
    win.open_example("platine")
    win.project.studies[0]["mesh"] = {"size": 12, "auto_refine": False}
    win.tree.setCurrentItem(win._find_item(("study", 0)))
    win.run_selected_study()
    win.wait_worker()
    assert 0 in win.sim_results
    assert win.viewer.mode == "result"
    assert "Von Mises maximal" in win.sim_text.toPlainText()


def test_mesh_preview(app, session):
    pytest.importorskip("gmsh")
    win = MainWindow(session)
    win.open_example("arbre-etage")
    win.mesh_now()
    win.wait_worker()
    assert win.mesh_preview is not None and win.viewer.mode == "mesh"


def test_mechanism_animation_plot_and_gif(app, session, tmp_path):
    win = MainWindow(session)
    win.open_example("arbre-etage")
    win.new_mechanism("bielle-manivelle")
    assert win._motion is not None and win.viewer.mode == "mechanism"
    win.toggle_play()
    win._anim_step()
    win.toggle_play()
    assert win.plot_choice.count() == 4
    needs_real_gl(app)
    show(app, win)
    gif = win.record_gif(str(tmp_path / "m.gif"), frames=6, size=(160, 120))
    assert gif.exists() and gif.stat().st_size > 0


def test_studio_photo(app, session, tmp_path):
    win = MainWindow(session)
    win.open_example("platine")
    win.set_workbench("studio")
    win.studio["resolution"] = "1280 × 720"
    needs_real_gl(app)
    show(app, win)
    path = win.take_photo(str(tmp_path / "photo.png"))
    from PySide6.QtGui import QImage

    assert QImage(str(path)).width() == 1280


def test_versions_from_the_window(app, session, part_project):
    from konvergo.versions import list_versions, restore

    win = MainWindow(session)
    win.open_path(part_project.path)
    win.insert_feature("box")
    win.save_project()
    from konvergo.versions import save_version

    v = save_version(win.project, "un bloc")
    win.project.model.features.clear()
    win.save_project()
    restored = restore(win.project, v)
    win._set_project(restored)
    assert len(win.project.model.features) == 1
    assert len(list_versions(win.project)) == 2


def test_edge_picking_through_the_feature_editor(app, session, part_project):
    from konvergo.gui.properties import FeatureEditor
    from konvergo.model.features import FEATURE_TYPES

    win = MainWindow(session)
    win.open_path(part_project.path)
    win.insert_feature("box", {"centered": False, "length": "100", "width": "60", "height": "20"})
    win.insert_feature("fillet", {"radius": "5", "edges": "sélection manuelle", "picked": ""})
    feat = win.project.model.features[1]
    ed = FeatureEditor(feat, FEATURE_TYPES["fillet"])
    win._pick_edges(True, ed, 1)
    assert win.viewer.pick_mode and win.viewer._pick_edges
    ed.toggle_point((100.0, 60.0, 10.0))  # comme un clic sur l'arête verticale du coin
    win._pick_edges(False, ed, 1)
    win.refresh()
    assert win.result.model.ok
    assert win.result.model.volume_mm3 < 100 * 60 * 20


def test_render_without_gl_context_raises_instead_of_crashing(app, session):
    win = MainWindow(session)  # jamais affichée : pas de contexte OpenGL
    win.open_example("platine")
    with pytest.raises(RuntimeError, match="pas affichée"):
        win.viewer.render_rgb(64, 64)


def test_milling_from_the_methods_workbench(app, session):
    pytest.importorskip("shapely")
    win = MainWindow(session)
    win.open_example("platine")
    win.set_workbench("methodes")
    win.run_milling()
    assert win.mill_result is not None and win.mill_result.simulation.ok, win.mill_result.simulation.errors
    assert win.gamme_table.rowCount() >= 4 and "G83" in win.program_text.toPlainText()
    assert win.viewer._paths  # trajectoires affichées sur la pièce


def test_server_room_study_from_the_window(app, session, part_project):
    win = MainWindow(session)
    win.open_path(part_project.path)
    win.new_study("salle")
    st = win.project.studies[-1]
    assert st["type"] == "salle" and st["confinement"] == "aucun"
    st.update({"cellule": 0.15, "duree": 30, "taux_soufflage": 0.8})
    idx = len(win.project.studies) - 1
    win.tree.setCurrentItem(win._find_item(("study", idx)))
    win.run_selected_study()  # sans pièce : l'étude de salle n'en a pas besoin
    win.wait_worker()
    assert idx in win.sim_results
    assert win.viewer.mode == "result"
    overlay = win.viewer._overlay
    assert len(overlay) > 10  # lignes de courant + contours des baies
    text = win.sim_text.toPlainText()
    assert "RCI haut" in text and "ASHRAE" in text
