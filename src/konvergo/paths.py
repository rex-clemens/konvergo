"""Emplacements des fichiers : données intégrées et dossier utilisateur.

Fonctionne aussi dans l'exécutable PyInstaller, où __file__ pointe vers le
dossier décompressé de l'application.
"""

from __future__ import annotations

import os
from pathlib import Path


def package_dir() -> Path:
    return Path(__file__).resolve().parent


def data_dir() -> Path:
    """Données livrées avec Konvergo (lecture seule)."""
    return package_dir() / "data"


def user_dir() -> Path:
    """Dossier de personnalisation de l'utilisateur.

    %APPDATA%\\Konvergo sous Windows. La variable KONVERGO_HOME permet de le
    déplacer (utile pour les tests et les installations portables).
    """
    override = os.environ.get("KONVERGO_HOME")
    if override:
        return Path(override)
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "Konvergo"
