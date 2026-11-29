"""Catalogue des fonctions du modeleur et leur construction OpenCASCADE.

Chaque type de fonction déclare ses champs (pour l'éditeur de propriétés et la
validation) et une fonction de construction qui reçoit le corps courant.

Esquisses : une ligne par contour, dans le plan choisi (coordonnées u, v) :
    rect cx=0 cy=0 w=80 h=50        rectangle centré
    circle cx=0 cy=0 d=20           cercle (ou r=10)
    poly 0,0 60,0 60,20 0,35        polygone fermé
Un « - » en tête de ligne retire le contour (ex. « - circle cx=0 cy=0 d=20 »).
Toute valeur peut être une expression des paramètres (« w=L h=l/2 »).
Plans : XY (u=X, v=Y, normale Z) · XZ (u=X, v=Z, normale Y) · YZ (u=Y, v=Z, normale X).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from konvergo.model.document import ParamError, evaluate

OPS = ("ajout", "enlèvement")
PLANES = ("XY", "XZ", "YZ")
AXES = ("X", "Y", "Z")
DIRECTIONS = ("-Z", "+Z", "-X", "+X", "-Y", "+Y")
EDGE_SELECTORS = ("toutes", "verticales (parallèles à Z)", "parallèles à X", "parallèles à Y",
                  "face du dessus", "face du dessous", "sélection manuelle")


class FeatureError(Exception):
    pass


@dataclass
class Field:
    name: str
    label: str
    kind: str  # expr | choice | bool | text | profiles | file | int
    default: Any
    choices: tuple = ()
    help: str = ""


@dataclass
class FeatureType:
    key: str
    label: str
    fields: list[Field]
    build: Callable[..., Any]
    help: str = ""

    def defaults(self) -> dict:
        return {f.name: f.default for f in self.fields}


@dataclass
class BuildContext:
    env: dict[str, float]
    base_dir: Path | None = None
    extra: dict = field(default_factory=dict)


# --------------------------------------------------------------------------- outils géométriques
def _gp():
    from OCP import gp

    return gp


def _dir(axis: str):
    gp = _gp()
    sign = -1.0 if axis.startswith("-") else 1.0
    a = axis[-1]
    return gp.gp_Dir(sign * (a == "X"), sign * (a == "Y"), sign * (a == "Z"))


def plane_frame(plane: str, offset: float):
    gp = _gp()
    if plane == "XY":
        return gp.gp_Pnt(0, 0, offset), (1, 0, 0), (0, 1, 0), (0, 0, 1)
    if plane == "XZ":
        return gp.gp_Pnt(0, offset, 0), (1, 0, 0), (0, 0, 1), (0, 1, 0)
    if plane == "YZ":
        return gp.gp_Pnt(offset, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0)
    raise FeatureError(f"Plan inconnu : {plane}")


def _to3d(origin, u, v, a: float, b: float):
    gp = _gp()
    return gp.gp_Pnt(origin.X() + a * u[0] + b * v[0], origin.Y() + a * u[1] + b * v[1], origin.Z() + a * u[2] + b * v[2])


def _kv(tokens: list[str], env: dict) -> dict[str, float]:
    out = {}
    for tok in tokens:
        key, sep, val = tok.partition("=")
        if not sep:
            raise FeatureError(f"« {tok} » : écrire nom=valeur")
        try:
            out[key.strip()] = evaluate(val, env)
        except Exception as exc:
            raise FeatureError(f"« {tok} » : {exc}") from exc
    return out


def sketch_faces(text: str, plane: str, offset: float, env: dict) -> list[tuple[bool, Any]]:
    """Faces planes de l'esquisse : liste de (ajout ?, face)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeWire

    gp = _gp()
    origin, u, v, n = plane_frame(plane, offset)
    faces = []
    for raw in text.splitlines():
        line = raw.split("#")[0].strip()
        if not line:
            continue
        add = True
        if line[0] in "+-":
            add = line[0] == "+"
            line = line[1:].strip()
        kind, *tokens = line.split()
        kind = kind.lower()
        if kind in ("rect", "rectangle"):
            p = _kv(tokens, env)
            cx, cy, w, h = p.get("cx", 0.0), p.get("cy", 0.0), p.get("w"), p.get("h")
            if not w or not h or w <= 0 or h <= 0:
                raise FeatureError(f"Rectangle : w et h positifs requis ({line}).")
            pts = [(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2), (cx + w / 2, cy + h / 2), (cx - w / 2, cy + h / 2)]
        elif kind in ("circle", "cercle"):
            p = _kv(tokens, env)
            r = p.get("r", p.get("d", 0) / 2)
            if r <= 0:
                raise FeatureError(f"Cercle : d ou r positif requis ({line}).")
            center = _to3d(origin, u, v, p.get("cx", 0.0), p.get("cy", 0.0))
            edge = BRepBuilderAPI_MakeEdge(gp.gp_Circ(gp.gp_Ax2(center, gp.gp_Dir(*n)), r)).Edge()
            wire = BRepBuilderAPI_MakeWire(edge).Wire()
            faces.append((add, BRepBuilderAPI_MakeFace(wire, True).Face()))
            continue
        elif kind in ("poly", "polygone"):
            pts = []
            for tok in tokens:
                a, sep, b = tok.partition(",")
                if not sep:
                    raise FeatureError(f"Polygone : points « x,y » attendus ({tok}).")
                pts.append((evaluate(a, env), evaluate(b, env)))
            if len(pts) < 3:
                raise FeatureError("Polygone : au moins 3 points.")
        else:
            raise FeatureError(f"Contour inconnu « {kind} » (rect, circle, poly).")
        poly = BRepBuilderAPI_MakePolygon()
        for a, b in pts:
            poly.Add(_to3d(origin, u, v, a, b))
        poly.Close()
        mk = BRepBuilderAPI_MakeFace(poly.Wire(), True)
        if not mk.IsDone():
            raise FeatureError(f"Contour non plan ou croisé : {line}")
        faces.append((add, mk.Face()))
    if not faces:
        raise FeatureError("Esquisse vide : ajoute au moins un contour.")
    if not any(a for a, _ in faces):
        raise FeatureError("L'esquisse ne contient que des contours retirés.")
    return faces


