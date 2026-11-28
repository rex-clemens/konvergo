"""Fraisage 2,5 axes : gamme, programme, et simulateur indépendant qui détecte les fautes."""

import re

import pytest

from konvergo.cad import cad_available

pytest.importorskip("shapely")
pytestmark = pytest.mark.skipif(not cad_available(), reason="OCP non installé")

from konvergo.milling import MillingError, plan_milling, render_iso, simulate_milling, slice_at  # noqa: E402
from konvergo.model import Feature, PartModel  # noqa: E402
from konvergo.model.build import build_model  # noqa: E402

MILL = "fraiseuse-3axes-generique"


@pytest.fixture(scope="module")
def part():
    """Plaque 80×50×12 avec une poche 30×20 profonde de 5 et 2 trous Ø6 débouchants."""
    m = PartModel({}, [
        Feature("box", "Plaque", {"length": "80", "width": "50", "height": "12"}),
        Feature("extrude", "Poche", {"offset": "12", "sketch": "rect cx=0 cy=0 w=30 h=20", "distance": "5",
                                     "direction": "inverse", "op": "enlèvement"}),
        Feature("hole", "Trous", {"positions": "-30,15,12; 30,-15,12", "diameter": "6", "through": True}),
    ])
    return build_model(m).shape


@pytest.fixture(scope="module")
def planned(part):
    from konvergo.session import Session

    s = Session.create(include_user=False)
    plan = plan_milling(part, "AlMg1SiCu", MILL, s.library, s.formulas, 5)
    return plan, render_iso(plan, 10, "test")


def test_slices_are_exact(part):
    assert slice_at(part, 6).area == pytest.approx(80 * 50 - 2 * 3.1416 * 9, rel=1e-3)
    assert slice_at(part, 10).area == pytest.approx(80 * 50 - 30 * 20 - 2 * 3.1416 * 9, rel=1e-3)


def test_gamme_has_all_operations_and_holes_are_drilled(planned):
    plan, program = planned
    names = [op.name for op in plan.operations]
    assert names[0].startswith("Surfaçage") and "Ébauche" in names[1] and "Finition" in names[2]
    assert any("Perçage Ø6" in n for n in names)
    assert len(plan.holes) == 2
    assert "G83" in program and program.rstrip().endswith("M30\n%")
    assert plan.costs["cycle_min"] > 0


def test_program_passes_independent_simulation(part, planned):
    plan, program = planned
    rep = simulate_milling(program, part, plan)
    assert rep.ok, rep.errors
    assert len(rep.checks) == 3


def test_simulator_detects_gouge_rapid_and_leftover(part, planned):
    plan, program = planned
    lines = program.splitlines()
    # 1) une passe d'ébauche descendue 2 mm trop bas au niveau du fond de poche (Z7)
    idx = next(i for i, l in enumerate(lines) if re.match(r"G01 X\S+ Y\S+ Z7\.000", l))
    bad = lines.copy()
    bad[idx] = bad[idx].replace("Z7.000", "Z5.000")
    for k in range(idx + 1, min(idx + 40, len(bad))):
        if bad[k].startswith("G01") and "Z7.000" in bad[k]:
            bad[k] = bad[k].replace("Z7.000", "Z5.000")
    assert any("entamée" in e for e in simulate_milling("\n".join(bad), part, plan).errors)
    # 2) un rapide qui plonge dans le brut
    j = next(i for i, l in enumerate(lines) if l.startswith("G00") and "Z" in l and "G43" not in l)
    rapid = lines[:j + 1] + ["G00 X0.000 Y0.000 Z2.000"] + lines[j + 1:]
    assert any("rapide" in e for e in simulate_milling("\n".join(rapid), part, plan).errors)
    # 3) programme arrêté après le surfaçage : matière restante
    cut = program.split("N20")[0] + "M30\n%\n"
    assert any("restante" in e for e in simulate_milling(cut, part, plan).errors)


def test_lathe_machine_is_refused(part):
    from konvergo.session import Session

    s = Session.create(include_user=False)
    with pytest.raises(MillingError, match="fraiseuse"):
        plan_milling(part, "C45", "tour-2axes-generique", s.library, s.formulas)
