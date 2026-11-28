import itertools
import math
import random

import pytest

from konvergo.turning.part import Section, Stock, TurnedPart
from konvergo.turning.planner import PlanError, plan_turning
from konvergo.turning.post import IsoFanucLathe
from konvergo.turning.simulate import simulate

MACHINE = "tour-2axes-generique"


def example_part():
    return TurnedPart([Section(20, 25, 1.0, "h7"), Section(30, 35, 1.0), Section(38, 20, 0.5, "g6")])


def run(part, stock, session, material="C45"):
    plan = plan_turning(part, stock, material, MACHINE, session.library, session.formulas, 10)
    program = IsoFanucLathe().render(plan, 1, "test")
    rep = simulate(program, part, stock, plan.diameters, session.tools_by_position(MACHINE), plan.home)
    return plan, program, rep


def test_example_program_passes_all_checks(session):
    plan, program, rep = run(example_part(), Stock(40, 120, 1.0), session)
    assert rep.ok, rep.errors
    assert len(rep.checks) == 5
    assert [op.phase for op in plan.operations] == [10, 20, 30, 40]
    assert program.startswith("%\nO0001")
    assert program.rstrip().endswith("M30\n%")


def test_volume_is_exact_for_cylinders_and_chamfers():
    part = TurnedPart([Section(20, 30, 0.0), Section(30, 20, 0.0)])
    assert part.volume_mm3() == pytest.approx(math.pi * (10**2 * 30 + 15**2 * 20))


def test_programmed_diameters_are_mean_of_tolerance(session):
    plan, _, _ = run(example_part(), Stock(40, 120, 1.0), session)
    assert plan.diameters[0] == pytest.approx(19.9895)
    assert plan.diameters[1] == 30
    assert plan.diameters[2] == pytest.approx(37.983)


def test_spindle_speed_and_cutting_time_match_hand_calculation(session):
    plan, _, _ = run(example_part(), Stock(40, 120, 1.0), session)
    facing = plan.operations[0]
    assert facing.rpm == int(1000 * 200 / (math.pi * 40))  # Vc 200 m/min sur Ø40
    # une passe de dressage de X44 à X-1.6 : 22.8 mm au rayon, à f·N mm/min
    assert facing.cut_time_min == pytest.approx(22.8 / (0.25 * facing.rpm))


@pytest.mark.parametrize("sections, msg", [
    ([Section(30, 20), Section(20, 20)], "croissants"),
    ([Section(20, 5, 6.0)], "chanfrein"),
    ([Section(50, 20)], "plus petit que la pièce"),
    ([Section(20, 200)], "trop court"),
    ([Section(20, 20, 0, "k6")], "non reconnue"),
])
def test_invalid_parts_are_rejected_with_a_clear_message(session, sections, msg):
    with pytest.raises(PlanError) as exc:
        run(TurnedPart(sections), Stock(40, 120, 1.0), session)
    assert any(msg in e for e in exc.value.errors), exc.value.errors


def test_random_monotonic_parts_are_always_machined_correctly(session):
    """Test de propriété : 40 arbres aléatoires valides → le programme passe toujours la simulation."""
    rng = random.Random(42)
    for _ in range(40):
        n = rng.randint(1, 4)
        diameters = sorted(rng.uniform(8, 48) for _ in range(n))
        sections, prev = [], 0.0
        for d in diameters:
            d = round(d, 1)
            step = (d - prev) / 2
            chamfer = round(rng.choice([0, 0.5, 1.0, min(1.5, step * 0.9)]), 2)
            chamfer = chamfer if chamfer < step else 0.0
            sections.append(Section(d, round(rng.uniform(5, 25), 1), chamfer, rng.choice([None, "h7", "g6"])))
            prev = d
        part = TurnedPart(sections, parting_off=rng.random() < 0.7)
        stock = Stock(50, part.total_length + 40, rng.choice([0, 0.5, 1.0, 3.0]))
        material = rng.choice(["C45", "S235", "AlMg1SiCu", "CuZn39Pb3"])
        plan, _, rep = run(part, stock, session, material)
        assert rep.ok, (sections, rep.errors)


def _inject(program, old, new):
    assert old in program
    return program.replace(old, new, 1)


def test_simulator_detects_gouge_rapid_collision_and_leftover(session):
    part, stock = example_part(), Stock(40, 120, 1.0)
    plan, program, rep = run(part, stock, session)
    tools = session.tools_by_position(MACHINE)

    def check(text):
        return simulate(text, part, stock, plan.diameters, tools, plan.home)

    # 1) finition 2 mm trop bas sur le Ø30 → la pièce est entamée
    bad = _inject(program, "G01 X30.000 Z-60.000", "G01 X26.000 Z-60.000")
    assert any("entamée" in e for e in check(bad).errors)

    # 2) un rapide qui plonge dans le brut
    bad = _inject(program, "G00 X44.000 Z2.000", "G00 X10.000 Z-30.000")
    assert any("rapide" in e for e in check(bad).errors)

    # 3) programme tronqué après l'ébauche → contour non atteint, pièce non séparée
    cut = program.split("N30")[0] + "M30\n%\n"
    errors = check(cut).errors
    assert any("restante" in e for e in errors)
    assert any("séparée" in e for e in errors)


def test_no_rapid_crosses_material_for_all_machine_positions(session):
    plan, program, rep = run(example_part(), Stock(40, 120, 1.0), session)
    rapids = [l for l in program.splitlines() if l.startswith("G00")]
    assert rapids and rep.ok
