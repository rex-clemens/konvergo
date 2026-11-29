"""Bibliothèques de données (matériaux, machines, outils, normes).

Chaque catégorie est un fichier TOML intégré à Konvergo, que l'utilisateur
peut compléter : un fichier du même nom dans %APPDATA%\\Konvergo\\library\\
ajoute des entrées ou remplace celles qui ont le même identifiant. Les
remplacements sont listés dans `overrides` pour rester traçables.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from konvergo.paths import data_dir, user_dir

CATEGORIES = ("materials", "machines", "tools")


class LibraryError(Exception):
    pass


@dataclass
class Library:
    materials: dict[str, dict] = field(default_factory=dict)
    machines: dict[str, dict] = field(default_factory=dict)
    tools: dict[str, dict] = field(default_factory=dict)
    iso286: dict = field(default_factory=dict)
    overrides: list[str] = field(default_factory=list)
    load_errors: list[str] = field(default_factory=list)
    tables: dict[str, dict] = field(default_factory=dict)  # tables de données des packs (normes, catalogues)

    @classmethod
    def load(cls, include_user: bool = True) -> "Library":
        lib = cls()
        builtin = data_dir() / "library"
        for cat in CATEGORIES:
            getattr(lib, cat).update(_read(builtin / f"{cat}.toml"))
        lib.iso286 = _read(builtin / "iso286.toml")
        if include_user:
            from konvergo.packs import content_dirs

            for folder in content_dirs("library"):  # bibliothèques des packs (avant l'utilisateur)
                for cat in CATEGORIES:
                    path = folder / f"{cat}.toml"
                    if path.exists():
                        try:
                            getattr(lib, cat).update(_read(path))
                        except (tomllib.TOMLDecodeError, OSError) as exc:
                            lib.load_errors.append(f"{path} : {exc}")
            for folder in content_dirs("tables"):
                for path in sorted(folder.glob("*.toml")):
                    try:
                        lib.tables[path.stem] = _read(path)
                    except (tomllib.TOMLDecodeError, OSError) as exc:
                        lib.load_errors.append(f"{path} : {exc}")
            user = user_dir() / "library"
            for cat in CATEGORIES:
                path = user / f"{cat}.toml"
                if not path.exists():
                    continue
                try:
                    extra = _read(path)
                except (tomllib.TOMLDecodeError, OSError) as exc:
                    lib.load_errors.append(f"{path} : {exc}")
                    continue
                target = getattr(lib, cat)
                for key, value in extra.items():
                    if key in target:
                        lib.overrides.append(f"{cat}.{key}")
                    target[key] = value
        return lib

    def material(self, key: str) -> dict:
        return self._get("materials", key)

    def machine(self, key: str) -> dict:
        return self._get("machines", key)

    def tool(self, key: str) -> dict:
        return self._get("tools", key)

    def _get(self, category: str, key: str) -> dict:
        items = getattr(self, category)
        if key not in items:
            known = ", ".join(sorted(items)) or "aucune"
            raise LibraryError(f"{category} : {key!r} inconnu (disponibles : {known})")
        return items[key]


def _read(path: Path) -> dict:
    with Path(path).open("rb") as fh:
        return tomllib.load(fh)
