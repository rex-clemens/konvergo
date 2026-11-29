"""Connecteur OpenFOAM : CFD 3D turbulente autour de la pièce.

Konvergo écrit un cas OpenFOAM complet (syntaxe OpenFOAM.org, versions 11 à 13) :
- géométrie : la pièce en STL (mètres) ;
- maillage : domaine rectangulaire (blockMesh) puis maillage épousant la pièce (snappyHexMesh) ;
- calcul : écoulement incompressible stationnaire, turbulence k-ω SST (foamRun -solver
  incompressibleFluid ; à défaut simpleFoam) ;
- sorties : coefficients de traînée et de portance (forceCoeffs), coupe à mi-hauteur.

Il détecte OpenFOAM installé dans WSL (Ubuntu) et lance le cas ; sinon le cas reste
disponible (Allrun) pour être calculé ailleurs (poste Linux, serveur de calcul).
OpenFOAM (GPL-3) n'est pas lié à Konvergo : il tourne dans son propre environnement.
"""

from __future__ import annotations

import math
import re
import subprocess
from pathlib import Path

import numpy as np

FLUIDS = {"air": {"rho": 1.204, "nu": 1.516e-5, "label": "Air à 20 °C"},
          "eau": {"rho": 998.2, "nu": 1.004e-6, "label": "Eau à 20 °C"}}

HEADER = """/*--------------------------------*- C++ -*----------------------------------*\\
  Cas généré par Konvergo — OpenFOAM.org 11 à 13
\\*---------------------------------------------------------------------------*/
FoamFile
{{
    format      ascii;
    class       {cls};
    object      {obj};
}}
"""


class OpenFOAMError(RuntimeError):
    pass