def fuse(a, b):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse

    op = BRepAlgoAPI_Fuse(a, b)
    if not op.IsDone():
        raise FeatureError("Union impossible.")
    return op.Shape()


def cut(a, b):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut

    op = BRepAlgoAPI_Cut(a, b)
    if not op.IsDone():
        raise FeatureError("Enlèvement de matière impossible.")
    return op.Shape()


def combine(body, tool, op: str):
    if op == "enlèvement":
        if body is None:
            raise FeatureError("Rien à enlever : commence par une fonction d'ajout.")
        return cut(body, tool)
    return tool if body is None else fuse(body, tool)


def _translate(shape, vec):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform

    gp = _gp()
    t = gp.gp_Trsf()
    t.SetTranslation(vec)
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


def bounding_box(shape) -> tuple[float, float, float, float, float, float]:
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib

    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box)
    a, b = box.CornerMin(), box.CornerMax()
    return a.X(), a.Y(), a.Z(), b.X(), b.Y(), b.Z()


def _point(text: str, env: dict):
    parts = [p for p in str(text).split(",")]
    if len(parts) != 3:
        raise FeatureError(f"Point « {text} » : écrire x,y,z")
    return tuple(evaluate(p, env) for p in parts)


# --------------------------------------------------------------------------- fonctions
def build_box(ctx, body, p):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox

    if min(p["length"], p["width"], p["height"]) <= 0:
        raise FeatureError("Dimensions du bloc : positives.")
    gp = _gp()
    x, y, z = p["x"], p["y"], p["z"]
    if p["centered"]:
        x, y = x - p["length"] / 2, y - p["width"] / 2
    shape = BRepPrimAPI_MakeBox(gp.gp_Pnt(x, y, z), p["length"], p["width"], p["height"]).Shape()
    return combine(body, shape, p["op"])


