"""Packs : contenus optionnels installés à la demande (cœur léger + packs).

Un pack est une archive `.kvpack` (ZIP) avec un manifeste `pack.toml` à la racine :

    id = "materiaux-en"
    name = "Matériaux EN"
    version = "1.0.0"
    requires_api = "0.1"
    description = "…"
    provides = ["library", "formulas"]

et des dossiers facultatifs : formulas/ (TOML), library/ (TOML matériaux, outils, machines),
plugins/ (extensions), examples/ (projets), tables/ (données), tools/ (scripts, binaires).

Installé dans %APPDATA%\\Konvergo\\packs\\<id>\\ ; désactivable (fichier « DISABLED »).
Le catalogue des packs téléchargeables (data/packs/catalog.toml) donne pour chacun l'URL
et l'empreinte SHA-256 : un fichier altéré est refusé.
"""

from __future__ import annotations

import hashlib
import io
import shutil
import tomllib
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from konvergo import API_VERSION
from konvergo.paths import data_dir, user_dir

KINDS = ("formulas", "library", "plugins", "examples", "tables", "tools")


class PackError(Exception):
    pass


@dataclass
class PackInfo:
    id: str
    name: str
    version: str
    description: str = ""
    provides: list[str] = field(default_factory=list)
    requires_api: str = API_VERSION
    path: Path | None = None
    enabled: bool = True
    size_mb: float = 0.0
    url: str = ""
    sha256: str = ""


def packs_dir() -> Path:
    return user_dir() / "packs"


def _manifest(data: dict, path: Path | None = None) -> PackInfo:
    for key in ("id", "name", "version"):
        if key not in data:
            raise PackError(f"pack.toml : champ « {key} » manquant.")
    if not str(data["id"]).replace("-", "").replace("_", "").isalnum():
        raise PackError("Identifiant de pack invalide (lettres, chiffres, - et _).")
    return PackInfo(str(data["id"]), str(data["name"]), str(data["version"]), str(data.get("description", "")),
                    list(data.get("provides", [])), str(data.get("requires_api", API_VERSION)), path,
                    not (path / "DISABLED").exists() if path else True, float(data.get("size_mb", 0.0)),
                    str(data.get("url", "")), str(data.get("sha256", "")))


def installed() -> list[PackInfo]:
    base = packs_dir()
    out = []
    for manifest in sorted(base.glob("*/pack.toml")) if base.exists() else []:
        try:
            out.append(_manifest(tomllib.loads(manifest.read_text(encoding="utf-8")), manifest.parent))
        except (PackError, tomllib.TOMLDecodeError):
            continue
    return out


def content_dirs(kind: str) -> list[Path]:
    """Dossiers « kind » des packs installés et activés (pour les chargeurs de formules, bibliothèques…)."""
    return [p.path / kind for p in installed() if p.enabled and (p.path / kind).is_dir()]


def catalog() -> list[PackInfo]:
    path = data_dir() / "packs" / "catalog.toml"
    if not path.exists():
        return []
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return [_manifest(e) for e in data.get("pack", [])]


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def install_bytes(data: bytes, expected_sha256: str | None = None) -> PackInfo:
    """Installe un pack depuis le contenu d'une archive .kvpack (vérifications de sécurité incluses)."""
    from konvergo.plugins import api_compatible

    if expected_sha256 and sha256_of(data).lower() != expected_sha256.lower():
        raise PackError("Empreinte SHA-256 différente de celle du catalogue : fichier altéré ou incomplet, refusé.")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise PackError("Ce fichier n'est pas un pack Konvergo (archive ZIP invalide).") from exc
    names = zf.namelist()
    for name in names:  # pas de chemins absolus ni de « .. » (attaque « zip slip »)
        pp = PurePosixPath(name)
        if pp.is_absolute() or ".." in pp.parts or ":" in name:
            raise PackError(f"Chemin interdit dans le pack : {name}")
    if "pack.toml" not in names:
        raise PackError("pack.toml absent de la racine du pack.")
    info = _manifest(tomllib.loads(zf.read("pack.toml").decode("utf-8")))
    if not api_compatible(info.requires_api):
        raise PackError(f"Le pack « {info.name} » demande l'API {info.requires_api} ; Konvergo fournit {API_VERSION}.")
    target = packs_dir() / info.id
    tmp = packs_dir() / f".{info.id}.tmp"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    zf.extractall(tmp)
    if target.exists():
        shutil.rmtree(target)  # mise à jour : la nouvelle version remplace l'ancienne
    tmp.rename(target)
    info.path = target
    return info


