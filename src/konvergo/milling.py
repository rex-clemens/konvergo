"""Bureau des méthodes, fraisage 2,5 axes (pièces prismatiques, usinées par le dessus).

Principe (FAO « par niveaux ») :
1. le brut est la boîte englobante + 3 mm en X/Y et + 2 mm sur le dessus (dessous à fleur) ;
2. on tranche la pièce à chaque niveau Z (OpenCASCADE) ; à un niveau donné, la fraise doit
   éviter toute la matière située AU-DESSUS (elle arrive par le haut) : c'est l'« obstacle » ;
3. ébauche : passes concentriques autour de l'obstacle, décalées du rayon d'outil + surépaisseur,
   jusqu'au bord du brut (Shapely calcule les décalages) ; les poches se vident de la même façon ;
4. finition des flancs à la cote, outil plus petit ; les fonds sont pris à cote par l'ébauche
   (les niveaux incluent toutes les faces horizontales de la pièce) ;
5. trous verticaux : cycle de perçage G83 (débourrage).

Le programme ISO est ensuite relu par un simulateur à carte de hauteurs, indépendant :
aucun rapide dans la matière, pièce non entamée, matière restante mesurée.

Limites : usinage en une phase, par le dessus ; pas de contre-dépouille ; pas d'entrée en
rampe (plongée verticale, fraise à coupe au centre) ; vitesse de broche constante par opération.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from konvergo.formulas import FormulaLibrary
from konvergo.library import Library


class MillingError(ValueError):
    pass


@dataclass
class MMove:
    rapid: bool
    x: float
    y: float
    z: float


@dataclass
class DrillCycle:
    points: list[tuple[float, float]]
    z_bottom: float
    r_plane: float
    peck: float


@dataclass
class MOperation:
    phase: int
    name: str
    tool_id: str
    tool: dict
    rpm: int
    feed: float  # mm/min
    vc: float
    moves: list = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    cut_length: float = 0.0
    time_min: float = 0.0


@dataclass
class MPlan:
    stock: tuple[float, float, float, float, float, float]
    machine: dict
    material: dict
    operations: list[MOperation] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    costs: dict = field(default_factory=dict)
    holes: list[dict] = field(default_factory=list)

    @property
    def safe_z(self) -> float:
        return self.stock[5] + float(self.machine.get("safe_clearance", 5.0))

    def tools_by_position(self) -> dict[int, dict]:
        return {int(op.tool.get("position", 0)): op.tool for op in self.operations}


# --------------------------------------------------------------------------- géométrie
def slice_at(shape, z: float):
    """Section de la pièce par le plan horizontal z : polygones Shapely de la matière."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.GCPnts import GCPnts_QuasiUniformDeflection
    from OCP.gp import gp_Dir, gp_Pln, gp_Pnt
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_IN
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union

    sec = BRepAlgoAPI_Section(shape, gp_Pln(gp_Pnt(0, 0, z), gp_Dir(0, 0, 1)))
    sec.Build()
    lines = []
    exp = TopExp_Explorer(sec.Shape(), TopAbs_EDGE)
    while exp.More():
        c = BRepAdaptor_Curve(TopoDS.Edge(exp.Current()))
        d = GCPnts_QuasiUniformDeflection(c, 0.01)
        if d.IsDone() and d.NbPoints() >= 2:
            # arrondi au 1/10 000 de mm : les arêtes discrétisées séparément doivent se toucher exactement
            pts = [(round(d.Value(i).X(), 4), round(d.Value(i).Y(), 4)) for i in range(1, d.NbPoints() + 1)]
            if len(pts) >= 2:
                lines.append(LineString(pts))
        exp.Next()
    if not lines:
        from shapely.geometry import Polygon

        return Polygon()
    faces = list(polygonize(unary_union(lines)))
    keep = []
    for f in faces:
        p = f.representative_point()
        cls = BRepClass3d_SolidClassifier(shape, gp_Pnt(p.x, p.y, z), 1e-6)
        if cls.State() == TopAbs_IN:
            keep.append(f)
    return unary_union(keep).buffer(0)


