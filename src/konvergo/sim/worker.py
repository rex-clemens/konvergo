"""Processus de calcul séparé.

L'interface lance `konvergo sim-worker job.json` (ou konvergo-cli.exe dans
l'exécutable) : maillage et calcul tournent hors de la fenêtre, qui reste
réactive et ne se ferme pas si le mailleur plante. La progression est écrite
sur la sortie standard, une ligne par étape (« PROGRESS … », « DONE », « ERROR … »).
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path


def run_job(job_path: Path) -> int:
    from konvergo.sim.study import StudyError, run_study, save_result

    job = json.loads(Path(job_path).read_text(encoding="utf-8"))

    def say(msg: str) -> None:
        print(f"PROGRESS {msg}", flush=True)

    try:
        if job.get("mode") == "mesh":
            save_mesh_preview(Path(job["step"]), float(job["size"]), Path(job["out"]), say)
            print("DONE", flush=True)
            return 0
        if job["study"].get("type") == "openfoam":
            return _run_openfoam(job, say)
        if job["study"].get("type") == "salle":
            from konvergo.room import run_server_room, save_room

            res = run_server_room(job["study"], say)
            res["study"] = job["study"]
            save_room(res, Path(job["out"]))
            print("DONE", flush=True)
            return 0
        if job["study"].get("type") == "fluide":
            from konvergo.cfd import run_cfd_study, save_cfd

            res = run_cfd_study(Path(job["step"]), job["study"], say)
            res["study"] = job["study"]
            save_cfd(res, Path(job["out"]))
            print("DONE", flush=True)
            return 0
        res = run_study(Path(job["step"]), job["study"], job["material"], say)
        save_result(res, Path(job["out"]))
    except (StudyError, ValueError) as exc:
        print(f"ERROR {exc}", flush=True)
        return 2
    except Exception as exc:  # erreur inattendue : message lisible + trace pour le diagnostic
        print(f"ERROR {type(exc).__name__}: {exc}", flush=True)
        traceback.print_exc(file=sys.stderr)
        return 3
    print("DONE", flush=True)
    return 0


def save_mesh_preview(step: Path, size: float, out: Path, say=print) -> dict:
    """Maille sans calculer : peau du maillage + statistiques + liste des surfaces (pour les cibles)."""
    import numpy as np

    from konvergo.sim.mesh import mesh_step

    if size <= 0:
        from konvergo.cad import read_step
        from konvergo.model.features import bounding_box

        x0, y0, z0, x1, y1, z1 = bounding_box(read_step(step))
        size = ((x1 - x0) ** 2 + (y1 - y0) ** 2 + (z1 - z0) ** 2) ** 0.5 / 15
    say(f"Maillage : taille {size:.2f} mm…")
    m = mesh_step(step, size)
    skin = np.concatenate([s.faces for s in m.surfaces])
    a, b, c, ab, bc, ca = (skin[:, i] for i in range(6))
    tris = np.concatenate([np.stack(t, axis=1) for t in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))])
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "maillage.npz", nodes=m.nodes, tris=tris)
    info = {"stats": m.stats(),
            "surfaces": [{"id": s.tag, "type": s.kind, "bbox": [round(v, 3) for v in s.bbox], "faces": int(len(s.faces))}
                         for s in m.surfaces]}
    (out / "maillage.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    return info


def _run_openfoam(job: dict, say) -> int:
    import numpy as np

    from konvergo import openfoam as of
    from konvergo.cad import read_step

    out = Path(job["out"])
    case = out / "cas-openfoam"
    say("Écriture du cas OpenFOAM (STL, maillage, réglages)…")
    ref = of.write_case(read_step(Path(job["step"])), job["study"], case)
    runtime = of.detect_runtime()
    meta = {"study": job["study"], "kind": "openfoam", "converged": False, "warnings": [],
            "summary": {"reynolds": ref["Re"], "vitesse_entree_m_s": ref["U"], "fluide": ref["fluid"],
                        "cas_openfoam": str(case)}}
    if runtime is None:
        meta["warnings"].append("OpenFOAM n'est pas installé (WSL + Ubuntu) : le cas est écrit, prêt à être "
                                f"calculé avec ./Allrun ({case}). Voir Outils > Packs > OpenFOAM.")
        say("OpenFOAM non détecté : cas écrit sans calcul.")
    else:
        say(f"OpenFOAM détecté ({runtime['distro']}) : maillage et calcul, cela peut prendre plusieurs minutes…")
        of.run_case(case, runtime, lambda line: say(line[:160]) if line else None)
        meta["summary"].update(of.summarize(case, ref))
        meta["converged"] = True
        plane = of.read_plane(case)
        if plane is not None:
            np.savez_compressed(out / "resultat_openfoam.npz", points=plane[0], vitesse=plane[1])
    out.mkdir(parents=True, exist_ok=True)
    (out / "resultat.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print("DONE", flush=True)
    return 0


def worker_command(job_path: Path) -> list[str]:
    """Ligne de commande du processus de calcul (développement ou exécutable figé)."""
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).with_name("konvergo-cli.exe")
        return [str(exe), "sim-worker", str(job_path)]
    return [sys.executable, "-m", "konvergo", "sim-worker", str(job_path)]