def install_file(path: Path, expected_sha256: str | None = None) -> PackInfo:
    return install_bytes(Path(path).read_bytes(), expected_sha256)


def download(entry: PackInfo, progress=None, timeout: float = 60) -> PackInfo:
    """Télécharge un pack du catalogue (HTTPS uniquement) et l'installe après vérification SHA-256."""
    if not entry.url.startswith("https://"):
        raise PackError("Seuls les téléchargements HTTPS sont autorisés.")
    if not entry.sha256:
        raise PackError("Le catalogue ne donne pas d'empreinte SHA-256 pour ce pack : téléchargement refusé.")
    req = urllib.request.Request(entry.url, headers={"User-Agent": "Konvergo"})
    chunks, total = [], 0
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (HTTPS vérifié ci-dessus)
        while True:
            block = resp.read(1 << 20)
            if not block:
                break
            chunks.append(block)
            total += len(block)
            if progress:
                progress(total)
    return install_bytes(b"".join(chunks), entry.sha256)


def uninstall(pack_id: str) -> None:
    target = packs_dir() / pack_id
    if not (target / "pack.toml").exists():
        raise PackError(f"Pack « {pack_id} » non installé.")
    shutil.rmtree(target)


def set_enabled(pack_id: str, enabled: bool) -> None:
    target = packs_dir() / pack_id
    if not (target / "pack.toml").exists():
        raise PackError(f"Pack « {pack_id} » non installé.")
    flag = target / "DISABLED"
    if enabled and flag.exists():
        flag.unlink()
    elif not enabled:
        flag.write_text("désactivé par l'utilisateur\n", encoding="utf-8")


_TEXT_SUFFIXES = {".toml", ".md", ".txt", ".py", ".sh", ".ps1", ".json", ".csv", ".step", ".stp"}


def build(source: Path, out_dir: Path) -> tuple[Path, str]:
    """Construit un .kvpack à partir d'un dossier source (outil des développeurs de packs)."""
    source = Path(source)
    manifest = source / "pack.toml"
    if not manifest.exists():
        raise PackError(f"{manifest} introuvable.")
    info = _manifest(tomllib.loads(manifest.read_text(encoding="utf-8")))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{info.id}-{info.version}.kvpack"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(source.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                info_z = zipfile.ZipInfo(f.relative_to(source).as_posix(), date_time=(2026, 1, 1, 0, 0, 0))
                info_z.compress_type = zipfile.ZIP_DEFLATED
                data_f = f.read_bytes()
                if f.suffix.lower() in _TEXT_SUFFIXES:  # fins de ligne LF : même empreinte sous Windows et Linux
                    data_f = data_f.replace(bytes((13, 10)), bytes((10,)))  # CR LF -> LF
                zf.writestr(info_z, data_f)  # dates fixes : même source → même empreinte
    data = buf.getvalue()
    out.write_bytes(data)
    return out, sha256_of(data)


def example_dirs() -> list[tuple[str, Path]]:
    """Exemples apportés par les packs : (libellé, dossier)."""
    out = []
    for p in installed():
        if p.enabled and (p.path / "examples").is_dir():
            for proj in sorted((p.path / "examples").glob("*/konvergo.json")):
                out.append((f"{proj.parent.name} ({p.name})", proj.parent))
    return out
