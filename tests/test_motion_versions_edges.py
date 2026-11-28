import math
import shutil

import numpy as np
import pytest

from konvergo.motion import MechanismError, four_bar, slider_crank, solve, to_csv


def test_slider_crank_matches_analytic_formulas():
    r, l, rpm = 30.0, 100.0, 600.0
    m = slider_crank(r, l, 0.0, rpm)
    w = rpm * 2 * math.pi / 60
    th = m.theta
    lam = r / l
    x_ref = r * np.cos(th) + np.sqrt(l ** 2 - (r * np.sin(th)) ** 2)
    v_ref = -r * w * (np.sin(th) + lam * np.sin(2 * th) / (2 * np.sqrt(1 - (lam * np.sin(th)) ** 2)))
    assert np.allclose(m.outputs["Position du piston"], x_ref)
    assert np.allclose(m.outputs["Vitesse du piston"], v_ref, rtol=1e-4, atol=1e-2)
    assert m.info["course_mm"] == pytest.approx(2 * r)
    # accélération au point mort haut : r ω² (1 + λ)
    assert abs(m.outputs["Accélération du piston"][0]) == pytest.approx(r * w ** 2 * (1 + lam), rel=1e-4)
    # la bielle garde sa longueur
    assert np.allclose(np.linalg.norm(m.joints["B"] - m.joints["A"], axis=1), l)


def test_offset_slider_crank_stroke_is_longer_than_2r():
    m = slider_crank(30, 100, 10, 600)
    expected = math.sqrt((100 + 30) ** 2 - 10 ** 2) - math.sqrt((100 - 30) ** 2 - 10 ** 2)
    assert m.info["course_mm"] == pytest.approx(expected, rel=1e-4)


def test_four_bar_keeps_link_lengths_and_checks_grashof():
    a, b, c, d = 25, 80, 60, 70
    m = four_bar(a, b, c, d, 60)
    J = m.joints
    for (p, q, L) in (("O", "A", a), ("A", "B", b), ("B", "D", c), ("O", "D", d)):
        assert np.allclose(np.linalg.norm(J[q] - J[p], axis=1), L)
    assert 0 < m.info["transmission_min_deg"] < m.info["transmission_max_deg"] < 180
    with pytest.raises(MechanismError, match="Grashof"):
        four_bar(50, 30, 40, 100)


def test_invalid_mechanism_is_explained_and_csv_export():
    with pytest.raises(MechanismError, match="trop courte"):
        slider_crank(50, 40)
    csv = to_csv(solve({"type": "bielle-manivelle", "params": {"r": 20, "l": 80}}))
    assert csv.splitlines()[0].startswith("temps_s;angle_manivelle_deg")
    assert len(csv.splitlines()) == 721


def test_versions_save_list_diff_restore(tmp_path):
    from konvergo.paths import data_dir
    from konvergo.project import Project
    from konvergo.versions import diff, list_versions, restore, save_version

    shutil.copytree(data_dir() / "examples" / "arbre-etage", tmp_path / "p")
    p = Project.load(tmp_path / "p")
    v1 = save_version(p, "Version initiale")
    p.part.sections[0].diameter = 22
    p.save()
    assert '"diameter": 22' in diff(p, v1)
    restored = restore(p, v1)
    assert restored.part.sections[0].diameter == 20
    assert Project.load(tmp_path / "p").part.sections[0].diameter == 20
    msgs = [v.message for v in list_versions(restored)]
    assert "Version initiale" in msgs and any("Avant restauration" in m for m in msgs)


@pytest.mark.skipif(not __import__("konvergo.cad", fromlist=["cad_available"]).cad_available(), reason="OCP")
def test_manual_edge_selection_by_midpoint():
    from konvergo.model import Feature, PartModel
    from konvergo.model.build import build_model

    box = [Feature("box", "B", {"centered": False, "length": "100", "width": "60", "height": "20"})]
    # une seule arête verticale (x=100, y=60), désignée par son milieu (100, 60, 10)
    r = build_model(PartModel({}, box + [Feature("fillet", "C", {"radius": "5", "edges": "sélection manuelle",
                                                                 "picked": "100,60,10"})]))
    assert r.ok
    assert r.volume_mm3 == pytest.approx(100 * 60 * 20 - (1 - math.pi / 4) * 25 * 20, rel=1e-6)
    r = build_model(PartModel({}, box + [Feature("fillet", "C", {"radius": "5", "edges": "sélection manuelle",
                                                                 "picked": "300,300,300"})]))
    assert "introuvable" in r.log[1].message



def test_versions_never_overwrite_each_other_even_at_same_instant(tmp_path, monkeypatch):
    import datetime as dt

    from konvergo.paths import data_dir
    from konvergo.project import Project
    from konvergo import versions

    shutil.copytree(data_dir() / "examples" / "arbre-etage", tmp_path / "p")
    p = Project.load(tmp_path / "p")
    frozen = dt.datetime(2026, 11, 28, 12, 0, 0, 0)

    class FixedDateTime(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return frozen

    monkeypatch.setattr(versions._dt, "datetime", FixedDateTime)  # horloge bloquée : même instant
    v1 = versions.save_version(p, "A")
    p.part.sections[0].diameter = 22
    p.save()
    restored = versions.restore(p, v1)  # enregistre « Avant restauration » au même instant
    assert restored.part.sections[0].diameter == 20
    assert len(versions.list_versions(restored)) == 2
