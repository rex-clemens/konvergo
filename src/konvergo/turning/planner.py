"""Bureau des méthodes, tournage : gamme, trajectoires, temps et coûts.

Gamme produite (première opération d'un arbre) :
  10 Dressage de la face            outil d'ébauche
  20 Perçage axial (si demandé)     foret, avec débourrages
  30 Chariotage d'ébauche           passes longitudinales (type G71, écrit en clair)
  40 Finition du contour            à la cote moyenne des tolérances
  50 Gorges (si demandées)          outil à gorge, plongées successives
  60 Filetage (si demandé)          outil à fileter, cycle G76
  70 Tronçonnage (si demandé)

Simplifications assumées (voir docs/02-architecture.md) : vitesse de rotation
constante par opération (G97), pas de compensation de rayon d'outil, temps
rapides sans accélérations.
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
class ThreadCycle:
    """Cycle de filetage G76 (forme Fanuc à deux blocs). L'outil revient au point de départ."""
    x_root: float
    z_end: float
    pitch: float
    height: float
    first_depth: float
    finishing_passes: int = 2
    min_depth: float = 0.05
    finish_allowance: float = 0.05
    angle: int = 60
    passes: int = 0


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
    moves: list = field(default_factory=list)  # Move ou ThreadCycle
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

    def profile(self, grooves: bool = True) -> list[Point]:
        return self.part.outer_profile(self.diameters, grooves)

    def tools_by_position(self) -> dict[int, dict]:
        return {int(op.tool.get("position", 0)): op.tool for op in self.operations}