def horizontal_levels(shape) -> list[float]:
    """Hauteurs des faces planes horizontales (fonds de poches, épaulements, dessus)."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    from konvergo.model.features import bounding_box

    out = set()
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        f = TopoDS.Face(exp.Current())
        s = BRepAdaptor_Surface(f)
        if s.GetType() == GeomAbs_Plane:
            d = s.Plane().Axis().Direction()
            if abs(abs(d.Z()) - 1) < 1e-6:
                b = bounding_box(f)
                out.add(round((b[2] + b[5]) / 2, 6))
        exp.Next()
    return sorted(out)


def vertical_holes(shape, max_diameter: float = 16.0) -> list[dict]:
    """Trous cylindriques verticaux (axe Z) à percer : centre, diamètre, fond, dessus."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepLProp import BRepLProp_SLProps
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    from konvergo.model.features import bounding_box

    holes: dict[tuple, dict] = {}
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        f = TopoDS.Face(exp.Current())
        s = BRepAdaptor_Surface(f)
        if s.GetType() == GeomAbs_Cylinder:
            cyl = s.Cylinder()
            ax = cyl.Axis()
            if abs(abs(ax.Direction().Z()) - 1) < 1e-6 and 2 * cyl.Radius() <= max_diameter:
                u = (s.FirstUParameter() + s.LastUParameter()) / 2
                v = (s.FirstVParameter() + s.LastVParameter()) / 2
                props = BRepLProp_SLProps(s, u, v, 1, 1e-6)
                n = props.Normal()
                if f.Orientation() == TopAbs_REVERSED:
                    n.Reverse()
                p = props.Value()
                loc = ax.Location()
                radial = (p.X() - loc.X(), p.Y() - loc.Y())
                if n.X() * radial[0] + n.Y() * radial[1] < 0:  # normale vers l'axe : c'est un trou
                    b = bounding_box(f)
                    key = (round(loc.X(), 3), round(loc.Y(), 3), round(cyl.Radius(), 3))
                    h = holes.setdefault(key, {"x": loc.X(), "y": loc.Y(), "d": 2 * cyl.Radius(), "z0": b[2], "z1": b[5]})
                    h["z0"], h["z1"] = min(h["z0"], b[2]), max(h["z1"], b[5])
        exp.Next()
    return list(holes.values())


def top_heightmap(shape, xs: np.ndarray, ys: np.ndarray, floor: float) -> np.ndarray:
    """Hauteur du dessus de la pièce sur une grille (vue de dessus) ; `floor` là où il n'y a pas de matière."""
    from konvergo.cad import tessellate

    verts, tris, _ = tessellate(shape, deflection=0.02)
    H = np.full((len(ys), len(xs)), -np.inf)
    g = xs[1] - xs[0]
    x0, y0 = xs[0], ys[0]
    for t in tris:
        a, b, c = verts[t]
        area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(area) < 1e-12:
            continue  # facette verticale
        i0 = max(int(math.floor((min(a[0], b[0], c[0]) - x0) / g)), 0)
        i1 = min(int(math.ceil((max(a[0], b[0], c[0]) - x0) / g)), len(xs) - 1)
        j0 = max(int(math.floor((min(a[1], b[1], c[1]) - y0) / g)), 0)
        j1 = min(int(math.ceil((max(a[1], b[1], c[1]) - y0) / g)), len(ys) - 1)
        if i1 < i0 or j1 < j0:
            continue
        X, Y = np.meshgrid(xs[i0:i1 + 1], ys[j0:j1 + 1])
        w1 = ((b[0] - X) * (c[1] - Y) - (c[0] - X) * (b[1] - Y)) / area
        w2 = ((c[0] - X) * (a[1] - Y) - (a[0] - X) * (c[1] - Y)) / area
        w3 = 1 - w1 - w2
        inside = (w1 >= -1e-9) & (w2 >= -1e-9) & (w3 >= -1e-9)
        Z = w1 * a[2] + w2 * b[2] + w3 * c[2]
        sub = H[j0:j1 + 1, i0:i1 + 1]
        np.maximum(sub, np.where(inside, Z, -np.inf), out=sub)
    return np.where(np.isfinite(H), H, floor)