# --------------------------------------------------------------------------- détection
def _wsl(*args: str, timeout: float = 60) -> subprocess.CompletedProcess:
    return subprocess.run(["wsl.exe", *args], capture_output=True, timeout=timeout,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def detect_runtime() -> dict | None:
    """OpenFOAM dans une distribution WSL : {"kind": "wsl", "distro", "bashrc"} ou None."""
    try:
        res = _wsl("-l", "-q", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if res.returncode != 0:
        return None
    distros = [d.strip() for d in res.stdout.decode("utf-16-le", "ignore").replace("\x00", "").splitlines() if d.strip()]
    for distro in distros:
        try:
            out = _wsl("-d", distro, "--", "bash", "-lc",
                       "ls -d /opt/openfoam*/etc/bashrc /usr/lib/openfoam/openfoam*/etc/bashrc 2>/dev/null | tail -1",
                       timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            continue
        path = out.stdout.decode("utf-8", "ignore").strip()
        if out.returncode == 0 and path.endswith("bashrc"):
            return {"kind": "wsl", "distro": distro, "bashrc": path}
    return None


def wsl_path(path: Path) -> str:
    p = Path(path).resolve()
    drive = p.drive.rstrip(":").lower()
    return f"/mnt/{drive}" + "/" + "/".join(p.parts[1:])


# --------------------------------------------------------------------------- écriture du cas
def write_stl(shape, path: Path) -> tuple[float, ...]:
    """Pièce en STL ASCII, unités mètres ; renvoie la boîte englobante (m)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.gp import gp_Pnt, gp_Trsf
    from OCP.StlAPI import StlAPI_Writer

    from konvergo.model.features import bounding_box

    t = gp_Trsf()
    t.SetScale(gp_Pnt(0, 0, 0), 0.001)
    scaled = BRepBuilderAPI_Transform(shape, t, True).Shape()
    BRepMesh_IncrementalMesh(scaled, 0.0002, False, 0.3, True)
    w = StlAPI_Writer()
    w.ASCIIMode = True
    path.parent.mkdir(parents=True, exist_ok=True)
    if not w.Write(scaled, str(path)):
        raise OpenFOAMError("Écriture du STL impossible.")
    text = path.read_text(encoding="ascii", errors="ignore")
    path.write_text(re.sub(r"^solid.*$", "solid part", text, count=1, flags=re.M), encoding="ascii")
    return bounding_box(scaled)


def _f(cls: str, obj: str, body: str) -> str:
    return HEADER.format(cls=cls, obj=obj) + body.strip() + "\n"


def write_case(shape, study: dict, folder: Path) -> dict:
    fl = FLUIDS[study.get("fluid", "air")]
    U = float(study.get("velocity", 1.0))
    iters = int(study.get("iterations", 400))
    level = int(study.get("refinement", 2))
    folder = Path(folder)
    for sub in ("0", "constant/geometry", "system"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    x0, y0, z0, x1, y1, z1 = write_stl(shape, folder / "constant/geometry/part.stl")
    L = max(x1 - x0, y1 - y0, z1 - z0)
    W, H = y1 - y0, z1 - z0
    dom = (x0 - 3 * L, y0 - 2.5 * L, z0 - 2.5 * L, x1 + 8 * L, y1 + 2.5 * L, z1 + 2.5 * L)
    cell = L / 6
    n = [max(4, int(math.ceil((dom[3 + k] - dom[k]) / cell))) for k in range(3)]
    Aref = W * H if W * H > 0 else L * L
    inside = (dom[0] + 0.37 * cell, dom[1] + 0.41 * cell, dom[2] + 0.43 * cell)  # point dans le fluide
    k_in = 1.5 * (0.05 * U) ** 2
    omega_in = math.sqrt(k_in) / (0.09 ** 0.25 * 0.07 * L)
    mid = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    v = lambda *a: "(" + " ".join(f"{c:.6g}" for c in a) + ")"  # noqa: E731

    files = {
        "system/blockMeshDict": _f("dictionary", "blockMeshDict", f"""
convertToMeters 1;
vertices
(
    {v(dom[0], dom[1], dom[2])} {v(dom[3], dom[1], dom[2])} {v(dom[3], dom[4], dom[2])} {v(dom[0], dom[4], dom[2])}
    {v(dom[0], dom[1], dom[5])} {v(dom[3], dom[1], dom[5])} {v(dom[3], dom[4], dom[5])} {v(dom[0], dom[4], dom[5])}
);
blocks ( hex (0 1 2 3 4 5 6 7) ({n[0]} {n[1]} {n[2]}) simpleGrading (1 1 1) );
boundary
(
    inlet  {{ type patch; faces ((0 4 7 3)); }}
    outlet {{ type patch; faces ((1 2 6 5)); }}
    sides  {{ type patch; faces ((0 1 5 4) (3 7 6 2) (0 3 2 1) (4 5 6 7)); }}
);
"""),
        "system/surfaceFeaturesDict": _f("dictionary", "surfaceFeaturesDict", """
surfaces ("part.stl");
includedAngle 150;
"""),
        "system/snappyHexMeshDict": _f("dictionary", "snappyHexMeshDict", f"""
castellatedMesh true;
snap            true;
addLayers       false;
geometry {{ part {{ type triSurfaceMesh; file "part.stl"; }} }}
castellatedMeshControls
{{
    maxLocalCells 2000000; maxGlobalCells 8000000; minRefinementCells 10; nCellsBetweenLevels 3;
    maxLoadUnbalance 0.1;
    features ( {{ file "part.eMesh"; level {level}; }} );
    refinementSurfaces {{ part {{ level ({level} {level + 1}); patchInfo {{ type wall; }} }} }}
    resolveFeatureAngle 30;
    refinementRegions {{}}
    insidePoint {v(*inside)};
    allowFreeStandingZoneFaces true;
}}
snapControls {{ nSmoothPatch 3; tolerance 2.0; nSolveIter 50; nRelaxIter 5; nFeatureSnapIter 10; }}
addLayersControls {{ relativeSizes true; layers {{}} expansionRatio 1.2; finalLayerThickness 0.5; minThickness 0.1; }}
meshQualityControls {{ maxNonOrtho 65; maxBoundarySkewness 20; maxInternalSkewness 4; maxConcave 80; minVol 1e-13;
    minTetQuality -1e30; minArea -1; minTwist 0.02; minDeterminant 0.001; minFaceWeight 0.05; minVolRatio 0.01;
    minTriangleTwist -1; nSmoothScale 4; errorReduction 0.75; }}
mergeTolerance 1e-6;
"""),
        "system/controlDict": _f("dictionary", "controlDict", f"""
application     foamRun;
solver          incompressibleFluid;
startFrom       startTime;
startTime       0;
stopAt          endTime;
endTime         {iters};
deltaT          1;
writeControl    timeStep;
writeInterval   {iters};
purgeWrite      0;
writeFormat     ascii;
writePrecision  8;
runTimeModifiable true;
functions
{{
    forceCoeffs
    {{
        type        forceCoeffs;
        libs        ("libforces.so");
        writeControl timeStep;
        writeInterval 1;
        patches     (part);
        rho         rhoInf;
        rhoInf      {fl['rho']};
        magUInf     {U};
        lRef        {L:.6g};
        Aref        {Aref:.6g};
        CofR        {v(*mid)};
        dragDir     (1 0 0);
        liftDir     (0 0 1);
        pitchAxis   (0 1 0);
    }}
    midPlane
    {{
        type            surfaces;
        libs            ("libsampling.so");
        writeControl    writeTime;
        surfaceFormat   raw;
        interpolationScheme cellPoint;
        fields          (U p);
        surfaces
        (
            midPlane {{ type cuttingPlane; planeType pointAndNormal; point {v(*mid)}; normal (0 0 1);
                       pointAndNormalDict {{ point {v(*mid)}; normal (0 0 1); }} interpolate true; }}
        );
    }}
}}
"""),
        "system/fvSchemes": _f("dictionary", "fvSchemes", """
ddtSchemes      { default steadyState; }
gradSchemes     { default Gauss linear; grad(U) cellLimited Gauss linear 1; }
divSchemes
{
    default         none;
    div(phi,U)      bounded Gauss linearUpwind grad(U);
    div(phi,k)      bounded Gauss upwind;
    div(phi,omega)  bounded Gauss upwind;
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes   { default corrected; }
wallDist        { method meshWave; }
"""),
        "system/fvSolution": _f("dictionary", "fvSolution", f"""
solvers
{{
    p {{ solver GAMG; smoother GaussSeidel; tolerance 1e-7; relTol 0.1; }}
    "(U|k|omega)" {{ solver smoothSolver; smoother symGaussSeidel; tolerance 1e-8; relTol 0.1; }}
}}
SIMPLE {{ nNonOrthogonalCorrectors 1; consistent yes; residualControl {{ p 1e-4; U 1e-5; "(k|omega)" 1e-5; }} }}
PIMPLE {{ nNonOrthogonalCorrectors 1; consistent yes; nOuterCorrectors 1; }}
relaxationFactors {{ equations {{ U 0.9; ".*" 0.9; }} fields {{ p 0.3; }} }}
"""),
        "constant/physicalProperties": _f("dictionary", "physicalProperties", f"""
viscosityModel  constant;
nu              [0 2 -1 0 0 0 0] {fl['nu']};
transportModel  Newtonian;
"""),
        "constant/transportProperties": _f("dictionary", "transportProperties", f"""
transportModel  Newtonian;
nu              [0 2 -1 0 0 0 0] {fl['nu']};
"""),
        "constant/momentumTransport": _f("dictionary", "momentumTransport", """
simulationType RAS;
RAS { model kOmegaSST; turbulence on; printCoeffs on; }
"""),
        "0/U": _f("volVectorField", "U", f"""
dimensions [0 1 -1 0 0 0 0];
internalField uniform ({U} 0 0);
boundaryField
{{
    inlet  {{ type fixedValue; value uniform ({U} 0 0); }}
    outlet {{ type inletOutlet; inletValue uniform (0 0 0); value uniform ({U} 0 0); }}
    sides  {{ type slip; }}
    part   {{ type noSlip; }}
}}
"""),
        "0/p": _f("volScalarField", "p", """
dimensions [0 2 -2 0 0 0 0];
internalField uniform 0;
boundaryField
{
    inlet  { type zeroGradient; }
    outlet { type fixedValue; value uniform 0; }
    sides  { type slip; }
    part   { type zeroGradient; }
}
"""),
        "0/k": _f("volScalarField", "k", f"""
dimensions [0 2 -2 0 0 0 0];
internalField uniform {k_in:.6g};
boundaryField
{{
    inlet  {{ type fixedValue; value uniform {k_in:.6g}; }}
    outlet {{ type inletOutlet; inletValue uniform {k_in:.6g}; value uniform {k_in:.6g}; }}
    sides  {{ type slip; }}
    part   {{ type kqRWallFunction; value uniform {k_in:.6g}; }}
}}
"""),
        "0/omega": _f("volScalarField", "omega", f"""
dimensions [0 0 -1 0 0 0 0];
internalField uniform {omega_in:.6g};
boundaryField
{{
    inlet  {{ type fixedValue; value uniform {omega_in:.6g}; }}
    outlet {{ type inletOutlet; inletValue uniform {omega_in:.6g}; value uniform {omega_in:.6g}; }}
    sides  {{ type slip; }}
    part   {{ type omegaWallFunction; value uniform {omega_in:.6g}; }}
}}
"""),
        "0/nut": _f("volScalarField", "nut", """
dimensions [0 2 -1 0 0 0 0];
internalField uniform 0;
boundaryField
{
    inlet  { type calculated; value uniform 0; }
    outlet { type calculated; value uniform 0; }
    sides  { type calculated; value uniform 0; }
    part   { type nutkWallFunction; value uniform 0; }
}
"""),
    }
    for rel, text in files.items():
        (folder / rel).write_text(text, encoding="ascii", errors="replace")
    allrun = folder / "Allrun"
    allrun.write_text("""#!/bin/bash
# Cas généré par Konvergo. Lancer depuis ce dossier : ./Allrun
set -e
cd "${0%/*}" || exit 1
rm -f log.*
surfaceFeatures   > log.surfaceFeatures 2>&1
blockMesh         > log.blockMesh 2>&1
snappyHexMesh -overwrite > log.snappyHexMesh 2>&1
checkMesh         > log.checkMesh 2>&1 || true
if command -v foamRun >/dev/null 2>&1; then
    foamRun > log.solver 2>&1
else
    simpleFoam > log.solver 2>&1
fi
echo "KONVERGO_DONE"
""".replace("\r\n", "\n"), encoding="utf-8", newline="\n")
    U_ref = {"U": U, "rho": fl["rho"], "Aref": Aref, "lRef": L, "Re": U * L / fl["nu"], "cells_base": n,
             "fluid": fl["label"]}
    (folder / "konvergo-case.json").write_text(__import__("json").dumps(U_ref, indent=2, ensure_ascii=False),
                                                encoding="utf-8")
    return U_ref


# --------------------------------------------------------------------------- calcul et résultats
def run_case(folder: Path, runtime: dict, progress=None, timeout: float = 6 * 3600) -> None:
    if runtime.get("kind") != "wsl":
        raise OpenFOAMError("Seul OpenFOAM dans WSL est géré pour l'instant.")
    cmd = f"source {runtime['bashrc']} && cd '{wsl_path(folder)}' && chmod +x Allrun && ./Allrun"
    proc = subprocess.Popen(["wsl.exe", "-d", runtime["distro"], "--", "bash", "-lc", cmd],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = []
    for raw in proc.stdout:
        line = raw.decode("utf-8", "ignore").rstrip()
        out.append(line)
        if progress:
            progress(line)
    proc.wait(timeout=timeout)
    if proc.returncode != 0 or not any("KONVERGO_DONE" in l for l in out):
        logs = sorted(Path(folder).glob("log.*"), key=lambda p: p.stat().st_mtime)
        tail = logs[-1].read_text(errors="ignore").splitlines()[-15:] if logs else out[-15:]
        raise OpenFOAMError("OpenFOAM a échoué :\n" + "\n".join(tail))


def read_force_coeffs(folder: Path) -> dict:
    files = sorted(Path(folder).glob("postProcessing/forceCoeffs/*/forceCoeffs*.dat"))
    if not files:
        raise OpenFOAMError("Coefficients d'effort introuvables (postProcessing/forceCoeffs).")
    names, rows = None, []
    for line in files[-1].read_text(errors="ignore").splitlines():
        if line.startswith("#"):
            cols = line.lstrip("#").split()
            if cols and cols[0].lower() == "time":
                names = cols
            continue
        parts = line.split()
        if parts:
            try:
                rows.append([float(x) for x in parts])
            except ValueError:
                continue
    if not rows or names is None:
        raise OpenFOAMError("Fichier de coefficients vide ou illisible.")
    last = rows[-1]
    out = {name: last[i] for i, name in enumerate(names) if i < len(last)}
    out["iterations"] = len(rows)
    return out


def read_plane(folder: Path) -> tuple[np.ndarray, np.ndarray] | None:
    """Points (mm) et vitesse (m/s) sur la coupe à mi-hauteur (format raw)."""
    files = sorted(Path(folder).glob("postProcessing/midPlane/*/*U*.raw")) or \
        sorted(Path(folder).glob("postProcessing/midPlane/*/*.raw"))
    if not files:
        return None
    data = []
    for line in files[-1].read_text(errors="ignore").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        vals = line.split()
        if len(vals) >= 6:
            try:
                data.append([float(x) for x in vals[:6]])
            except ValueError:
                continue
    if not data:
        return None
    arr = np.array(data)
    return arr[:, :3] * 1000.0, np.linalg.norm(arr[:, 3:6], axis=1)


def summarize(folder: Path, ref: dict) -> dict:
    fc = read_force_coeffs(folder)
    cd = fc.get("Cd", float("nan"))
    cl = fc.get("Cl", float("nan"))
    q = 0.5 * ref["rho"] * ref["U"] ** 2 * ref["Aref"]
    return {"reynolds": ref["Re"], "vitesse_entree_m_s": ref["U"], "coefficient_trainee": cd,
            "coefficient_portance": cl, "trainee_N": cd * q, "portance_N": cl * q,
            "iterations_solveur": fc["iterations"], "fluide": ref["fluid"]}
