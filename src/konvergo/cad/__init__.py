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