def build_cylinder(ctx, body, p):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder

    if p["diameter"] <= 0 or p["height"] <= 0:
        raise FeatureError("Diamètre et hauteur : positifs.")
    gp = _gp()
    ax = gp.gp_Ax2(gp.gp_Pnt(p["x"], p["y"], p["z"]), _dir(p["axis"]))
    shape = BRepPrimAPI_MakeCylinder(ax, p["diameter"] / 2, p["height"]).Shape()
    return combine(body, shape, p["op"])


def build_extrude(ctx, body, p):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism

    gp = _gp()
    if p["distance"] <= 0:
        raise FeatureError("Distance d'extrusion : positive.")
    _, _, _, n = plane_frame(p["plane"], p["offset"])
    sign = -1.0 if p["direction"] == "inverse" else 1.0
    dist = p["distance"]
    vec = gp.gp_Vec(n[0] * sign * dist, n[1] * sign * dist, n[2] * sign * dist)
    tool = None
    minus = []
    for add, face in sketch_faces(p["sketch"], p["plane"], p["offset"], ctx.env):
        if p["direction"] == "symétrique":
            face = _translate(face, gp.gp_Vec(-n[0] * dist / 2, -n[1] * dist / 2, -n[2] * dist / 2))
        solid = BRepPrimAPI_MakePrism(face, vec).Shape()
        if add:
            tool = solid if tool is None else fuse(tool, solid)
        else:
            minus.append(solid)
    for m in minus:
        tool = cut(tool, m)
    return combine(body, tool, p["op"])


def build_revolve(ctx, body, p):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeRevol

    gp = _gp()
    origin, u, v, _ = plane_frame(p["plane"], p["offset"])
    if p["axis"] not in p["plane"]:
        raise FeatureError(f"L'axe {p['axis']} n'est pas dans le plan {p['plane']}.")
    if not 0 < p["angle"] <= 360:
        raise FeatureError("Angle entre 0 et 360°.")
    axis = gp.gp_Ax1(origin, _dir(p["axis"]))
    tool = None
    minus = []
    for add, face in sketch_faces(p["sketch"], p["plane"], p["offset"], ctx.env):
        solid = BRepPrimAPI_MakeRevol(face, axis, math.radians(p["angle"])).Shape()
        if add:
            tool = solid if tool is None else fuse(tool, solid)
        else:
            minus.append(solid)
    for m in minus:
        tool = cut(tool, m)
    return combine(body, tool, p["op"])


def build_hole(ctx, body, p):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder

    gp = _gp()
    if body is None:
        raise FeatureError("Rien à percer : commence par une fonction d'ajout.")
    d = p["diameter"]
    if d <= 0:
        raise FeatureError("Diamètre de perçage : positif.")
    direction = _dir(p["direction"])
    dv = (direction.X(), direction.Y(), direction.Z())
    xmin, ymin, zmin, xmax, ymax, zmax = bounding_box(body)
    diag = math.dist((xmin, ymin, zmin), (xmax, ymax, zmax)) + 10
    points = [_point(t, ctx.env) for t in str(p["positions"]).replace("\n", ";").split(";") if t.strip()]
    if not points:
        raise FeatureError("Indique au moins une position « x,y,z ».")
    count = int(p["pattern_count"])
    if count > 1:
        c = _point(p["pattern_center"], ctx.env)
        rotated = []
        for x, y, z in points:
            for k in range(count):
                t = gp.gp_Trsf()
                t.SetRotation(gp.gp_Ax1(gp.gp_Pnt(*c), direction), 2 * math.pi * k / count)
                q = gp.gp_Pnt(x, y, z).Transformed(t)
                rotated.append((q.X(), q.Y(), q.Z()))
        points = rotated
    if not p["through"] and p["depth"] <= 0:
        raise FeatureError("Profondeur positive, ou coche « traversant ».")
    for x, y, z in points:
        if p["through"]:
            start = gp.gp_Pnt(x - dv[0] * diag, y - dv[1] * diag, z - dv[2] * diag)
            tool = BRepPrimAPI_MakeCylinder(gp.gp_Ax2(start, direction), d / 2, 2 * diag).Shape()
        else:
            start = gp.gp_Pnt(x - dv[0] * 0.1, y - dv[1] * 0.1, z - dv[2] * 0.1)
            tool = BRepPrimAPI_MakeCylinder(gp.gp_Ax2(start, direction), d / 2, p["depth"] + 0.1).Shape()
            if 0 < p["tip_angle"] < 180:
                tip = (d / 2) / math.tan(math.radians(p["tip_angle"] / 2))
                base = gp.gp_Pnt(x + dv[0] * p["depth"], y + dv[1] * p["depth"], z + dv[2] * p["depth"])
                cone = BRepPrimAPI_MakeCone(gp.gp_Ax2(base, direction), d / 2, 0.0, tip).Shape()
                tool = fuse(tool, cone)
        body = cut(body, tool)
    ctx.extra["holes"] = ctx.extra.get("holes", 0) + len(points)
    return body


