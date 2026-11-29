"""Géométrie 3D (B-rep) avec le noyau OpenCASCADE, via les liaisons Python OCP.

On appelle OCP directement (et non build123d) pour garder l'exécutable léger :
build123d est excellent pour écrire des modèles en script, mais il entraîne
scipy, scikit-learn, sympy, etc. Il reste une option pour les scripts de
modélisation avancés.

Le module est optionnel : sans OCP installé, le reste de Konvergo fonctionne
et l'export STEP est simplement signalé comme indisponible.
"""

from __future__ import annotations

import math
from pathlib import Path

from konvergo.turning.part import TurnedPart


def cad_available() -> bool:
    try:
        import OCP.BRepPrimAPI  # noqa: F401
    except ImportError:
        return False
    return True


def turned_solid(part: TurnedPart, diameters: list[float] | None = None):
    """Solide de révolution autour de l'axe Z (unité : mm).

    Le demi-profil (z, diamètre) est placé dans le plan XZ avec x = rayon, puis
    tourné de 360° autour de Z : c'est exactement ce que fait un tour.
    """
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeRevol
    from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt

    pts = [(d / 2, z) for z, d in part.closed_profile(diameters)]
    clean = [pts[0]]
    for p in pts[1:]:  # supprime les points confondus (ex. chanfrein nul)
        if abs(p[0] - clean[-1][0]) > 1e-9 or abs(p[1] - clean[-1][1]) > 1e-9:
            clean.append(p)
    poly = BRepBuilderAPI_MakePolygon()
    for r, z in clean:
        poly.Add(gp_Pnt(r, 0.0, z))
    poly.Close()
    face = BRepBuilderAPI_MakeFace(poly.Wire(), True).Face()
    axis = gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1))
    return BRepPrimAPI_MakeRevol(face, axis, 2 * math.pi).Shape()


def volume(shape) -> float:
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps

    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    return float(props.Mass())


def is_valid(shape) -> bool:
    from OCP.BRepCheck import BRepCheck_Analyzer

    return bool(BRepCheck_Analyzer(shape).IsValid())


def _quiet_kernel() -> None:
    """OpenCASCADE affiche ses statistiques d'export sur la console : on ne garde que les erreurs."""
    from OCP.Message import Message, Message_Gravity

    for printer in Message.DefaultMessenger_s().Printers():
        printer.SetTraceLevel(Message_Gravity.Message_Fail)


def write_step(shape, path: Path) -> None:
    _quiet_kernel()
    from OCP.IFSelect import IFSelect_ReturnStatus
    from OCP.Interface import Interface_Static
    from OCP.STEPControl import STEPControl_StepModelType, STEPControl_Writer

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = STEPControl_Writer()
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    writer.Transfer(shape, STEPControl_StepModelType.STEPControl_AsIs)
    if writer.Write(str(path)) != IFSelect_ReturnStatus.IFSelect_RetDone:
        raise OSError(f"Échec de l'export STEP vers {path}")


def read_step(path: Path):
    from OCP.IFSelect import IFSelect_ReturnStatus
    from OCP.STEPControl import STEPControl_Reader

    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_ReturnStatus.IFSelect_RetDone:
        raise OSError(f"Lecture STEP impossible : {path}")
    reader.TransferRoots()
    return reader.OneShape()


# Formats d'échange lus par Konvergo (extension -> description)
CAD_FORMATS = {
    ".step": "STEP", ".stp": "STEP", ".iges": "IGES", ".igs": "IGES",
    ".brep": "BREP OpenCASCADE", ".brp": "BREP OpenCASCADE", ".stl": "STL (maillage)",
}
CAD_FILTER = "Fichiers CAO (*.step *.stp *.iges *.igs *.brep *.brp *.stl)"


def _read_iges(path: Path):
    from OCP.IFSelect import IFSelect_ReturnStatus
    from OCP.IGESControl import IGESControl_Reader

    reader = IGESControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_ReturnStatus.IFSelect_RetDone:
        raise OSError(f"Lecture IGES impossible : {path}")
    reader.TransferRoots()
    shape = reader.OneShape()
    return _solidify(shape)


def _read_brep(path: Path):
    from OCP.BRep import BRep_Builder
    from OCP.BRepTools import BRepTools
    from OCP.TopoDS import TopoDS_Shape

    shape = TopoDS_Shape()
    if not BRepTools.Read_s(shape, str(path), BRep_Builder()) or shape.IsNull():
        raise OSError(f"Lecture BREP impossible : {path}")
    return shape


