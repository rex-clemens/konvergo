"""Option B : gorges, perçage axial, filetage."""

import math
import random

import pytest

from konvergo.cad import cad_available
from konvergo.turning.part import AxialHole, Groove, Section, Stock, Thread, TurnedPart
from konvergo.turning.planner import PlanError, plan_turning
from konvergo.turning.post import IsoFanucLathe
from konvergo.turning.simulate import simulate

MACHINE = "tour-2axes-generique"


def full_part():
    return TurnedPart([Section(20, 28, 1.5), Section(30, 32, 1.0, "h7"), Section(38, 20, 0.5)], True,
                      grooves=[Groove(40, 4, 25)], holes=[AxialHole(8, 20)], threads=[Thread(1, 2.5, 20)])


def run(part, stock, session, material="C45"):
    plan = plan_turning(part, stock, material, MACHINE, session.library, session.formulas, 10)
    program = IsoFanucLathe().render(plan, 1, "t")
    rep = simulate(program, part, stock, plan.diameters, plan.tools_by_position(), plan.home)
    return plan, program, rep


def test_full_part_gamme_program_and_simulation(session):
    plan, program, rep = run(full_part(), Stock(40, 120, 1.0), session)
    assert [op.tool_id for op in plan.operations] == ["T01", "T05", "T01", "T02", "T04", "T06", "T03"]
    assert rep.ok, rep.errors
    assert any("Perçage Ø8 conforme" in c for c in rep.checks)
    assert any("gorges comprises" in c for c in rep.checks)
    assert rep.notes  # le G76 est signalé comme non simulé


def test_g76_uses_iso_thread_geometry(session):
    _, program, _ = run(full_part(), Stock(40, 120, 1.0), session)
    g76 = [l for l in program.splitlines() if l.startswith("G76")]
    assert g76[0] == "G76 P020060 Q50 R0.050"
    assert g76[1].startswith("G76 X16.933 Z-20.000 R0 P1533 ")  # d3 = d - 1,2268 P ; h3 = 0,6134 P
    assert g76[1].endswith("F2.500")


def test_volume_with_groove_and_hole_is_exact():
    part = TurnedPart([Section(30, 50)], grooves=[Groove(20, 5, 24)], holes=[AxialHole(10, 15, 180)])
    expected = math.pi * 15**2 * 50 - math.pi * (15**2 - 12**2) * 5 - math.pi * 5**2 * 15
    assert part.volume_mm3() == pytest.approx(expected)


@pytest.mark.skipif(not cad_available(), reason="OCP non installé")
def test_cad_matches_analytic_volume_with_all_features():
    from konvergo.cad import is_valid, turned_solid, volume

    part = full_part()
    solid = turned_solid(part)
    assert is_valid(solid)
    assert volume(solid) == pytest.approx(part.volume_mm3(), rel=1e-9)


@pytest.mark.parametrize("mutate, msg", [
    (lambda p: p.grooves.append(Groove(26, 4, 15)), "partie cylindrique"),       # à cheval sur 2 tronçons
    (lambda p: p.grooves.__setitem__(0, Groove(40, 1, 25)), "largeur de l'outil"),  # plus étroite que l'outil
    (lambda p: p.grooves.__setitem__(0, Groove(40, 4, 32)), "diamètre de fond"),
    (lambda p: p.holes.__setitem__(0, AxialHole(8, 79)), "trop grande"),
    (lambda p: p.holes.__setitem__(0, AxialHole(16, 10)), "paroi"),
    (lambda p: p.threads.__setitem__(0, Thread(1, 2.5, 30)), "partie cylindrique"),
    (lambda p: p.threads.__setitem__(0, Thread(5, 2.5, 10)), "n'existe pas"),
])
def test_invalid_features_are_explained(session, mutate, msg):
    part = full_part()
    mutate(part)
    with pytest.raises(PlanError) as exc:
        run(part, Stock(40, 120, 1.0), session)
    assert any(msg in e for e in exc.value.errors), exc.value.errors


def test_simulator_detects_drill_too_deep_and_groove_not_reached(session):
    part, stock = full_part(), Stock(40, 120, 1.0)
    plan, program, _ = run(part, stock, session)
    tools = plan.tools_by_position()

    def check(text):
        return simulate(text, part, stock, plan.diameters, tools, plan.home).errors

    final_drill = f"G01 X0.000 Z{-part.holes[0].total_depth:.3f}"
    assert final_drill in program
    deeper = program.replace(final_drill, f"G01 X0.000 Z{-part.holes[0].total_depth - 3:.3f}")
    assert any("foret" in e.lower() or "perçage" in e.lower() for e in check(deeper))

    shallow = program.replace("G01 X25.000", "G01 X27.000")
    assert any("restante" in e for e in check(shallow))


def test_random_parts_with_features_always_simulate_ok(session):
    """Test de propriété : 25 arbres aléatoires avec gorges et perçage."""
    rng = random.Random(7)
    done = 0
    while done < 25:
        n = rng.randint(1, 3)
        ds = sorted(round(rng.uniform(18, 46), 1) for _ in range(n))
        sections = [Section(d, round(rng.uniform(15, 30), 1), 0.5) for d in ds]
        part = TurnedPart(sections, parting_off=rng.random() < 0.7)
        if rng.random() < 0.6:
            part.holes.append(AxialHole(round(rng.uniform(4, ds[0] - 6), 1), round(rng.uniform(5, 12), 1)))
        i = rng.randrange(n)
        a, b = part.section_span(i)
        if b - a > 8:
            part.grooves.append(Groove(round(a + 2, 1), round(rng.uniform(2, min(6, b - a - 4)), 1),
                                       round(ds[i] - rng.uniform(2, 6), 1)))
        stock = Stock(50, part.total_length + 40, 1.0)
        try:
            _, _, rep = run(part, stock, session, rng.choice(["C45", "AlMg1SiCu"]))
        except PlanError:
            continue  # tirage invalide (paroi trop fine…) : refusé avec un message, c'est voulu
        assert rep.ok, (part, rep.errors)
        done += 1