def unique_edges(shape) -> list[tuple[Any, list[Any]]]:
    """Arêtes réelles (sans coutures ni arêtes dégénérées) avec leurs faces adjacentes."""
    from OCP.BRep import BRep_Tool
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    out: list[tuple[Any, list[Any]]] = []
    fexp = TopExp_Explorer(shape, TopAbs_FACE)
    while fexp.More():
        face = TopoDS.Face(fexp.Current())
        eexp = TopExp_Explorer(face, TopAbs_EDGE)
        while eexp.More():
            edge = TopoDS.Edge(eexp.Current())
            if not BRep_Tool.Degenerated_s(edge) and not BRep_Tool.IsClosed_s(edge, face):
                for e, faces in out:
                    if e.IsSame(edge):
                        if not any(f.IsSame(face) for f in faces):
                            faces.append(face)
                        break
                else:
                    out.append((edge, [face]))
            eexp.Next()
        fexp.Next()
    return out


def _face_normal(face):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_REVERSED

    surf = BRepAdaptor_Surface(face)
    if surf.GetType() != GeomAbs_Plane:
        return None
    d = surf.Plane().Axis().Direction()
    if face.Orientation() == TopAbs_REVERSED:
        d = d.Reversed()
    return d.X(), d.Y(), d.Z()


def edge_midpoint(edge) -> tuple[float, float, float]:
    from OCP.BRepAdaptor import BRepAdaptor_Curve

    c = BRepAdaptor_Curve(edge)
    p = c.Value((c.FirstParameter() + c.LastParameter()) / 2)
    return p.X(), p.Y(), p.Z()


def parse_points(text: str, env: dict | None = None) -> list[tuple[float, float, float]]:
    return [_point(t, env or {}) for t in str(text).replace("\n", ";").split(";") if t.strip()]


def select_edges(body, selector: str, picked: str = ""):
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Line

    edges = unique_edges(body)
    if selector == "sélection manuelle":
        pts = parse_points(picked)
        if not pts:
            raise FeatureError("Aucune arête choisie : clique « Choisir les arêtes dans la vue 3D ».")
        x0, y0, z0, x1, y1, z1 = bounding_box(body)
        tol = max(0.5, 0.01 * math.dist((x0, y0, z0), (x1, y1, z1)))
        mids = [(e, edge_midpoint(e)) for e, _ in edges]
        chosen = []
        for pt in pts:
            e, m = min(mids, key=lambda em: math.dist(em[1], pt))
            if math.dist(m, pt) > tol:
                raise FeatureError(f"Arête introuvable près de ({pt[0]:g}, {pt[1]:g}, {pt[2]:g}) : la géométrie a "
                                   "changé, choisis à nouveau les arêtes.")
            if not any(e.IsSame(c) for c in chosen):
                chosen.append(e)
        return chosen
    if selector == "toutes":
        return [e for e, _ in edges]
    axis = {"verticales (parallèles à Z)": 2, "parallèles à X": 0, "parallèles à Y": 1}.get(selector)
    if axis is not None:
        chosen = []
        for e, _ in edges:
            c = BRepAdaptor_Curve(e)
            if c.GetType() == GeomAbs_Line:
                d = c.Line().Direction()
                if abs(abs((d.X(), d.Y(), d.Z())[axis]) - 1) < 1e-6:
                    chosen.append(e)
        return chosen
    if selector in ("face du dessus", "face du dessous"):
        top = selector == "face du dessus"
        _, _, zmin, _, _, zmax = bounding_box(body)
        level = zmax if top else zmin
        chosen = []
        for e, faces in edges:
            for f in faces:
                nrm = _face_normal(f)
                if nrm and abs(nrm[2] - (1 if top else -1)) < 1e-6:
                    fz = bounding_box(f)
                    if abs(fz[2] - level) < 1e-4 and abs(fz[5] - level) < 1e-4:
                        chosen.append(e)
                        break
        return chosen
    raise FeatureError(f"Sélection d'arêtes inconnue : {selector}")