def plan_turning(part: TurnedPart, stock: Stock, material_id: str, machine_id: str,
                 library: Library, formulas: FormulaLibrary, quantity: int = 1) -> Plan:
    mat = library.material(material_id)
    mach = library.machine(machine_id)
    turret = mach["turret"]

    def tool_for(role: str, feature: str) -> tuple[str, dict]:
        tid = turret.get(role)
        if not tid:
            raise PlanError([f"La machine « {mach.get('name', machine_id)} » n'a pas d'outil « {role} » "
                             f"dans sa tourelle : nécessaire pour {feature}."])
        return tid, dict(library.tool(tid))

    parting_w = float(tool_for("parting", "le tronçonnage")[1].get("width", 3.0)) if part.parting_off else 0.0
    groove_w = float(tool_for("groove", "les gorges")[1].get("width", 2.0)) if part.grooves else None
    errors = part.validate(stock, float(mach.get("min_grip", 0)), parting_w, library.iso286, groove_w)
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
    drill_cut = turning.get("drill", {"vc": 0.4 * rough["vc"], "f": 0.1})
    thread_cut = turning.get("thread", {"vc": 0.5 * fin["vc"]})

    def spindle(vc: float, d: float, label: str) -> tuple[int, float]:
        n = formulas.evaluate("usinage.vitesse_rotation", Vc=vc, D=d)
        nmax = float(mach["max_rpm"])
        if n > nmax:
            plan.warnings.append(f"{label} : N limité à {nmax:g} tr/min (calculé {n:.0f}).")
            n = nmax
        n = int(n)
        return n, formulas.evaluate("usinage.vitesse_coupe", D=d, N=n)

    def go_home(moves: list, z_now: float) -> None:
        moves.append(Move(True, hx, z_now))
        moves.append(Move(True, hx, hz))

    phase = 0

    def next_phase() -> int:
        nonlocal phase
        phase += 10
        return phase

    # --- Dressage -----------------------------------------------------------
    tid, tool = tool_for("rough", "le dressage")
    rpm, vc = spindle(rough["vc"], D0, "Dressage")
    op = Operation(next_phase(), "Dressage de la face", tid, tool, rpm, rough["f"], vc, D0)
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

    # --- Perçage axial ------------------------------------------------------
    for hole in part.holes:
        tid, tool = tool_for("drill", "le perçage")
        tool.update(diameter=hole.diameter, tip_angle=hole.tip_angle,
                    name=f"Foret Ø{hole.diameter:g} à {hole.tip_angle:g}°")
        rpm, vc = spindle(drill_cut["vc"], hole.diameter, "Perçage")
        op = Operation(next_phase(), f"Perçage axial Ø{hole.diameter:g}", tid, tool, rpm, drill_cut["f"], vc, hole.diameter)
        z_final = -hole.total_depth
        peck = max(1.5 * hole.diameter, 2.0)
        op.moves += [Move(True, 0.0, hz), Move(True, 0.0, cl)]
        depth, n_peck = 0.0, 0
        while depth > z_final + 1e-9:
            target = max(depth - peck, z_final)
            if n_peck:
                op.moves.append(Move(True, 0.0, depth + 0.5))
            op.moves += [Move(False, 0.0, target), Move(True, 0.0, cl)]
            depth, n_peck = target, n_peck + 1
        go_home(op.moves, cl)
        op.notes.append(f"Profondeur {hole.depth:g} mm + pointe {hole.tip_length:.2f} mm, {n_peck} débourrage(s) "
                        f"de {peck:g} mm.")
        plan.operations.append(op)

    # --- Ébauche -------------------------------------------------------------
    tid, tool = tool_for("rough", "l'ébauche")
    ax = 2 * float(fin["allowance_x"])  # surépaisseur au diamètre
    az = float(fin["allowance_z"])
    offset = [(z, d + ax) for z, d in plan.profile(grooves=False)]
    x_min = ds[0] + ax
    if x_min < D0 - 1e-6:
        rpm, vc = spindle(rough["vc"], D0, "Ébauche")
        op = Operation(next_phase(), "Chariotage d'ébauche", tid, tool, rpm, rough["f"], vc, D0)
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

    # --- Finition -----------------------------------------------------------
    tid, tool = tool_for("finish", "la finition")
    rpm, vc = spindle(fin["vc"], max(ds), "Finition")
    op = Operation(next_phase(), "Finition du contour", tid, tool, rpm, fin["f"], vc, max(ds))
    prof = plan.profile(grooves=False)
    x_app = max(0.0, prof[0][1] - 2 * cl)
    op.moves += [Move(True, x_app, hz), Move(True, x_app, cl), Move(False, x_app, 0.0)]
    op.moves += [Move(False, d, z) for z, d in prof]
    op.moves.append(Move(False, x_out, -L))
    go_home(op.moves, -L)
    rn = float(tool.get("nose_radius", 0.4))
    plan.finish_roughness_um = formulas.evaluate("usinage.rugosite_theorique", f=fin["f"], r=rn)
    op.notes.append(f"Rugosité théorique Rt ≈ {plan.finish_roughness_um:.1f} µm (Ra ≈ Rt/4).")
    plan.operations.append(op)

    # --- Gorges -------------------------------------------------------------
    if part.grooves:
        tid, tool = tool_for("groove", "les gorges")
        w = float(tool.get("width", 2.0))
        d_ref = max(ds[part.section_index_at(g.z)] for g in part.grooves)
        rpm, vc = spindle(prt["vc"], d_ref, "Gorges")
        op = Operation(next_phase(), "Gorges", tid, tool, rpm, prt["f"], vc, d_ref)
        op.moves.append(Move(True, x_out, hz))
        for g in sorted(part.grooves, key=lambda g: g.z):
            d_sec = ds[part.section_index_at(g.z)]
            x_clear = d_sec + 2 * cl
            n = max(1, math.ceil((g.width - w) / (0.8 * w) - 1e-9) + 1) if g.width > w + 1e-9 else 1
            zr, zl = -g.z, -(g.z + g.width) + w
            op.moves.append(Move(True, x_out, zr))  # déplacement en Z au-dessus du brut, jamais au ras d'un tronçon
            for k in range(n):
                zk = zr if n == 1 else zr + k * (zl - zr) / (n - 1)
                op.moves += [Move(True, x_clear, zk), Move(False, g.diameter, zk), Move(True, x_clear, zk)]
            op.moves.append(Move(True, x_out, op.moves[-1].z))
            op.notes.append(f"Gorge à {g.z:g} mm : largeur {g.width:g}, Ø fond {g.diameter:g}, {n} plongée(s).")
        go_home(op.moves, op.moves[-1].z)
        plan.operations.append(op)

    # --- Filetage -----------------------------------------------------------
    for t in part.threads:
        tid, tool = tool_for("thread", "le filetage")
        idx = t.section - 1
        d = part.sections[idx].diameter
        a, _ = part.section_span(idx)
        rpm, vc = spindle(thread_cut["vc"], d, "Filetage")
        op = Operation(next_phase(), f"Filetage M{d:g}x{t.pitch:g}", tid, tool, rpm, t.pitch, vc, d)
        h = formulas.evaluate("usinage.hauteur_filet_metrique", P=t.pitch)
        n_pass = min(16, max(4, round(6 * t.pitch)))
        cyc = ThreadCycle(x_root=d - 2 * h, z_end=-(a + t.length), pitch=t.pitch, height=h,
                          first_depth=h / math.sqrt(n_pass), passes=n_pass)
        z_start = -a + 2 * t.pitch
        x_start = d + 2 * cl
        op.moves += [Move(True, x_start, hz), Move(True, x_start, z_start), cyc, Move(True, hx, z_start), Move(True, hx, hz)]
        stroke = t.length + 2 * t.pitch
        total_passes = n_pass + cyc.finishing_passes
        op.cut_time_min = total_passes * stroke / (t.pitch * rpm)
        op.notes.append(f"Ø fond {cyc.x_root:.3f}, hauteur de filet {h:.3f} mm, ~{n_pass} passes + "
                        f"{cyc.finishing_passes} de finition (cycle G76).")
        plan.warnings.append(f"Filetage M{d:g}x{t.pitch:g} : cycle G76 non simulé géométriquement ; vérifier le "
                             "format G76 de la commande et contrôler le filet à la bague.")
        plan.operations.append(op)

    # --- Tronçonnage --------------------------------------------------------
    if part.parting_off:
        tid, tool = tool_for("parting", "le tronçonnage")
        rpm, vc = spindle(prt["vc"], D0, "Tronçonnage")
        op = Operation(next_phase(), "Tronçonnage", tid, tool, rpm, prt["f"], vc, D0)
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
        fixed_cut = op.cut_time_min  # temps de cycle (filetage) déjà calculé
        op.cut_length = op.rapid_time_min = 0.0
        op.cut_time_min = fixed_cut
        for mv in op.moves:
            if not isinstance(mv, Move):
                continue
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
