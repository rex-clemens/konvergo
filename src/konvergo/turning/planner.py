"""Bureau des méthodes, tournage : gamme, trajectoires, temps et coûts.

La gamme produite pour une première opération d'arbre étagé :
  10 Dressage de la face (outil d'ébauche)
  20 Chariotage d'ébauche par passes longitudinales (type cycle G71, écrit
     en clair pour être lisible et portable d'une commande à l'autre)
  30 Finition du contour à la cote moyenne des tolérances
  40 Tronçonnage (si demandé)

Simplifications assumées de cette version (voir docs/02-architecture.md) :
- vitesse de rotation constante par opération (G97), calculée sur le plus
  grand diamètre usiné : sûr, mais Vc baisse sur les petits diamètres ;
- pas de compensation de rayon d'outil (G41/G42) : sur les chanfreins,
  l'erreur de forme est de l'ordre de 0,3 × rayon de bec ;
- temps rapides calculés sans accélérations (sous-estimation de 5 à 15 %).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from konvergo.formulas import FormulaLibrary
from konvergo.library import Library
from konvergo.tolerances import Tolerance
from konvergo.turning.part import Point, Stock, TurnedPart


class PlanError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("\n".join(errors))
        self.errors = errors


@dataclass
class Move:
    rapid: bool
    x: float  # diamètre
    z: float


@dataclass
class Operation:
    phase: int
    name: str
    tool_id: str
    tool: dict
    rpm: int
    feed: float  # mm/tr
    vc: float  # m/min effective sur le diamètre de référence
    ref_diameter: float
    moves: list[Move] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    cut_length: float = 0.0
    cut_time_min: float = 0.0
    rapid_time_min: float = 0.0
    power_kw: float | None = None

    @property
    def time_min(self) -> float:
        return self.cut_time_min + self.rapid_time_min


@dataclass
class Plan:
    part: TurnedPart
    stock: Stock
    material_id: str
    material: dict
    machine_id: str
    machine: dict
    quantity: int
    diameters: list[float]  # diamètres programmés
    tolerances: list[Tolerance | None]
    operations: list[Operation] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    tool_changes: int = 0
    costs: dict = field(default_factory=dict)
    finish_roughness_um: float | None = None

    @property
    def home(self) -> tuple[float, float]:
        h = self.machine["home"]
        return float(h["x"]), float(h["z"])

    @property
    def cycle_time_min(self) -> float:
        return sum(op.time_min for op in self.operations) + self.tool_changes * self.machine.get("tool_change_s", 0) / 60

    def profile(self) -> list[Point]:
        return self.part.outer_profile(self.diameters)


def plan_turning(part: TurnedPart, stock: Stock, material_id: str, machine_id: str,
                 library: Library, formulas: FormulaLibrary, quantity: int = 1) -> Plan:
    mat = library.material(material_id)
    mach = library.machine(machine_id)
    turret = mach["turret"]
    tools = {role: (tid, library.tool(tid)) for role, tid in turret.items()}
    parting_w = float(tools["parting"][1].get("width", 3.0)) if part.parting_off else 0.0

    errors = part.validate(stock, float(mach.get("min_grip", 0)), parting_w, library.iso286)
    if errors:
        raise PlanError(errors)
    if quantity < 1:
        raise PlanError(["La quantité doit être au moins 1."])

    ds = part.programmed_diameters(library.iso286)
    plan = Plan(part, stock, material_id, mat, machine_id, mach, quantity, ds, part.tolerances(library.iso286))
    for t in plan.tolerances:
        if t:
            plan.warnings.append(f"{t.label()} : programmé à la cote moyenne Ø{t.mean:.4f}.")

    D0 = stock.diameter
    s = stock.face_allowance
    L = part.total_length
    cl = float(mach.get("safe_clearance", 2.0))
    hx, hz = plan.home
    x_out = D0 + 2 * cl
    turning = mat["turning"]
    rough, fin, prt = turning["rough"], turning["finish"], turning["parting"]

    def spindle(vc: float, d: float, label: str) -> tuple[int, float]:
        n = formulas.evaluate("usinage.vitesse_rotation", Vc=vc, D=d)
        nmax = float(mach["max_rpm"])
        if n > nmax:
            plan.warnings.append(f"{label} : N limité à {nmax:g} tr/min (calculé {n:.0f}).")
            n = nmax
        n = int(n)
        return n, formulas.evaluate("usinage.vitesse_coupe", D=d, N=n)

    def go_home(moves: list[Move], z_now: float) -> None:
        moves.append(Move(True, hx, z_now))
        moves.append(Move(True, hx, hz))

    # --- 10 Dressage --------------------------------------------------------
    tid, tool = tools["rough"]
    rpm, vc = spindle(rough["vc"], D0, "Dressage")
    op = Operation(10, "Dressage de la face", tid, tool, rpm, rough["f"], vc, D0)
    n_face = max(1, math.ceil(s / rough["ap"] - 1e-9)) if s > 0 else 1
    over_center = -2 * float(tool.get("nose_radius", 0.4))
    op.moves.append(Move(True, x_out, hz))
    for k in range(1, n_face + 1):
        zk = s - k * s / n_face
        op.moves += [Move(True, x_out, zk), Move(False, over_center, zk),
                     Move(True, over_center, zk + cl), Move(True, x_out, zk + cl)]
    go_home(op.moves, cl)
    op.notes.append(f"{n_face} passe(s), surépaisseur {s:g} mm, dépassement d'axe X{over_center:g}.")
    plan.operations.append(op)

    # --- 20 Ébauche ---------------------------------------------------------
    ax = 2 * float(fin["allowance_x"])  # surépaisseur au diamètre
    az = float(fin["allowance_z"])
    offset = [(z, d + ax) for z, d in plan.profile()]
    x_min = ds[0] + ax
    if x_min < D0 - 1e-6:
        rpm, vc = spindle(rough["vc"], D0, "Ébauche")
        op = Operation(20, "Chariotage d'ébauche", tid, tool, rpm, rough["f"], vc, D0)
        levels = _rough_levels(D0, x_min, float(rough["ap"]), [d + ax for d in ds])
        op.moves += [Move(True, x_out, hz), Move(True, x_out, cl)]
        x_prev = D0
        for x in levels:
            z_star = _z_reach(offset, x)
            z_end = -L if z_star is None else z_star + az
            op.moves += [Move(True, x, cl), Move(False, x, z_end), Move(False, x_prev, z_end),
                         Move(True, x_prev + 1.0, z_end), Move(True, x_prev + 1.0, cl)]
            x_prev = x
        op.moves.append(Move(True, x_out, cl))
        go_home(op.moves, cl)
        ap_max = max((a - b) / 2 for a, b in zip([D0, *levels], levels))
        pc = formulas.evaluate("usinage.puissance_coupe", Vc=vc, ap=ap_max, f=rough["f"], kc=mat["kc"])
        pm = formulas.evaluate("usinage.puissance_moteur", Pc=pc, eta=mach.get("efficiency", 0.8))
        op.power_kw = pm
        op.notes.append(f"{len(levels)} passes, ap max {ap_max:.2f} mm, surépaisseur finition "
                        f"{fin['allowance_x']:g} (radiale) / {az:g} (axiale) mm.")
        if pm > float(mach["power_kw"]):
            plan.warnings.append(f"Ébauche : puissance nécessaire {pm:.1f} kW > puissance machine "
                                 f"{mach['power_kw']} kW. Réduire ap ou f.")
        plan.operations.append(op)
    else:
        plan.warnings.append("Pas d'ébauche : le brut est déjà au diamètre de la pièce.")

    # --- 30 Finition --------------------------------------------------------
    tid, tool = tools["finish"]
    rpm, vc = spindle(fin["vc"], max(ds), "Finition")
    op = Operation(30, "Finition du contour", tid, tool, rpm, fin["f"], vc, max(ds))
    prof = plan.profile()
    x_app = max(0.0, prof[0][1] - 2 * cl)
    op.moves += [Move(True, x_app, hz), Move(True, x_app, cl), Move(False, x_app, 0.0)]
    op.moves += [Move(False, d, z) for z, d in prof]
    op.moves.append(Move(False, x_out, -L))
    go_home(op.moves, -L)
    rn = float(tool.get("nose_radius", 0.4))
    plan.finish_roughness_um = formulas.evaluate("usinage.rugosite_theorique", f=fin["f"], r=rn)
    op.notes.append(f"Rugosité théorique Rt ≈ {plan.finish_roughness_um:.1f} µm (Ra ≈ Rt/4).")
    plan.operations.append(op)

    # --- 40 Tronçonnage -----------------------------------------------------
    if part.parting_off:
        tid, tool = tools["parting"]
        rpm, vc = spindle(prt["vc"], D0, "Tronçonnage")
        op = Operation(40, "Tronçonnage", tid, tool, rpm, prt["f"], vc, D0)
        op.moves += [Move(True, x_out, hz), Move(True, x_out, -L), Move(False, 0.0, -L), Move(True, x_out, -L)]
        go_home(op.moves, -L)
        op.notes.append(f"Lame de {parting_w:g} mm, arête droite en Z{-L:g}.")
        plan.operations.append(op)

    _compute_times(plan)
    _compute_costs(plan, part, stock, mat, mach, quantity)
    return plan


def _rough_levels(D0: float, x_min: float, ap: float, section_levels: list[float]) -> list[float]:
    """Diamètres des passes d'ébauche, du plus grand au plus petit.

    Passes régulières de profondeur ≤ ap, plus une passe exactement au
    diamètre (surépaisseur comprise) de chaque tronçon, pour que la finition
    n'enlève que la surépaisseur prévue sur les parties cylindriques.
    """
    n = max(1, math.ceil((D0 - x_min) / (2 * ap) - 1e-9))
    uniform = [D0 - k * (D0 - x_min) / n for k in range(1, n + 1)]
    special = sorted({round(x, 6) for x in section_levels if x_min - 1e-9 <= x < D0 - 0.05}, reverse=True)
    levels = list(special)
    for u in uniform:
        if all(abs(u - sp) > 0.1 for sp in special):
            levels.append(u)
    return sorted(levels, reverse=True)


def _z_reach(profile: list[Point], x: float) -> float | None:
    """Abscisse z où le profil (décrit de Z0 vers -L) dépasse le diamètre x."""
    for (za, da), (zb, db) in zip(profile, profile[1:]):
        if db > x + 1e-9:
            if da >= x - 1e-9 or abs(za - zb) < 1e-12:
                return za
            return za + (x - da) / (db - da) * (zb - za)
    return None


def _compute_times(plan: Plan) -> None:
    rapid = float(plan.machine["rapid_mm_min"])
    prev_tool = None
    plan.tool_changes = 0
    for op in plan.operations:
        if op.tool_id != prev_tool:
            plan.tool_changes += 1
            prev_tool = op.tool_id
        x, z = plan.home
        vf = op.feed * op.rpm
        op.cut_length = op.cut_time_min = op.rapid_time_min = 0.0
        for mv in op.moves:
            dist = math.hypot((mv.x - x) / 2, mv.z - z)
            if mv.rapid:
                op.rapid_time_min += dist / rapid
            else:
                op.cut_length += dist
                op.cut_time_min += dist / vf
            x, z = mv.x, mv.z


def _compute_costs(plan: Plan, part: TurnedPart, stock: Stock, mat: dict, mach: dict, quantity: int) -> None:
    cycle = plan.cycle_time_min
    setup_share = float(mach.get("setup_min", 0)) / quantity
    rate = float(mach["hourly_rate"])
    stock_mass = math.pi * (stock.diameter / 2) ** 2 * stock.length * mat["density"] * 1e-9
    part_mass = part.volume_mm3() * mat["density"] * 1e-9
    machine_cost = (cycle + setup_share) / 60 * rate
    material_cost = stock_mass * mat["price_per_kg"]
    plan.costs = {
        "cycle_min": cycle,
        "setup_share_min": setup_share,
        "machine_cost": machine_cost,
        "stock_mass_kg": stock_mass,
        "part_mass_kg": part_mass,
        "material_cost": material_cost,
        "unit_cost": machine_cost + material_cost,
        "batch_cost": (machine_cost + material_cost) * quantity,
        "currency": "€",
    }