def build_fillet(ctx, body, p):
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet

    if body is None:
        raise FeatureError("Aucun corps à arrondir.")
    if p["radius"] <= 0:
        raise FeatureError("Rayon : positif.")
    edges = select_edges(body, p["edges"], p.get("picked", ""))
    if not edges:
        raise FeatureError("Aucune arête ne correspond à la sélection.")
    mk = BRepFilletAPI_MakeFillet(body)
    for e in edges:
        mk.Add(p["radius"], e)
    try:
        mk.Build()
    except Exception as exc:
        raise FeatureError(f"Congé impossible (rayon trop grand ?) : {exc}") from exc
    if not mk.IsDone():
        raise FeatureError("Congé impossible : rayon trop grand pour les arêtes choisies ?")
    return mk.Shape()


def build_chamfer(ctx, body, p):
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer

    if body is None:
        raise FeatureError("Aucun corps à chanfreiner.")
    if p["distance"] <= 0:
        raise FeatureError("Distance : positive.")
    edges = select_edges(body, p["edges"], p.get("picked", ""))
    if not edges:
        raise FeatureError("Aucune arête ne correspond à la sélection.")
    mk = BRepFilletAPI_MakeChamfer(body)
    for e in edges:
        mk.Add(p["distance"], e)
    try:
        mk.Build()
    except Exception as exc:
        raise FeatureError(f"Chanfrein impossible : {exc}") from exc
    if not mk.IsDone():
        raise FeatureError("Chanfrein impossible : distance trop grande ?")
    return mk.Shape()


def build_import(ctx, body, p):
    from konvergo.cad import read_cad

    path = Path(str(p["file"]).strip())
    if not path.is_absolute() and ctx.base_dir is not None:
        path = ctx.base_dir / path
    if not path.exists():
        raise FeatureError(f"Fichier introuvable : {path}")
    try:
        shape = read_cad(path)
    except OSError as exc:
        raise FeatureError(str(exc)) from exc
    return combine(body, shape, p["op"])


_OP = Field("op", "Opération", "choice", "ajout", OPS)
_SKETCH_HELP = ("Une ligne par contour : « rect cx=0 cy=0 w=80 h=50 », « circle cx=0 cy=0 d=20 », "
                "« poly 0,0 60,0 60,20 ». « - » en tête retire le contour.")