# --------------------------------------------------------------------------- gamme
def plan_milling(shape, material_id: str, machine_id: str, library: Library, formulas: FormulaLibrary,
                 quantity: int = 1) -> MPlan:
    from shapely.geometry import LineString, Point, box
    from shapely.ops import unary_union

    from konvergo.model.features import bounding_box

    mach = library.machine(machine_id)
    if mach.get("kind") != "mill":
        raise MillingError(f"« {mach.get('name', machine_id)} » n'est pas une fraiseuse : choisis une fraiseuse "
                           "dans Fabrication.")
    mat = library.material(material_id)
    mil = mat.get("milling")
    if not mil:
        raise MillingError(f"Pas de conditions de fraisage pour « {mat.get('name', material_id)} » (milling.* dans la bibliothèque).")
    mag = mach["magazine"]
    tools = {role: (tid, dict(library.tool(tid))) for role, tid in mag.items()}
    x0, y0, z0, x1, y1, z1 = bounding_box(shape)
    stock = (x0 - 3, y0 - 3, z0, x1 + 3, y1 + 3, z1 + 2)
    plan = MPlan(stock, mach, mat)
    safe = plan.safe_z
    sx0, sy0, sz0, sx1, sy1, sz1 = stock

    def spindle(vc, d, label):
        n = formulas.evaluate("usinage.vitesse_rotation", Vc=vc, D=d)
        if n > mach["max_rpm"]:
            plan.warnings.append(f"{label} : N limité à {mach['max_rpm']} tr/min (calculé {n:.0f}).")
            n = mach["max_rpm"]
        n = int(n)
        return n, formulas.evaluate("usinage.vitesse_coupe", D=d, N=n)

    phase = 0

    def next_phase():
        nonlocal phase
        phase += 10
        return phase

    # trous à percer (exclus des poches : on les comble dans l'obstacle)
    holes = vertical_holes(shape)
    plan.holes = holes

    def hole_disks(z):
        disks = [Point(h["x"], h["y"]).buffer(h["d"] / 2, 32) for h in holes if h["z0"] - 1e-6 <= z <= h["z1"] + 1e-6]
        return unary_union(disks) if disks else None

    # --- 10 Surfaçage -------------------------------------------------------
    tid, tool = tools["face"]
    D = float(tool["diameter"])
    face = mil["face"]
    rpm, vc = spindle(face["vc"], D, "Surfaçage")
    feed = face["fz"] * tool.get("teeth", 4) * rpm
    op = MOperation(next_phase(), "Surfaçage du dessus", tid, tool, rpm, feed, vc)
    n_face = max(1, math.ceil((sz1 - z1) / face["ap"] - 1e-9))
    step = 0.7 * D
    for k in range(1, n_face + 1):
        z = sz1 - k * (sz1 - z1) / n_face
        y = sy0 + D * 0.3
        xa, xb = sx0 - D / 2 - 2, sx1 + D / 2 + 2
        op.moves += [MMove(True, xa, y, safe), MMove(True, xa, y, z + 1), MMove(False, xa, y, z)]
        direction = 1
        while True:
            op.moves.append(MMove(False, xb if direction > 0 else xa, y, z))
            if y >= sy1 - D * 0.3:
                break
            y = min(y + step, sy1 - D * 0.3)
            op.moves.append(MMove(False, xb if direction > 0 else xa, y, z))
            direction = -direction
        op.moves.append(MMove(True, op.moves[-1].x, y, safe))
    op.notes.append(f"{n_face} passe(s), recouvrement 70 %, jusqu'à Z{z1:g}.")
    plan.operations.append(op)

    # --- niveaux et obstacles -------------------------------------------------
    rough = mil["rough"]
    ap = float(rough["ap"])
    levels = set(lv for lv in horizontal_levels(shape) if z0 - 1e-6 <= lv < z1 - 1e-6)
    levels.add(z0)
    n = max(1, math.ceil((z1 - z0) / ap - 1e-9))
    levels |= {z1 - k * (z1 - z0) / n for k in range(1, n + 1)}
    levels = sorted(levels, reverse=True)
    samples = sorted(set(levels) | set(np.arange(z1, z0, -1.0).tolist()) | {z1}, reverse=True)
    obstacle_cache = []
    acc = None
    si = 0
    for lv in levels:
        while si < len(samples) and samples[si] > lv + 1e-9:
            zz = max(samples[si] - 1e-3, lv + 1e-3)
            sl = slice_at(shape, zz)
            acc = sl if acc is None else unary_union([acc, sl])
            si += 1
        acc_l = acc if acc is not None else slice_at(shape, lv + 1e-3)
        if acc_l.is_empty:  # sécurité : ne jamais vider le brut faute d'avoir « vu » la pièce
            raise MillingError(f"Section vide à Z{lv:.3f} : géométrie non reconnue, gamme de fraisage impossible.")
        disks = hole_disks(lv + 1e-3)
        obstacle_cache.append((lv, unary_union([acc_l, disks]) if disks is not None else acc_l))

    # --- 20 Ébauche ------------------------------------------------------------
    tid, tool = tools["rough"]
    D = float(tool["diameter"])
    r = D / 2
    rpm, vc = spindle(rough["vc"], D, "Ébauche")
    feed = rough["fz"] * tool.get("teeth", 3) * rpm
    allowance = float(mil["finish"].get("allowance", 0.3))
    stepover = float(rough.get("ae", 0.45)) * D
    region = box(sx0 - r * 0.8, sy0 - r * 0.8, sx1 + r * 0.8, sy1 + r * 0.8)
    op = MOperation(next_phase(), f"Ébauche par niveaux (fraise Ø{D:g})", tid, tool, rpm, feed, vc)
    z_prev = sz1 if not plan.operations else z1
    for lv, obst in obstacle_cache:
        rings = []
        d = r + allowance
        while True:
            grown = obst.buffer(d, 16) if not obst.is_empty else None
            if grown is not None and grown.contains(region):
                break
            if grown is None:  # pas de matière au-dessus : on vide tout le niveau en balayage
                grown = Point((sx0 + sx1) / 2, (sy0 + sy1) / 2).buffer(0.01)
            boundary = grown.boundary.intersection(region)
            rings.append(boundary)
            d += stepover
            if d > max(sx1 - sx0, sy1 - sy0) * 1.5:
                break
        for ring in reversed(rings):  # de l'extérieur vers la paroi
            geoms = getattr(ring, "geoms", [ring])
            for g in geoms:
                if not isinstance(g, LineString) or g.length < 1e-3:
                    continue
                pts = list(g.coords)
                (xa, ya) = pts[0]
                op.moves += [MMove(True, xa, ya, safe), MMove(True, xa, ya, z_prev + 1), MMove(False, xa, ya, lv)]
                op.moves += [MMove(False, x, y, lv) for x, y in pts[1:]]
                op.moves.append(MMove(True, pts[-1][0], pts[-1][1], safe))
        z_prev = lv
    op.notes.append(f"{len(obstacle_cache)} niveaux (ap ≤ {ap:g} mm, fonds à cote), recouvrement {stepover:.1f} mm, "
                    f"surépaisseur latérale {allowance:g} mm.")
    plan.operations.append(op)

    # --- 30 Finition des flancs --------------------------------------------------
    tid, tool = tools["finish"]
    Df = float(tool["diameter"])
    rf = Df / 2
    fin = mil["finish"]
    rpm, vc = spindle(fin["vc"], Df, "Finition")
    feed = fin["fz"] * tool.get("teeth", 3) * rpm
    op = MOperation(next_phase(), f"Finition des flancs (fraise Ø{Df:g})", tid, tool, rpm, feed, vc)
    region_f = box(sx0 - rf * 0.8, sy0 - rf * 0.8, sx1 + rf * 0.8, sy1 + rf * 0.8)
    z_prev = z1
    for lv, obst in obstacle_cache:
        if obst.is_empty:
            continue
        contour = obst.buffer(rf, 32).boundary.intersection(region_f)
        for g in getattr(contour, "geoms", [contour]):
            if not isinstance(g, LineString) or g.length < 1e-3:
                continue
            pts = list(g.coords)
            op.moves += [MMove(True, pts[0][0], pts[0][1], safe), MMove(True, pts[0][0], pts[0][1], z_prev + 1),
                         MMove(False, pts[0][0], pts[0][1], lv)]
            op.moves += [MMove(False, x, y, lv) for x, y in pts[1:]]
            op.moves.append(MMove(True, pts[-1][0], pts[-1][1], safe))
        z_prev = lv
    op.notes.append("Contournage à la cote à chaque niveau ; rayon mini des angles rentrants : "
                    f"{rf:g} mm.")
    plan.operations.append(op)

    # --- 40 Perçage --------------------------------------------------------------
    drill_cut = mat["turning"].get("drill", {"vc": 60, "f": 0.1})
    for k_drill, d_hole in enumerate(sorted({round(h["d"], 3) for h in holes})):
        tid, tool = tools["drill"][0], dict(tools["drill"][1])
        tool.update(diameter=d_hole, name=f"Foret Ø{d_hole:g} à 118°",
                    position=int(tool.get("position", 5)) + k_drill)  # un poste par diamètre
        group = [h for h in holes if abs(h["d"] - d_hole) < 1e-3]
        rpm, vc = spindle(drill_cut["vc"], d_hole, "Perçage")
        feed = drill_cut["f"] * rpm
        op = MOperation(next_phase(), f"Perçage Ø{d_hole:g} ({len(group)} trou(s))", tid, tool, rpm, feed, vc)
        tip = (d_hole / 2) / math.tan(math.radians(59))
        through = all(h["z0"] <= z0 + 1e-6 for h in group)
        # débouchant : pointe entièrement sortie + 1 mm ; borgne : la pointe finit sous le fond cylindrique
        z_bot = min(h["z0"] for h in group) - tip - (1.0 if through else 0.0)
        top = max(h["z1"] for h in group)
        op.moves.append(DrillCycle([(h["x"], h["y"]) for h in group], z_bot, top + 2, max(d_hole, 2.0)))
        op.notes.append(f"Cycle G83, débourrage {max(d_hole, 2.0):g} mm, fond Z{z_bot:.3f}"
                        + (" (débouchant)" if through else " (borgne, pointe 118°)") + ".")
        plan.operations.append(op)

    _times_costs(plan, quantity)
    return plan


