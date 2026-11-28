"""Option A : modeleur 3D par fonctions."""

import math
import shutil

import pytest

from konvergo.cad import cad_available

pytestmark = pytest.mark.skipif(not cad_available(), reason="OCP non installé")

from konvergo.model import Feature, PartModel  # noqa: E402
from konvergo.model.build import build_model  # noqa: E402
from konvergo.model.document import ParamError  # noqa: E402


def test_params_are_evaluated_in_order_and_errors_are_clear():
    m = PartModel({"L": "120", "e": "L / 10", "r": "sqrt(e) * 2"})
    v = m.evaluate_params()
    assert v["e"] == 12 and v["r"] == pytest.approx(2 * math.sqrt(12))
    with pytest.raises(ParamError, match="inconnu"):
        PartModel({"a": "b + 1"}).evaluate_params()
    with pytest.raises(ParamError):
        PartModel({"x": "__import__('os')"}).evaluate_params()


def test_box_with_corner_holes_exact_volume():
    m = PartModel({"L": "120", "l": "80", "e": "15", "a": "12"}, [
        Feature("box", "S", {"length": "L", "width": "l", "height": "e"}),
        Feature("hole", "T", {"positions": "L/2-a,l/2-a,e; -(L/2-a),l/2-a,e; L/2-a,-(l/2-a),e; -(L/2-a),-(l/2-a),e",
                              "diameter": "8.5", "through": True}),
    ])
    r = build_model(m)
    assert r.ok
    assert r.volume_mm3 == pytest.approx(120 * 80 * 15 - 4 * math.pi * 4.25**2 * 15, rel=1e-9)


def test_circular_pattern_and_blind_hole_with_drill_point():
    flange = build_model(PartModel({}, [
        Feature("cylinder", "D", {"diameter": "100", "height": "10"}),
        Feature("hole", "T", {"positions": "35,0,10", "diameter": "6", "through": True,
                              "pattern_count": 6, "pattern_center": "0,0,0"}),
    ]))
    assert flange.volume_mm3 == pytest.approx(math.pi * 50**2 * 10 - 6 * math.pi * 9 * 10, rel=1e-9)
    blind = build_model(PartModel({}, [
        Feature("box", "B", {"length": "50", "width": "50", "height": "30"}),
        Feature("hole", "H", {"positions": "0,0,30", "diameter": "10", "through": False, "depth": "12"}),
    ]))
    tip = 5 / math.tan(math.radians(59))
    assert blind.volume_mm3 == pytest.approx(50 * 50 * 30 - math.pi * 25 * 12 - math.pi * 25 * tip / 3, rel=1e-9)


def test_extrude_with_inner_contour_pocket_and_revolve():
    r = build_model(PartModel({}, [
        Feature("extrude", "Tube", {"sketch": "circle cx=0 cy=0 d=40\n- circle cx=0 cy=0 d=20", "distance": "30"}),
    ]))
    assert r.volume_mm3 == pytest.approx(math.pi * (20**2 - 10**2) * 30, rel=1e-9)
    r = build_model(PartModel({}, [
        Feature("box", "B", {"length": "100", "width": "60", "height": "20"}),
        Feature("extrude", "Poche", {"offset": "20", "sketch": "rect cx=0 cy=0 w=40 h=20", "distance": "5",
                                     "direction": "inverse", "op": "enlèvement"}),
    ]))
    assert r.volume_mm3 == pytest.approx(100 * 60 * 20 - 40 * 20 * 5, rel=1e-9)
    r = build_model(PartModel({}, [
        Feature("revolve", "Bague", {"plane": "XZ", "sketch": "poly 10,0 20,0 20,15 10,15", "axis": "Z"}),
    ]))
    assert r.volume_mm3 == pytest.approx(math.pi * (20**2 - 10**2) * 15, rel=1e-6)


def test_fillet_and_chamfer_match_hand_calculation():
    r = build_model(PartModel({}, [
        Feature("box", "B", {"length": "100", "width": "60", "height": "20"}),
        Feature("fillet", "C", {"radius": "5", "edges": "verticales (parallèles à Z)"}),
    ]))
    assert r.volume_mm3 == pytest.approx(100 * 60 * 20 - 4 * (1 - math.pi / 4) * 25 * 20, rel=1e-6)
    r = build_model(PartModel({}, [
        Feature("box", "B", {"length": "100", "width": "60", "height": "20"}),
        Feature("chamfer", "Ch", {"distance": "2", "edges": "face du dessus"}),
    ]))
    # 4 arêtes du dessus chanfreinées à 45° : prismes triangulaires + coins
    removed = 2 * 2 / 2 * (2 * 100 + 2 * 60) - 4 * (2**3) / 3
    assert r.volume_mm3 == pytest.approx(100 * 60 * 20 - removed, rel=1e-3)


def test_failing_feature_is_isolated_and_reported():
    r = build_model(PartModel({}, [
        Feature("box", "B", {"length": "50", "width": "50", "height": "10"}),
        Feature("fillet", "Trop gros", {"radius": "400", "edges": "toutes"}),
        Feature("hole", "T", {"positions": "0,0,10", "diameter": "10", "through": True}),
        Feature("cylinder", "Désactivé", {"diameter": "10", "height": "50"}, suppressed=True),
    ]))
    assert [s.ok for s in r.log] == [True, False, True, True]
    assert r.log[3].suppressed
    assert r.volume_mm3 == pytest.approx(50 * 50 * 10 - math.pi * 25 * 10, rel=1e-9)
    assert not r.ok


def test_cut_without_body_and_bad_sketch_are_explained():
    r = build_model(PartModel({}, [Feature("extrude", "P", {"sketch": "rect cx=0 cy=0 w=10 h=10", "op": "enlèvement"})]))
    assert "Rien à enlever" in r.log[0].message
    r = build_model(PartModel({}, [Feature("extrude", "P", {"sketch": "triangle 1 2 3"})]))
    assert "inconnu" in r.log[0].message


def test_step_import_roundtrip(tmp_path):
    from konvergo.cad import write_step

    base = build_model(PartModel({}, [Feature("box", "B", {"length": "40", "width": "30", "height": "20"})]))
    write_step(base.shape, tmp_path / "brut.step")
    r = build_model(PartModel({}, [
        Feature("import_step", "Import", {"file": "brut.step"}),
        Feature("hole", "T", {"positions": "0,0,20", "diameter": "10", "through": True}),
    ]), base_dir=tmp_path)
    assert r.ok
    assert r.volume_mm3 == pytest.approx(40 * 30 * 20 - math.pi * 25 * 20, rel=1e-9)


def test_part_project_build_writes_step_and_proofs(tmp_path, session):
    from konvergo.paths import data_dir
    from konvergo.pipeline import build_part
    from konvergo.project import Project

    shutil.copytree(data_dir() / "examples" / "platine", tmp_path / "p")
    project = Project.load(tmp_path / "p")
    assert project.kind == "part"
    r = build_part(project, session)
    assert r.ok, [s.message for s in r.model.log]
    assert r.files["step"].exists()
    assert r.calculations[1].inputs["x"] == pytest.approx(r.mass_kg)
    again = Project.load(tmp_path / "p")
    assert again.to_dict() == project.to_dict()