FEATURE_TYPES: dict[str, FeatureType] = {t.key: t for t in [
    FeatureType("box", "Bloc", [
        Field("x", "X origine", "expr", "0"), Field("y", "Y origine", "expr", "0"), Field("z", "Z origine", "expr", "0"),
        Field("centered", "Centré en X et Y", "bool", True),
        Field("length", "Longueur (X)", "expr", "100"), Field("width", "Largeur (Y)", "expr", "60"),
        Field("height", "Hauteur (Z)", "expr", "20"), _OP,
    ], build_box, "Parallélépipède. Avec « centré », l'origine est au milieu de la face du dessous."),
    FeatureType("cylinder", "Cylindre", [
        Field("x", "X base", "expr", "0"), Field("y", "Y base", "expr", "0"), Field("z", "Z base", "expr", "0"),
        Field("axis", "Axe", "choice", "Z", ("+X", "+Y", "+Z", "-X", "-Y", "-Z", "X", "Y", "Z")),
        Field("diameter", "Diamètre", "expr", "40"), Field("height", "Hauteur", "expr", "30"), _OP,
    ], build_cylinder),
    FeatureType("extrude", "Extrusion d'esquisse", [
        Field("plane", "Plan d'esquisse", "choice", "XY", PLANES), Field("offset", "Décalage du plan", "expr", "0"),
        Field("sketch", "Esquisse", "profiles", "rect cx=0 cy=0 w=80 h=50", help=_SKETCH_HELP),
        Field("distance", "Distance", "expr", "20"),
        Field("direction", "Sens", "choice", "normal", ("normal", "inverse", "symétrique")), _OP,
    ], build_extrude, "Extrude une esquisse ; en « enlèvement », c'est une poche ou une découpe."),
    FeatureType("revolve", "Révolution d'esquisse", [
        Field("plane", "Plan d'esquisse", "choice", "XZ", PLANES), Field("offset", "Décalage du plan", "expr", "0"),
        Field("sketch", "Esquisse (demi-profil)", "profiles", "poly 0,0 20,0 20,30 10,30 10,50 0,50", help=_SKETCH_HELP),
        Field("axis", "Axe de révolution", "choice", "Z", AXES), Field("angle", "Angle (°)", "expr", "360"), _OP,
    ], build_revolve, "Fait tourner un demi-profil autour d'un axe du plan."),
    FeatureType("hole", "Perçage", [
        Field("positions", "Positions (x,y,z ; …)", "text", "0,0,20", help="Point d'entrée de chaque trou."),
        Field("direction", "Direction", "choice", "-Z", DIRECTIONS),
        Field("diameter", "Diamètre", "expr", "8.5"), Field("depth", "Profondeur", "expr", "15"),
        Field("through", "Traversant", "bool", True), Field("tip_angle", "Angle de pointe (°)", "expr", "118"),
        Field("pattern_count", "Répétition circulaire (nombre)", "int", 1),
        Field("pattern_center", "Centre de répétition (x,y,z)", "text", "0,0,0"),
    ], build_hole, "Trous cylindriques, traversants ou borgnes avec pointe de foret ; répétition circulaire."),
    FeatureType("fillet", "Congé", [
        Field("radius", "Rayon", "expr", "5"), Field("edges", "Arêtes", "choice", "verticales (parallèles à Z)", EDGE_SELECTORS),
        Field("picked", "Arêtes choisies (milieux x,y,z)", "edges", "", help="Rempli par la sélection à la souris."),
    ], build_fillet),
    FeatureType("chamfer", "Chanfrein", [
        Field("distance", "Distance", "expr", "1"), Field("edges", "Arêtes", "choice", "face du dessus", EDGE_SELECTORS),
        Field("picked", "Arêtes choisies (milieux x,y,z)", "edges", "", help="Rempli par la sélection à la souris."),
    ], build_chamfer),
    FeatureType("import_step", "Corps importé", [
        Field("file", "Fichier CAO", "file", ""), _OP,
    ], build_import, "Importe une pièce STEP, IGES, BREP ou STL (FreeCAD, SolidWorks, CATIA…) ; "
                     "le chemin peut être relatif au projet."),
]}


def resolve_params(ftype: FeatureType, raw: dict, env: dict) -> dict:
    out = {}
    for f in ftype.fields:
        val = raw.get(f.name, f.default)
        try:
            if f.kind == "expr":
                out[f.name] = evaluate(val, env)
            elif f.kind == "int":
                out[f.name] = int(round(evaluate(val, env)))
            elif f.kind == "bool":
                out[f.name] = bool(val) if not isinstance(val, str) else val.strip().lower() in ("1", "true", "oui", "vrai")
            elif f.kind == "choice":
                if val not in f.choices:
                    raise FeatureError(f"valeur « {val} » non permise ({', '.join(f.choices)})")
                out[f.name] = val
            else:
                out[f.name] = "" if val is None else str(val)
        except ParamError as exc:
            raise FeatureError(f"{f.label} : {exc}") from exc
        except Exception as exc:
            if isinstance(exc, FeatureError):
                raise FeatureError(f"{f.label} : {exc}") from exc
            raise FeatureError(f"{f.label} : {exc}") from exc
    return out
