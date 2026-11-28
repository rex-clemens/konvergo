"""Historique des versions d'un projet.

Chaque version est une copie horodatée de konvergo.json, avec un message,
dans le dossier caché .versions/ du projet. Simple, lisible, sans outil
externe ; un projet peut aussi être suivi avec Git (format texte).
Restaurer une version enregistre d'abord l'état courant : on ne perd jamais rien.
"""

from __future__ import annotations

import datetime as _dt
import difflib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from konvergo.project import PROJECT_FILE, Project, ProjectError

VERSIONS_DIR = ".versions"


@dataclass
class Version:
    id: str
    date: str
    message: str
    path: Path


def _dir(project: Project) -> Path:
    if project.path is None:
        raise ProjectError("Enregistre d'abord le projet pour gérer ses versions.")
    return project.path / VERSIONS_DIR


def save_version(project: Project, message: str) -> Version:
    folder = _dir(project)
    folder.mkdir(parents=True, exist_ok=True)
    now = _dt.datetime.now()
    vid = now.strftime("%Y%m%d-%H%M%S-%f")
    # l'horloge peut renvoyer deux fois la même heure : une version ne doit JAMAIS en écraser une autre
    base, k = vid, 1
    while (folder / f"{vid}.json").exists():
        vid = f"{base}{k:02d}"
        k += 1
    data = project.to_dict()
    data["_version"] = {"id": vid, "date": now.isoformat(timespec="seconds"), "message": message.strip() or "(sans message)"}
    path = folder / f"{vid}.json"
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return Version(vid, data["_version"]["date"], data["_version"]["message"], path)


def list_versions(project: Project) -> list[Version]:
    folder = _dir(project)
    out = []
    for path in sorted(folder.glob("*.json"), reverse=True) if folder.exists() else []:
        try:
            meta = json.loads(path.read_text(encoding="utf-8")).get("_version", {})
        except json.JSONDecodeError:
            continue
        out.append(Version(meta.get("id", path.stem), meta.get("date", ""), meta.get("message", ""), path))
    return out


def load_version(version: Version, project_path: Path) -> Project:
    data = json.loads(version.path.read_text(encoding="utf-8"))
    data.pop("_version", None)
    return Project.from_dict(data, project_path)


def diff(project: Project, version: Version) -> str:
    """Différences entre la version et l'état courant (format unifié)."""
    old = json.loads(version.path.read_text(encoding="utf-8"))
    old.pop("_version", None)
    a = json.dumps(old, indent=2, ensure_ascii=False).splitlines()
    b = json.dumps(project.to_dict(), indent=2, ensure_ascii=False).splitlines()
    lines = list(difflib.unified_diff(a, b, f"version {version.id}", "état actuel", lineterm="", n=2))
    return "\n".join(lines) if lines else "Aucune différence."


def restore(project: Project, version: Version) -> Project:
    """Restaure une version (l'état courant est d'abord sauvegardé comme version)."""
    save_version(project, f"Avant restauration de {version.id}")
    restored = load_version(version, project.path)
    restored.save()
    return restored


def is_version_file(path: Path) -> bool:
    return path.parent.name == VERSIONS_DIR and re.fullmatch(r"\d{8}-\d{6}-\d+", path.stem) is not None


__all__ = ["PROJECT_FILE", "Version", "diff", "list_versions", "load_version", "restore", "save_version"]