def _times_costs(plan: MPlan, quantity: int) -> None:
    rapid = float(plan.machine["rapid_mm_min"])
    safe = plan.safe_z
    changes = 0
    prev = None
    total = 0.0
    for op in plan.operations:
        if op.tool_id != prev or op.tool.get("kind") == "drill":
            changes += 1
            prev = op.tool_id
        x, y, z = 0.0, 0.0, safe
        t = 0.0
        length = 0.0
        for mv in op.moves:
            if isinstance(mv, DrillCycle):
                depth = mv.r_plane - mv.z_bottom
                pecks = max(1, math.ceil(depth / mv.peck))
                for (px, py) in mv.points:
                    t += math.dist((x, y), (px, py)) / rapid
                    t += depth / op.feed + pecks * depth / rapid  # coupe + remontées de débourrage
                    length += depth
                    x, y = px, py
                continue
            dist = math.dist((x, y, z), (mv.x, mv.y, mv.z))
            if mv.rapid:
                t += dist / rapid
            else:
                t += dist / op.feed
                length += dist
            x, y, z = mv.x, mv.y, mv.z
        op.time_min, op.cut_length = t, length
        total += t
    cycle = total + changes * float(plan.machine.get("tool_change_s", 6)) / 60
    setup = float(plan.machine.get("setup_min", 0)) / max(quantity, 1)
    sx0, sy0, sz0, sx1, sy1, sz1 = plan.stock
    stock_mass = (sx1 - sx0) * (sy1 - sy0) * (sz1 - sz0) * plan.material["density"] * 1e-9
    machine_cost = (cycle + setup) / 60 * float(plan.machine["hourly_rate"])
    material_cost = stock_mass * plan.material["price_per_kg"]
    plan.costs = {"cycle_min": cycle, "setup_share_min": setup, "tool_changes": changes,
                  "machine_cost": machine_cost, "stock_mass_kg": stock_mass, "material_cost": material_cost,
                  "unit_cost": machine_cost + material_cost, "batch_cost": (machine_cost + material_cost) * quantity}


