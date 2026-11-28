# Produire l'exécutable et l'installateur Windows

## Prérequis (une fois)
1. Python 3.12 (64 bits) : <https://www.python.org/downloads/windows/>
2. Environnement de développement, depuis la racine du dépôt :
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python -m pip install -e ".[cad,gui,sim,dev]"
   ```
3. Inno Setup 6, pour l'installateur :
   ```powershell
   winget install JRSoftware.InnoSetup
   ```

## Construire
```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```
Le script enchaîne quatre étapes et s'arrête à la première erreur :
1. **tests** (`pytest`) : on ne construit jamais une version qui ne passe pas ses tests ;
2. **PyInstaller** (`packaging/konvergo.spec`) → `dist\Konvergo\` avec `Konvergo.exe`
   (fenêtre) et `konvergo-cli.exe` (console) ;
3. **test de fumée** : l'exécutable construit crée et calcule le projet d'exemple ;
4. **Inno Setup** (`packaging/installer.iss`) → `packaging\output\Konvergo-Setup-<version>.exe`.

## Comment ça marche (en bref)
- **PyInstaller** rassemble l'interpréteur Python, le code de Konvergo, ses données et
  les DLL (Qt, OpenCASCADE) dans un dossier. Rien n'est à installer sur le PC cible.
- **Inno Setup** emballe ce dossier dans un installateur classique : raccourcis, menu
  Démarrer, désinstallation, installation possible sans droits administrateur.
- **Mises à jour** : l'`AppId` de `installer.iss` ne change jamais. Lancer un installateur
  plus récent remplace donc la version installée, sans toucher aux données
  utilisateur (`%APPDATA%\Konvergo`).

## Publier une version
1. Mettre à jour la version dans `pyproject.toml`, `src/konvergo/__init__.py` et
   `packaging/version_info.txt`.
2. `packaging\build.ps1`, puis tester l'installateur sur un PC **sans Python**.
3. Créer une *release* GitHub avec l'installateur et les notes de version (cas validés).

Plus tard (phase 1) : un menu « Rechercher une mise à jour » qui interroge les releases
GitHub, uniquement à la demande, pour que l'application reste utilisable hors ligne.

## Points connus
- Taille actuelle : ~321 Mo décompressés (OpenCASCADE ~170 Mo, Qt ~95 Mo). Objectif de
  la phase 1 : installateur < 120 Mo.
- **Windows SmartScreen** affichera « éditeur inconnu » tant que l'exécutable n'est pas
  signé. Un certificat de signature de code est à prévoir avant la cible B2B.
