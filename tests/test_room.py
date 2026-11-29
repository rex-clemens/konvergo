"""Aéraulique des locaux : validation (de Vahl Davis), salle de serveurs, intégration au projet."""

import json
import shutil

import numpy as np
import pytest

from konvergo import room


# ------------------------------------------------------------------ validation : cavité chauffée
@pytest.mark.parametrize("Ra, n, nu_ref, u_ref, v_ref, tol", [
    (1e3, 24, 1.118, 3.649, 3.697, 0.01),   # de Vahl Davis (1983), solution de référence
    (1e4, 32, 2.243, 16.178, 19.617, 0.015),
])
def test_de_vahl_davis(Ra, n, nu_ref, u_ref, v_ref, tol):
    r = room.heated_cavity(Ra, n)
    assert r["nusselt"] == pytest.approx(nu_ref, rel=tol)
    assert r["nu_chaud"] == pytest.approx(r["nu_froid"], rel=1e-3)  # chaleur entrante = sortante
    assert r["u_max"] == pytest.approx(u_ref, rel=0.02)
    assert r["v_max"] == pytest.approx(v_ref, rel=0.02)


# ------------------------------------------------------------------ salle de serveurs
COARSE = {"cellule": 0.15, "duree": 60}


@pytest.fixture(scope="module")
def under_supplied():
    return room.run_server_room({**COARSE, "taux_soufflage": 0.8})


@pytest.fixture(scope="module")
def well_supplied():
    return room.run_server_room({**COARSE, "taux_soufflage": 1.3})


def test_energy_balance(under_supplied, well_supplied):
    for res in (under_supplied, well_supplied):
        assert abs(res["summary"]["bilan_energie_pct"]) < 2.0  # puissance des baies = ṁ·cp·ΔT de l'air


def test_under_supply_recirculates(under_supplied, well_supplied):
    bad, good = under_supplied["summary"], well_supplied["summary"]
    assert bad["RTI_pct"] > 110            # air chaud qui revient aux aspirations
    assert bad["T_aspiration_max_C"] > room.ASHRAE_REC[1]
    assert bad["RCI_HI_pct"] < good["RCI_HI_pct"]
    assert any("ASHRAE" in w for w in under_supplied["warnings"])
    assert good["RTI_pct"] < 100           # excédent de soufflage : contournement des baies
    assert good["T_aspiration_max_C"] < room.ASHRAE_REC[1]
    assert not good["T_aspiration_max_C"] < good["T_soufflage_C"] - 0.05  # pas de sous-oscillation


def test_cold_aisle_containment_reduces_recirculation(under_supplied):
    contained = room.run_server_room({**COARSE, "taux_soufflage": 0.8, "confinement": "allée froide"})
    assert contained["summary"]["RCI_HI_pct"] > under_supplied["summary"]["RCI_HI_pct"] + 10


def test_power_drives_temperature_rise(well_supplied):
    s = well_supplied["summary"]
    lay = room.room_layout({**COARSE, "taux_soufflage": 1.3})
    # échauffement global = P / (ρ cp Q_soufflé)
    dT = lay["P_m"] / (room.AIR["rho"] * room.AIR["cp"] * s["debit_souffle_m3_s_par_m"])
    assert s["T_reprise_C"] - s["T_soufflage_C"] == pytest.approx(dT, rel=0.03)


def test_streamlines_stay_in_air(well_supplied):
    r = well_supplied
    lines = room.streamlines(r["x"], r["y"], r["u"], r["v"], r["solid"])
    assert len(lines) > 10
    L, H = r["x"][-1] + 0.075, r["y"][-1] + 0.075
    for ln in lines:
        assert ln[:, 0].min() >= 0 and ln[:, 0].max() <= L and ln[:, 1].min() >= 0 and ln[:, 1].max() <= H


@pytest.mark.parametrize("bad, msg", [
    ({"longueur_salle": 3.0}, "trop étroite"),
    ({"hauteur_baie": 2.95}, "plafond"),
    ({"confinement": "total"}, "Confinement inconnu"),
    ({"cellule": 0.005}, "trop fine"),
    ({"taux_soufflage": "beaucoup"}, "invalide"),
])
def test_layout_errors(bad, msg):
    with pytest.raises(room.RoomError, match=msg):
        room.room_layout({**COARSE, **bad})