# --------------------------------------------------------------------------- programme ISO
def render_iso(plan: MPlan, program_number: int = 10, title: str = "") -> str:
    from konvergo.turning.post import clean_comment, fmt

    lines = ["%", f"O{program_number:04d} ({clean_comment(title)})" if title else f"O{program_number:04d}"]
    sx0, sy0, sz0, sx1, sy1, sz1 = plan.stock
    lines += [f"(BRUT X{sx0:g}..{sx1:g} Y{sy0:g}..{sy1:g} Z{sz0:g}..{sz1:g} - ORIGINE PIECE G54)",
              "(GENERE PAR KONVERGO - SIMULER ET VERIFIER AVANT USINAGE)",
              "G21 G17 G40 G49 G80 G90"]
    safe = plan.safe_z
    for op in plan.operations:
        pos = int(op.tool.get("position", 1))
        lines += [f"N{op.phase} ({clean_comment(op.name)})", f"T{pos:02d} M06 ({clean_comment(op.tool.get('name', ''))})",
                  "G54", f"S{op.rpm} M03", f"G00 G43 Z{fmt(safe)} H{pos:02d}", "M08"]
        feed_set = None
        for mv in op.moves:
            if isinstance(mv, DrillCycle):
                (px, py), *rest = mv.points
                lines.append(f"G00 X{fmt(px)} Y{fmt(py)}")
                lines.append(f"G98 G83 X{fmt(px)} Y{fmt(py)} Z{fmt(mv.z_bottom)} R{fmt(mv.r_plane)} "
                             f"Q{fmt(mv.peck)} F{op.feed:.0f}")
                lines += [f"X{fmt(x)} Y{fmt(y)}" for x, y in rest]
                lines.append("G80")
                continue
            words = ["G00" if mv.rapid else "G01", f"X{fmt(mv.x)}", f"Y{fmt(mv.y)}", f"Z{fmt(mv.z)}"]
            if not mv.rapid and feed_set != op.feed:
                words.append(f"F{op.feed:.0f}")
                feed_set = op.feed
            lines.append(" ".join(words))
        lines += [f"G00 Z{fmt(safe)}", "M09", "M05", "G91 G28 Z0", "G90"]
    lines += ["M30", "%"]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- simulation
