"""Études de simulation : définition, cibles, amélioration automatique du maillage.

Une étude (stockée dans konvergo.json, liste "studies") :
    {"name": "Statique 1", "type": "statique",
     "mesh": {"size": 0, "auto_refine": true, "tolerance": 3, "max_iter": 4},
     "loads": [{"kind": "encastrement", "target": "xmin", "values": {}},
               {"kind": "force", "target": "xmax", "values": {"fz": -1000}}]}

Cibles (faces) : xmin, xmax, ymin, ymax, zmin, zmax (faces planes sur les
extrémités de la pièce), trous (cylindres intérieurs), cylindres, surfaces:3,7.
Unités saisies : N, MPa, °C, W/(m²·K), W/m² (converties en mm en interne).

Amélioration automatique du maillage : on maille, on calcule, on raffine
(taille × 0,7) jusqu'à ce que les grandeurs suivies varient de moins de la
tolérance (ou que le nombre d'itérations / d'éléments maximal soit atteint).
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from konvergo.sim import fea
from konvergo.sim.mesh import Mesh, mesh_step

STUDY_TYPES = {"statique": "Statique linéaire (contraintes, déplacements)",
               "thermique": "Thermique stationnaire (conduction, convection)",
               "fluide": "Fluide 2D laminaire autour de la pièce (vitesse, pression, échange thermique h)",
               "openfoam": "Fluide 3D turbulent avec OpenFOAM (traînée, portance, coupe de vitesse)",
               "salle": "Salle de serveurs 2D : refroidissement des baies (ASHRAE, RCI, RTI, bilan d'énergie)"}
LOAD_KINDS = {
    "statique": {"encastrement": [], "force": ["fx", "fy", "fz"], "pression": ["p"]},
    "thermique": {"temperature": ["T"], "convection": ["h", "T_inf"], "flux": ["q"]},
    "fluide": {},
    "openfoam": {},
    "salle": {},
}
LOAD_HELP = {
    "encastrement": "bloque les 3 déplacements",
    "force": "effort total en N, réparti sur la cible (fx, fy, fz)",
    "pression": "p en MPa, vers la matière",
    "temperature": "T imposée en °C",
    "convection": "h en W/(m²·K), T_inf en °C (refroidissement par air : 5 à 25 ; par eau : 500 à 10 000)",
    "flux": "q en W/m² entrant",
}
TARGETS = ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax", "trous", "cylindres")
MAX_ELEMENTS = 60000


class StudyError(Exception):
    pass


@dataclass
class Iteration:
    size: float
    elements: int
    nodes: int
    metrics: dict
    seconds: float


@dataclass
class StudyResult:
    study: dict
    mesh: Mesh | None = None
    fields: dict = field(default_factory=dict)
    summary: dict = field(default_factory=dict)
    iterations: list[Iteration] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    converged: bool = False


def select_faces(mesh: Mesh, target: str) -> np.ndarray:
    """Faces T6 correspondant à une cible."""
    target = target.strip().lower()
    # encombrement géométrique (les nœuds milieux des faces courbes peuvent dépasser légèrement)
    boxes = np.array([s.bbox for s in mesh.surfaces])
    x0, y0, z0 = boxes[:, :3].min(axis=0)
    x1, y1, z1 = boxes[:, 3:].max(axis=0)
    ext = max(x1 - x0, y1 - y0, z1 - z0)
    tol = 1e-4 * ext + 1e-6
    chosen = []
    if target.startswith("surfaces:"):
        wanted = {int(t) for t in target.split(":", 1)[1].replace(";", ",").split(",") if t.strip()}
        chosen = [s for s in mesh.surfaces if s.tag in wanted]
    elif target in ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax"):
        axis = "xyz".index(target[0])
        level = (x0, y0, z0)[axis] if target.endswith("min") else (x1, y1, z1)[axis]
        for s in mesh.surfaces:
            lo, hi = s.bbox[axis], s.bbox[axis + 3]
            if s.kind == "Plane" and abs(lo - level) < tol and abs(hi - level) < tol:
                chosen.append(s)
    elif target in ("trous", "cylindres"):
        for s in mesh.surfaces:
            if s.kind != "Cylinder":
                continue
            if target == "cylindres":
                chosen.append(s)
                continue
            # trou : les normales sortantes de la matière pointent vers l'axe du cylindre
            c = mesh.nodes[s.faces[:, :3]].mean(axis=1)
            centre = c.mean(axis=0)
            radial = c - centre
            if np.einsum("ij,ij->i", s.normals, radial).mean() < 0:
                chosen.append(s)
    else:
        raise StudyError(f"Cible inconnue « {target} » (possibles : {', '.join(TARGETS)}, surfaces:1,2).")
    if not chosen:
        raise StudyError(f"Aucune face ne correspond à la cible « {target} ».")
    return np.concatenate([s.faces for s in chosen])


def _outward(mesh: Mesh, target: str) -> np.ndarray:
    target = target.strip().lower()
    faces = select_faces(mesh, target)
    lookup = {}
    for s in mesh.surfaces:
        for f, n in zip(s.faces, s.normals):
            lookup[tuple(f[:3])] = n
    return np.array([lookup[tuple(f[:3])] for f in faces])


def solve_once(mesh: Mesh, study: dict, material: dict) -> tuple[dict, dict, list[str]]:
    kind = study.get("type", "statique")
    loads = study.get("loads", [])
    warnings: list[str] = []
    n = len(mesh.nodes)
    if kind == "statique":
        E = float(material["E"])
        nu = float(material.get("nu", 0.3))
        if "nu" not in material:
            warnings.append("Coefficient de Poisson absent du matériau : 0,3 utilisé.")
        fixed = np.zeros((n, 3), dtype=bool)
        forces = np.zeros((n, 3))
        for ld in loads:
            faces = select_faces(mesh, ld["target"])
            v = {k: float(x) for k, x in ld.get("values", {}).items()}
            if ld["kind"] == "encastrement":
                fixed[np.unique(faces)] = True
            elif ld["kind"] == "force":
                forces += fea.surface_force(mesh.nodes, faces, [v.get("fx", 0), v.get("fy", 0), v.get("fz", 0)])
            elif ld["kind"] == "pression":
                forces += fea.surface_pressure(mesh.nodes, faces, _outward(mesh, ld["target"]), v.get("p", 0))
            else:
                raise StudyError(f"Chargement « {ld['kind']} » impossible en statique.")
        if not fixed.any():
            raise StudyError("Ajoute au moins un encastrement : sinon la pièce n'est pas maintenue.")
        if not forces.any():
            warnings.append("Aucun effort appliqué : résultats nuls.")
        res = fea.solve_static(mesh.nodes, mesh.tets, E, nu, fixed, forces)
        umag = np.linalg.norm(res["u"], axis=1)
        re = float(material.get("Re", 0) or 0)
        vm_max = float(res["vm"].max())
        summary = {
            "deplacement_max_mm": float(umag.max()),
            "von_mises_max_MPa": vm_max,
            "von_mises_p99_MPa": float(np.percentile(res["vm"], 99)),
            "coefficient_securite": (re / vm_max) if vm_max > 0 and re > 0 else None,
            "effort_applique_N": forces.sum(axis=0).tolist(),
            "reaction_N": (-res["reaction"][fixed.any(axis=1)].sum(axis=0)).tolist(),
        }
        fields = {"u": res["u"], "umag": umag, "vm": res["vm"]}
        metrics = {"deplacement_max_mm": summary["deplacement_max_mm"], "von_mises_p99_MPa": summary["von_mises_p99_MPa"]}
        if re > 0 and vm_max > re:
            warnings.append(f"Contrainte maximale {vm_max:.0f} MPa > Re = {re:.0f} MPa : plastification probable.")
        top = int(np.argmax(res["vm"]))
        if fixed[top].any() or res["vm"][top] > 1.5 * summary["von_mises_p99_MPa"]:
            warnings.append("Le maximum de Von Mises est très localisé (encastrement ou angle vif) : il peut s'agir "
                            "d'une singularité numérique. Juge plutôt la valeur p99 et ajoute un congé si besoin.")
    elif kind == "thermique":
        k = float(material.get("k_th", 0) or 0) / 1000.0  # W/(m·K) → W/(mm·K)
        if k <= 0:
            k = 0.05
            warnings.append("Conductivité absente du matériau : 50 W/(m·K) utilisée.")
        fixed_T: dict[int, float] = {}
        conv, flux = [], []
        for ld in loads:
            faces = select_faces(mesh, ld["target"])
            v = {kk: float(x) for kk, x in ld.get("values", {}).items()}
            if ld["kind"] == "temperature":
                for node in np.unique(faces):
                    fixed_T[int(node)] = v.get("T", 20.0)
            elif ld["kind"] == "convection":
                conv.append((faces, v.get("h", 10.0) / 1e6, v.get("T_inf", 20.0)))
            elif ld["kind"] == "flux":
                flux.append((faces, v.get("q", 0.0) / 1e6))
            else:
                raise StudyError(f"Chargement « {ld['kind']} » impossible en thermique.")
        res = fea.solve_thermal(mesh.nodes, mesh.tets, k, fixed_T, conv, flux)
        T = res["T"]
        summary = {"T_min_C": float(T.min()), "T_max_C": float(T.max()), "chaleur_evacuee_W": res["heat_out_W"]}
        fields = {"T": T}
        metrics = {"T_max_C": summary["T_max_C"], "T_min_C": summary["T_min_C"]}
    else:
        raise StudyError(f"Type d'étude inconnu : {kind}")
    return fields, {**summary, "_metrics": metrics}, warnings


def run_study(step_path: Path, study: dict, material: dict,
              progress: Callable[[str], None] | None = None) -> StudyResult:
    say = progress or (lambda _m: None)
    res = StudyResult(study)
    mcfg = study.get("mesh", {})
    auto = bool(mcfg.get("auto_refine", True))
    tol = float(mcfg.get("tolerance", 3.0)) / 100
    max_iter = int(mcfg.get("max_iter", 4)) if auto else 1
    size = float(mcfg.get("size", 0) or 0)
    prev = None
    for it in range(max_iter):
        t0 = time.time()
        if size <= 0:  # taille initiale : 1/15 de la diagonale d'encombrement
            from konvergo.cad import read_step
            from konvergo.model.features import bounding_box

            x0, y0, z0, x1, y1, z1 = bounding_box(read_step(step_path))
            size = math.dist((x0, y0, z0), (x1, y1, z1)) / 15
        say(f"Maillage {it + 1}/{max_iter} : taille {size:.2f} mm…")
        mesh = mesh_step(step_path, size)
        if len(mesh.tets) > MAX_ELEMENTS:
            res.warnings.append(f"Raffinement arrêté : plus de {MAX_ELEMENTS} éléments.")
            break
        say(f"Calcul ({len(mesh.tets)} éléments, {len(mesh.nodes)} nœuds)…")
        fields, summary, warnings = solve_once(mesh, study, material)
        metrics = summary.pop("_metrics")
        res.iterations.append(Iteration(size, len(mesh.tets), len(mesh.nodes), metrics, time.time() - t0))
        res.mesh, res.fields, res.summary, res.warnings = mesh, fields, summary, warnings
        if prev is not None:
            change = max(abs(metrics[k] - prev[k]) / max(abs(prev[k]), 1e-12) for k in metrics)
            say(f"Variation {change * 100:.2f} % (objectif < {tol * 100:g} %)")
            if change < tol:
                res.converged = True
                break
        prev = metrics
        size *= 0.7
    if auto and not res.converged:
        res.warnings.append("Le maillage n'a pas convergé dans les limites fixées : résultats à prendre avec prudence.")
    res.summary["maillage"] = res.mesh.stats() if res.mesh is not None else {}
    res.summary["convergence"] = [{"taille_mm": i.size, "elements": i.elements, **i.metrics} for i in res.iterations]
    res.summary["converge"] = res.converged if auto else "raffinement non demandé"
    return res


def save_result(res: StudyResult, folder: Path) -> Path:
    """Champs nodaux et peau du maillage (.npz) + synthèse (.json)."""
    folder.mkdir(parents=True, exist_ok=True)
    m = res.mesh
    skin = np.concatenate([s.faces for s in m.surfaces])
    # chaque T6 → 4 triangles pour un affichage lissé des champs
    a, b, c, ab, bc, ca = (skin[:, i] for i in range(6))
    tris = np.concatenate([np.stack(t, axis=1) for t in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))])
    np.savez_compressed(folder / "resultat.npz", nodes=m.nodes, tris=tris,
                        **{k: v for k, v in res.fields.items()})
    data = {"study": res.study, "summary": res.summary, "warnings": res.warnings, "converged": res.converged}
    (folder / "resultat.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return folder


def load_result(folder: Path) -> tuple[dict, dict]:
    npz = np.load(folder / "resultat.npz")
    meta = json.loads((folder / "resultat.json").read_text(encoding="utf-8"))
    return {k: npz[k] for k in npz.files}, meta