def test_closed_zone_is_reported():
    solid = np.zeros((10, 10), dtype=bool)
    solid[:, 5] = True  # mur complet : deux zones sans communication
    with pytest.raises(room.RoomError, match="zones"):
        room.solve_room(10, 10, 0.1, solid, nu=1e-5, alpha=1e-5, t_end=0.1)


# ------------------------------------------------------------------ intégration projet / CLI
def test_project_study_and_cli(tmp_path, session, capsys):
    from konvergo.cli import main
    from konvergo.paths import data_dir
    from konvergo.pipeline import run_project_study
    from konvergo.project import Project

    shutil.copytree(data_dir() / "examples" / "platine", tmp_path / "p")
    proj = Project.load(tmp_path / "p")
    proj.studies = [{"name": "Salle", "type": "salle", **room.ROOM_DEFAULTS, **COARSE, "taux_soufflage": 1.2}]
    proj.save()
    res = run_project_study(proj, session, 0)
    assert res["summary"]["confinement"] == "aucun"
    room.save_room(res, tmp_path / "r")
    meta = json.loads((tmp_path / "r" / "resultat.json").read_text(encoding="utf-8"))
    assert meta["kind"] == "salle"
    data = np.load(tmp_path / "r" / "resultat_cfd.npz")
    assert {"u", "v", "racks", "temperature"} <= set(data.files)
    assert main(["sim", str(tmp_path / "p")]) == 0
    assert "RCI_HI_pct" in capsys.readouterr().out
    assert (tmp_path / "p" / "out" / "simulation" / "etude-1" / "resultat_cfd.npz").exists()


# ------------------------------------------------------------------ références (JRC, règlement 2024/1364, OCP)
def test_liquid_cooling_share():
    st = {**COARSE, "puissance_baie_kW": 40.0, "part_liquide": 0.75, "T_eau_entree": 32.0, "delta_T_eau": 10.0}
    res = room.run_server_room(st)
    s = res["summary"]
    lay = room.room_layout(st)
    assert s["puissance_liquide_kW_par_m"] == pytest.approx(0.75 * s["puissance_IT_kW_par_m"])
    assert s["puissance_air_kW_par_m"] == pytest.approx(0.25 * s["puissance_IT_kW_par_m"])
    # Q = ṁ·cp·ΔT côté eau
    q = s["puissance_liquide_kW_par_m"] * 1000 / (room.WATER["rho"] * room.WATER["cp"] * 10.0)
    assert s["debit_eau_L_min_par_m"] == pytest.approx(q * 60000)
    assert s["T_chaleur_fatale_C"] == pytest.approx(42.0)
    assert lay["q_rack"] == pytest.approx(room.room_layout({**st, "part_liquide": 0.0})["q_rack"] / 4)
    assert abs(s["bilan_energie_pct"]) < 2.0  # bilan sur la part évacuée par l'air
    assert any(b["pratique"] == "5.6.1" and b["statut"] == "ok" for b in res["bonnes_pratiques"])


def test_best_practices_flag_problems(under_supplied, well_supplied):
    bad = {b["pratique"]: b for b in under_supplied["bonnes_pratiques"]}
    assert bad["5.1.12"]["statut"] == "à améliorer" and "recircule" in bad["5.1.12"]["detail"]
    good = {b["pratique"]: b for b in well_supplied["bonnes_pratiques"]}
    assert good["5.1.12"]["statut"] == "à améliorer" and "contourne" in good["5.1.12"]["detail"]  # 130 % : trop
    assert good["5.3.1"]["statut"] == "à améliorer"  # air à 18 °C : marge pour relever le soufflage
    hot = room.run_server_room({**COARSE, "puissance_baie_kW": 40.0})
    assert {b["pratique"]: b for b in hot["bonnes_pratiques"]}["5.6.1"]["statut"] == "à améliorer"


def test_ashrae_class_changes_allowable_limit(under_supplied):
    a1 = under_supplied["summary"]
    a4 = room.run_server_room({**COARSE, "taux_soufflage": 0.8, "classe_ashrae": "A4"})["summary"]
    assert a4["RCI_HI_pct"] > a1["RCI_HI_pct"]  # même salle, limite admissible plus haute
    with pytest.raises(room.RoomError, match="Classe ASHRAE"):
        room.run_server_room({**COARSE, "classe_ashrae": "Z9"})
    with pytest.raises(room.RoomError, match="liquide"):
        room.room_layout({**COARSE, "part_liquide": 1.0})
