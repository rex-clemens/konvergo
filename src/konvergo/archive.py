"""Archives : échanger un projet complet (.kvz) ou recevoir des fichiers CAO zippés.

- Archive de projet ``.kvz`` : un zip qui contient ``konvergo.json`` à la racine, les fichiers
  importés (``imports/``), l'historique (``.versions/``) et, si on le demande, les résultats
  (``out/``). On l'envoie par courriel ou on la dépose sur un serveur ; Konvergo la rouvre telle quelle.
- Archive de fichiers CAO ``.zip`` (envoi d'un client, d'un fournisseur, d'une bibliothèque en
  ligne) : Konvergo en extrait les fichiers STEP, IGES, BREP et STL.

Toute extraction est protégée : chemins absolus et « .. » refusés, taille et nombre de fichiers
plafonnés (une archive piégée ne peut ni écrire hors du dossier ni remplir le disque).
"""

from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from konvergo.cad import CAD_FORMATS
from konvergo.project import PROJECT_FILE

ARCHIVE_SUFFIX = ".kvz"
MAX_FILES = 20_000
MAX_TOTAL_BYTES = 8 * 1024**3       # 8 Go décompressés au plus
MAX_RATIO = 200                     # rapport de compression suspect (bombe zip)
_ZIP_DATE = (2020, 1, 1, 0, 0, 0)
_SKIP_DIRS = {"__pycache__", ".git"}


class ArchiveError(Exception):
    pass


@dataclass
class ArchiveContent:
    kind: str                         # "projet", "cao" ou "vide"
    root: str = ""                    # préfixe du projet dans l'archive (projet dans un sous-dossier)
    cad_files: list[str] = field(default_factory=list)
    project_name: str = ""


def _members(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > MAX_FILES:
        raise ArchiveError(f"Archive refusée : plus de {MAX_FILES} fichiers.")
    total = 0
    for i in infos:
        name = PurePosixPath(i.filename.replace("\\", "/"))
        if name.is_absolute() or ".." in name.parts or (name.parts and ":" in name.parts[0]):
            raise ArchiveError(f"Archive refusée : chemin dangereux « {i.filename} ».")
        if i.compress_size and i.file_size / i.compress_size > MAX_RATIO and i.file_size > 50 * 1024**2:
            raise ArchiveError(f"Archive refusée : compression anormale pour « {i.filename} ».")
        total += i.file_size
    if total > MAX_TOTAL_BYTES:
        raise ArchiveError("Archive refusée : contenu décompressé trop volumineux.")
    return infos


def inspect(path: Path) -> ArchiveContent:
    """Dit ce que contient une archive, sans rien extraire."""
    try:
        with zipfile.ZipFile(path) as zf:
            infos = _members(zf)
            names = [i.filename.replace("\\", "/") for i in infos]
            projects = sorted((n for n in names if PurePosixPath(n).name == PROJECT_FILE
                               and ".versions" not in PurePosixPath(n).parts), key=lambda n: n.count("/"))
            if projects:
                root = str(PurePosixPath(projects[0]).parent)
                root = "" if root == "." else root + "/"
                try:
                    name = json.loads(zf.read(projects[0]).decode("utf-8")).get("name", "")
                except (ValueError, UnicodeDecodeError) as exc:
                    raise ArchiveError(f"{PROJECT_FILE} illisible dans l'archive : {exc}") from exc
                return ArchiveContent("projet", root=root, project_name=name)
            cad = [n for n in names if PurePosixPath(n).suffix.lower() in CAD_FORMATS
                   and not PurePosixPath(n).name.startswith("._")]   # métadonnées macOS
            return ArchiveContent("cao" if cad else "vide", cad_files=cad)
    except zipfile.BadZipFile as exc:
        raise ArchiveError(f"Ce fichier n'est pas une archive zip valide : {exc}") from exc


def _extract(zf: zipfile.ZipFile, members: list[str], strip: str, dest: Path) -> list[Path]:
    dest = dest.resolve()
    out = []
    for name in members:
        rel = name[len(strip):] if strip and name.startswith(strip) else name
        target = (dest / rel).resolve()
        if dest not in target.parents:
            raise ArchiveError(f"Archive refusée : « {name} » sortirait du dossier de destination.")
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(name) as src, open(target, "wb") as dst:
            while chunk := src.read(1 << 20):
                dst.write(chunk)
        out.append(target)
    return out


def extract_project(path: Path, dest: Path) -> Path:
    """Extrait une archive de projet dans ``dest`` (qui doit être vide) ; renvoie le dossier du projet."""
    content = inspect(path)
    if content.kind != "projet":
        raise ArchiveError("Cette archive ne contient pas de projet Konvergo (konvergo.json absent).")
    dest = Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise ArchiveError(f"Le dossier de destination n'est pas vide : {dest}")
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as zf:
        members = [i.filename for i in _members(zf) if i.filename.replace("\\", "/").startswith(content.root)]
        _extract(zf, members, content.root, dest)
    return dest


def extract_cad(path: Path, dest: Path) -> list[Path]:
    """Extrait les fichiers CAO d'une archive dans ``dest`` (arborescence conservée)."""
    content = inspect(path)
    if content.kind != "cao":
        raise ArchiveError("Aucun fichier CAO (STEP, IGES, BREP, STL) dans cette archive.")
    with zipfile.ZipFile(path) as zf:
        _members(zf)
        return _extract(zf, content.cad_files, "", Path(dest))


def pack_project(project_dir: Path, dest: Path | None = None, include_results: bool = False) -> Path:
    """Crée l'archive ``.kvz`` d'un projet. Dates fixées : même projet, même archive."""
    project_dir = Path(project_dir)
    if not (project_dir / PROJECT_FILE).exists():
        raise ArchiveError(f"Pas de projet Konvergo dans {project_dir}")
    if dest is None:
        dest = project_dir.parent / (project_dir.name + ARCHIVE_SUFFIX)
    dest = Path(dest)
    files = []
    for f in sorted(project_dir.rglob("*")):
        rel = f.relative_to(project_dir)
        if not f.is_file() or _SKIP_DIRS & set(rel.parts) or f.resolve() == dest.resolve():
            continue
        if rel.parts[0] == "out" and not include_results:
            continue
        files.append((f, rel.as_posix()))
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for f, arc in files:
            info = zipfile.ZipInfo(arc, date_time=_ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, f.read_bytes())
    return dest


__all__ = ["ARCHIVE_SUFFIX", "ArchiveContent", "ArchiveError", "extract_cad", "extract_project", "inspect",
           "pack_project"]