@dataclass
class MSimReport:
    ok: bool
    errors: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    max_gouge_mm: float = 0.0
    leftover_max_mm: float = 0.0
    leftover_area_pct: float = 0.0


def simulate_milling(program: str, shape, plan: MPlan, grid: float = 0.5, eps: float = 0.02) -> MSimReport:
    """Carte de hauteurs (vue de dessus) : chaque fraise enlève la matière sous son disque."""
    import re

    rep = MSimReport(ok=True)
    tools = plan.tools_by_position()
    sx0, sy0, sz0, sx1, sy1, sz1 = plan.stock
    pad = 30.0
    xs = np.arange(sx0 - pad, sx1 + pad + grid / 2, grid)
    ys = np.arange(sy0 - pad, sy1 + pad + grid / 2, grid)
    X, Y = np.meshgrid(xs, ys)
    in_stock = (X >= sx0) & (X <= sx1) & (Y >= sy0) & (Y <= sy1)
    H = np.where(in_stock, sz1, sz0 - 100.0)

    word = re.compile(r"([A-Z])\s*(-?\d+(?:\.\d*)?|-?\.\d+)")
    x = y = 0.0
    z = plan.safe_z
    rapid, cycle, tool = True, None, None
    collisions: list[str] = []

    def apply(px, py, pz, rad, kind, is_rapid, line):
        i0 = max(int((px - rad - xs[0]) / grid), 0)
        i1 = min(int((px + rad - xs[0]) / grid) + 2, len(xs))
        j0 = max(int((py - rad - ys[0]) / grid), 0)
        j1 = min(int((py + rad - ys[0]) / grid) + 2, len(ys))
        if i0 >= i1 or j0 >= j1:
            return
        dist = np.hypot(X[j0:j1, i0:i1] - px, Y[j0:j1, i0:i1] - py)
        inside = dist <= rad
        if not inside.any():
            return
        if kind == "drill":
            surf = pz + dist / math.tan(math.radians(59))
        else:
            surf = np.full(dist.shape, pz)
        sub = H[j0:j1, i0:i1]
        if is_rapid:
            over = float((sub - surf)[inside].max())
            if over > eps:
                collisions.append(f"Ligne {line} : déplacement rapide dans la matière ({over:.2f} mm).")
        else:
            np.minimum(sub, np.where(inside, surf, sub), out=sub)

    def move_to(nx, ny, nz, is_rapid, line):
        nonlocal x, y, z
        if tool is None:
            x, y, z = nx, ny, nz
            return
        rad = float(tool.get("diameter", 10)) / 2
        kind = tool.get("kind", "endmill")
        dist = math.dist((x, y, z), (nx, ny, nz))
        steps = max(1, math.ceil(dist / (grid * 0.5)))
        for k in range(1, steps + 1):
            t = k / steps
            apply(x + t * (nx - x), y + t * (ny - y), z + t * (nz - z), rad, kind, is_rapid, line)
            if collisions and is_rapid:
                break
        x, y, z = nx, ny, nz

    for n, raw in enumerate(program.splitlines(), start=1):
        line = re.sub(r"\(.*?\)", "", raw).strip().upper()
        if not line or line == "%":
            continue
        w = word.findall(line)
        gs = [int(float(v)) for l, v in w if l == "G"]
        vals = {l: float(v) for l, v in w if l != "G"}
        if "T" in vals:
            tool = tools.get(int(vals["T"]))
        if 28 in gs:
            continue  # retour machine (axe Z, déjà dégagé)
        if 80 in gs:
            cycle = None
        if 83 in gs or 81 in gs:
            # G98 : retour au plan initial entre les trous ; G99 : retour au plan R
            cycle = {"z": vals["Z"], "r": vals["R"], "back": z if 98 in gs or 99 not in gs else vals["R"]}
        if 0 in gs:
            rapid = True
        if 1 in gs:
            rapid = False
        if cycle is not None and ("X" in vals or "Y" in vals):
            nx, ny = vals.get("X", x), vals.get("Y", y)
            move_to(nx, ny, z, True, n)
            move_to(nx, ny, cycle["r"], True, n)
            move_to(nx, ny, cycle["z"], False, n)
            move_to(nx, ny, cycle["back"], True, n)
            continue
        if any(k in vals for k in "XYZ"):
            move_to(vals.get("X", x), vals.get("Y", y), vals.get("Z", z), rapid, n)

    if collisions:
        rep.errors += collisions[:5]
    else:
        rep.checks.append("Aucun déplacement rapide dans la matière.")

    target = top_heightmap(shape, xs, ys, floor=sz0 - 100.0)
    part = target > sz0 - 50
    expected = np.where(part, target, sz0)
    steps = np.zeros_like(part)  # cellules à cheval sur une paroi verticale
    dy = np.abs(np.diff(expected, axis=0)) > 0.5
    dx = np.abs(np.diff(expected, axis=1)) > 0.5
    steps[:-1, :] |= dy
    steps[1:, :] |= dy
    steps[:, :-1] |= dx
    steps[:, 1:] |= dx
    # la grille ne sait pas où passe exactement une paroi : on ignore la bande d'une cellule qui la porte
    gouge = np.where(part & ~steps, target - H, 0.0)
    rep.max_gouge_mm = float(max(gouge.max(), 0.0))
    if rep.max_gouge_mm > eps:
        j, i = np.unravel_index(int(np.argmax(gouge)), gouge.shape)
        rep.errors.append(f"La pièce est entamée de {rep.max_gouge_mm:.3f} mm en X{xs[i]:.1f} Y{ys[j]:.1f} "
                          f"(surface Z{target[j, i]:.2f}, outil descendu à Z{H[j, i]:.2f}).")
    else:
        rep.checks.append(f"Pièce non entamée (écart max {rep.max_gouge_mm:.3f} mm).")
    # matière restante, hors pieds de parois (rayon d'outil) : là, une fraise cylindrique ne peut pas aller
    excess = np.where(in_stock, H - expected, 0.0)
    rf = min(float(t.get("diameter", 6)) for t in tools.values() if t.get("kind") == "endmill") / 2
    k = int(math.ceil((rf + grid) / grid))
    near = steps.copy()
    for _ in range(k):
        grown = near.copy()
        grown[1:, :] |= near[:-1, :]
        grown[:-1, :] |= near[1:, :]
        grown[:, 1:] |= near[:, :-1]
        grown[:, :-1] |= near[:, 1:]
        near = grown
    free = in_stock & ~near
    bad = free & (excess > 0.05)
    rep.leftover_max_mm = float(excess[free].max()) if free.any() else 0.0
    rep.leftover_area_pct = 100.0 * bad.sum() / max(free.sum(), 1)
    if rep.leftover_area_pct > 0.5:
        rep.errors.append(f"Matière restante hors pieds de parois sur {rep.leftover_area_pct:.1f} % de la surface "
                          f"(jusqu'à {rep.leftover_max_mm:.2f} mm).")
    else:
        rep.checks.append(f"Toute la matière à enlever est enlevée (hors congés de pied de paroi R{rf:g}).")
    vol_map = float(np.where(part, target - sz0, 0).sum()) * grid * grid
    from konvergo.cad import volume

    v = volume(shape)
    if abs(vol_map - v) / v > 0.03:
        rep.notes.append(f"Volume vu de dessus ≠ volume réel ({vol_map:.0f} / {v:.0f} mm³) : la pièce a des "
                         "contre-dépouilles ou des formes non accessibles par le dessus.")
    rep.ok = not rep.errors
    return rep