def _read_stl(path: Path):
    """STL : facettes cousues en coque, puis solide fermé si le maillage est étanche (unité : mm)."""
    from OCP.StlAPI import StlAPI_Reader
    from OCP.TopoDS import TopoDS_Shape

    shape = TopoDS_Shape()
    if not StlAPI_Reader().Read(shape, str(path)) or shape.IsNull():
        raise OSError(f"Lecture STL impossible : {path}")
    return _solidify(shape, sew=True)


def _solidify(shape, sew: bool = False):
    """Coud les faces libres et ferme les coques en solides (IGES et STL arrivent souvent en surfaces)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid, BRepBuilderAPI_Sewing
    from OCP.TopAbs import TopAbs_SHELL, TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS

    if TopExp_Explorer(shape, TopAbs_SOLID).More():
        return shape
    if sew or not TopExp_Explorer(shape, TopAbs_SHELL).More():
        sewing = BRepBuilderAPI_Sewing(1e-3)
        sewing.Add(shape)
        sewing.Perform()
        shape = sewing.SewedShape()
    exp = TopExp_Explorer(shape, TopAbs_SHELL)
    if not exp.More():
        return shape
    mk = BRepBuilderAPI_MakeSolid()
    while exp.More():
        mk.Add(TopoDS.Shell(exp.Current()))
        exp.Next()
    if not mk.IsDone():
        return shape
    solid = mk.Shape()
    if volume(solid) < 0:  # coque orientée vers l'intérieur
        solid.Reverse()
    return solid if is_valid(solid) else shape


def read_cad(path: Path):
    """Lit un fichier CAO selon son extension (voir CAD_FORMATS)."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in CAD_FORMATS:
        raise OSError(f"Format non pris en charge : {path.name} (formats : STEP, IGES, BREP, STL)")
    _quiet_kernel()
    reader = {"STEP": read_step, "IGES": _read_iges, "BREP OpenCASCADE": _read_brep,
              "STL (maillage)": _read_stl}[CAD_FORMATS[suffix]]
    shape = reader(path)
    if shape is None or shape.IsNull():
        raise OSError(f"Aucune géométrie dans {path.name}")
    return shape


def tessellate(shape, deflection: float = 0.05, angle: float = 0.3):
    """Maillage d'affichage d'un solide B-rep.

    Renvoie (sommets N×3, triangles M×3, arêtes) où arêtes est une liste de
    polylignes (K×3). Le maillage sert uniquement à l'affichage : la géométrie
    exacte reste le B-rep (c'est lui qui part en STEP).
    """
    import numpy as np
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.GCPnts import GCPnts_QuasiUniformDeflection
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS

    BRepMesh_IncrementalMesh(shape, deflection, False, angle, True)
    verts: list = []
    tris: list = []
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = TopoDS.Face(exp.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is not None:
            trsf = loc.Transformation()
            base = len(verts)
            for i in range(1, tri.NbNodes() + 1):
                p = tri.Node(i).Transformed(trsf)
                verts.append((p.X(), p.Y(), p.Z()))
            reverse = face.Orientation() == TopAbs_REVERSED
            for i in range(1, tri.NbTriangles() + 1):
                a, b, c = tri.Triangle(i).Get()
                if reverse:
                    b, c = c, b
                tris.append((base + a - 1, base + b - 1, base + c - 1))
        exp.Next()

    edges = []
    exp = TopExp_Explorer(shape, TopAbs_EDGE)
    while exp.More():
        edge = TopoDS.Edge(exp.Current())
        if not BRep_Tool.Degenerated_s(edge):
            curve = BRepAdaptor_Curve(edge)
            disc = GCPnts_QuasiUniformDeflection(curve, deflection)
            if disc.IsDone() and disc.NbPoints() >= 2:
                pts = [disc.Value(i) for i in range(1, disc.NbPoints() + 1)]
                edges.append(np.array([(p.X(), p.Y(), p.Z()) for p in pts]))
        exp.Next()
    return np.array(verts, dtype=float), np.array(tris, dtype=int), edges


def export_step(part: TurnedPart, path: Path, diameters: list[float] | None = None) -> float:
    """Exporte la pièce en STEP, relit le fichier et renvoie le volume relu (mm³).

    Relire ce qu'on vient d'écrire garantit que le fichier livré est exploitable,
    pas seulement que le solide en mémoire était correct.
    """
    solid = turned_solid(part, diameters)
    if not is_valid(solid):
        raise ValueError("Le solide généré n'est pas valide (BRepCheck).")
    write_step(solid, path)
    return volume(read_step(path))
