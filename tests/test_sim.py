"""Simulation : solveur T10 et études, validés contre des solutions analytiques."""

import math

import numpy as np
import pytest

from konvergo.cad import cad_available

pytest.importorskip("gmsh")
pytestmark = pytest.mark.skipif(not cad_available(), reason="OCP non installé")

from konvergo.cad import write_step  # noqa: E402
from konvergo.model import Feature, PartModel  # noqa: E402
from konvergo.model.build import build_model  # noqa: E402
from konvergo.sim import fea  # noqa: E402
from konvergo.sim.mesh import mesh_step  # noqa: E402
from konvergo.sim.study import StudyError, load_result, run_study, save_result, select_faces  # noqa: E402

STEEL = {"E": 210000, "nu": 0.3, "Re": 340, "k_th": 50}


@pytest.fixture(scope="module")
def beam_step(tmp_path_factory):
    r = build_model(PartModel({}, [Feature("box", "B", {"centered": False, "length": "100", "width": "10", "height": "10"})]))
    path = tmp_path_factory.mktemp("beam") / "beam.step"
    write_step(r.shape, path)
    return path


def test_shape_functions_partition_of_unity():
    for xi in fea.GAUSS:
        assert np.allclose(fea.shape_grad(xi).sum(axis=0), 0)  # Σ dNi = 0


def test_mesh_is_valid_and_volume_exact(beam_step):
    m = mesh_step(beam_step, 4)
    assert fea.check_mesh(m.nodes, m.tets) == pytest.approx(10000, rel=1e-9)
    assert len(select_faces(m, "xmin")) and len(select_faces(m, "xmax"))
    with pytest.raises(StudyError):
        select_faces(m, "trous")


def test_cantilever_matches_timoshenko_and_bending_stress(beam_step):
    E, nu, F, L, h = 210000, 0.3, 100.0, 100.0, 10.0
    I, G = h ** 4 / 12, E / (2 * (1 + nu))
    ref = F * L ** 3 / (3 * E * I) + F * L / ((5 / 6) * G * h * h)
    m = mesh_step(beam_step, 3)
    fixed = np.zeros((len(m.nodes), 3), dtype=bool)
    fixed[np.unique(select_faces(m, "xmin"))] = True
    tip_faces = select_faces(m, "xmax")
    res = fea.solve_static(m.nodes, m.tets, E, nu, fixed, fea.surface_force(m.nodes, tip_faces, [0, 0, -F]))
    tip = -res["u"][np.unique(tip_faces), 2].mean()
    assert tip == pytest.approx(ref, rel=0.02)
    sel = (np.abs(m.nodes[:, 0] - 50) < 2) & (m.nodes[:, 2] > h - 1e-6)
    assert res["stress"][sel, 0].mean() == pytest.approx(F * 50 * (h / 2) / I, rel=0.02)
    reaction = res["reaction"][fixed.any(axis=1)].sum(axis=0)
    assert reaction[2] == pytest.approx(F, rel=1e-9)  # équilibre


def test_thermal_slab_with_convection_is_exact(tmp_path):
    r = build_model(PartModel({}, [Feature("box", "B", {"centered": False, "length": "50", "width": "20", "height": "20"})]))
    write_step(r.shape, tmp_path / "s.step")
    study = {"type": "thermique", "mesh": {"size": 6, "auto_refine": False},
             "loads": [{"kind": "temperature", "target": "xmin", "values": {"T": 100}},
                       {"kind": "convection", "target": "xmax", "values": {"h": 200, "T_inf": 20}}]}
    res = run_study(tmp_path / "s.step", study, STEEL)
    k, h = 0.05, 200e-6
    q = 80 / (50 / k + 1 / h)  # W/mm²
    assert res.summary["T_min_C"] == pytest.approx(100 - q * 50 / k, rel=1e-6)
    assert res.summary["chaleur_evacuee_W"] == pytest.approx(q * 400, rel=1e-6)


def test_study_auto_refine_converges_and_saves(beam_step, tmp_path):
    study = {"type": "statique", "mesh": {"size": 0, "auto_refine": True, "tolerance": 3, "max_iter": 4},
             "loads": [{"kind": "encastrement", "target": "xmin", "values": {}},
                       {"kind": "force", "target": "xmax", "values": {"fz": -100}}]}
    res = run_study(beam_step, study, STEEL)
    assert res.converged and len(res.iterations) >= 2
    assert res.summary["reaction_N"][2] == pytest.approx(-100, rel=1e-6) or \
        res.summary["reaction_N"][2] == pytest.approx(100, rel=1e-6)
    save_result(res, tmp_path / "r")
    fields, meta = load_result(tmp_path / "r")
    assert fields["vm"].shape == (len(fields["nodes"]),)
    assert meta["converged"]


def test_study_errors_are_explained(beam_step):
    with pytest.raises(StudyError, match="encastrement"):
        run_study(beam_step, {"type": "statique", "mesh": {"size": 5, "auto_refine": False},
                              "loads": [{"kind": "force", "target": "xmax", "values": {"fz": -1}}]}, STEEL)
    with pytest.raises(StudyError, match="Cible inconnue"):
        run_study(beam_step, {"type": "statique", "mesh": {"size": 5, "auto_refine": False},
                              "loads": [{"kind": "encastrement", "target": "dessus", "values": {}}]}, STEEL)


def test_hole_target_finds_inner_cylinders(tmp_path):
    r = build_model(PartModel({}, [
        Feature("cylinder", "C", {"diameter": "60", "height": "10"}),
        Feature("hole", "T", {"positions": "0,0,10", "diameter": "20", "through": True}),
    ]))
    write_step(r.shape, tmp_path / "bague.step")
    m = mesh_step(tmp_path / "bague.step", 4)
    holes = select_faces(m, "trous")
    allcyl = select_faces(m, "cylindres")
    radii = np.linalg.norm(m.nodes[np.unique(holes)][:, :2], axis=1)
    assert np.allclose(radii, 10, atol=0.05)  # uniquement l'alésage Ø20, pas le Ø60 extérieur
    assert len(allcyl) > len(holes)
