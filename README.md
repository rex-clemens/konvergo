<p align="center">
  <img src="assets/branding/png/konvergo-logo-horizontal-color-1000px.png" alt="Konvergo" width="420">
</p>

<p align="center"><b>De l'idée à la fabrication, dans un seul projet.</b><br>
Application de bureau Windows, libre (MPL-2.0), hors ligne.</p>

---

Konvergo relie ce que les ingénieurs font aujourd'hui dans des logiciels séparés :
conception, bureau d'études, métrologie, simulation et bureau des méthodes. Chaque
résultat découle du projet et peut être vérifié.

> **État : version 0.1 (MVP).** Une chaîne complète fonctionne pour les **pièces de
> tournage**. Elle part d'un arbre étagé défini par ses cotes et tolérances, et produit :
> le modèle 3D (STEP), les calculs RDM, la gamme, les temps et coûts, puis le programme
> ISO, **contrôlé par un simulateur indépendant**. Les autres modules arrivent par phases
> ([feuille de route](docs/06-feuille-de-route.md)).

![Konvergo 0.1](docs/images/konvergo-mvp.png)

## Essayer (développement)

```powershell
git clone https://github.com/ashbornarise/Konvergo.git
cd Konvergo
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[cad,gui,dev]"

.\.venv\Scripts\konvergo                          # interface graphique
.\.venv\Scripts\konvergo new C:\temp\mon-arbre     # projet à partir de l'exemple
.\.venv\Scripts\konvergo build C:\temp\mon-arbre   # calcule tout → C:\temp\mon-arbre\out\
.\.venv\Scripts\python -m pytest                   # tests automatiques
```

`out/` contient : `piece.step`, `gamme.md`, `O0001.nc` (programme ISO) et `rapport.json`.

## Produire l'exécutable Windows

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```
Le script enchaîne tests → `dist\Konvergo\Konvergo.exe` → test de l'exécutable →
installateur (si Inno Setup est installé). Détails : [docs/build-windows.md](docs/build-windows.md).

## Ce que fait la version 0.1

| Module | Disponible | Prochaine étape |
|---|---|---|
| Conception | Arbre étagé paramétrique, solide OpenCASCADE, export STEP vérifié | Vue 3D, import STEP |
| Bureau d'études | Tolérances ISO 286 (f, g, h, js / IT5-11), calculs RDM reliés aux cotes | Mise en plan PDF/DXF, nomenclature |
| Méthodes | Gamme, conditions de coupe, puissance, rugosité, temps, coûts, programme ISO vérifié | Gorges, arcs, G96/G41, reprise, contrat de phase |
| Métrologie | — | Plan de contrôle, mesures, scan vs CAO |
| Simulation | Formules RDM | Structure (Gmsh + CalculiX), mécanismes, fluides |
| Socle | Projets JSON versionnables, 18 formules testées, bibliothèques, extensions, interface Qt, exe Windows | Installateur, paramètres |

⚠️ **Sécurité** : un programme généré doit être simulé sur la commande et validé par une
personne qualifiée avant tout usinage.

## Documentation

1. [Cartographie de l'existant](docs/01-cartographie.md) : où Konvergo apporte quelque chose
2. [Architecture, choix techniques, MVP, licence](docs/02-architecture.md)
3. [Ordre des modules et livrables](docs/03-phases.md)
4. [Validation sur cas de référence](docs/04-validation.md)
5. [Plan de test avec les camarades](docs/05-tests-camarades.md)
6. [Feuille de route](docs/06-feuille-de-route.md)

Référence : [formules](docs/formules.md) · [extensions (API)](docs/extensions.md) ·
[personnalisation](docs/personnalisation.md) · [glossaire](docs/glossaire.md) ·
[licences tierces](docs/licences-tiers.md)

## Structure du dépôt

```
src/konvergo/
  formulas/        moteur de formules sûr (+ cas de test embarqués)
  turning/         pièce de révolution, gamme, post-processeur ISO, simulateur
  cad/             OpenCASCADE : solide, STEP (écriture + relecture)
  gui/             interface Qt (PySide6)
  data/            formules, bibliothèques (matériaux, machines, outils, ISO 286), exemple, logo
  project.py       format de projet  ·  pipeline.py  chaîne complète  ·  plugins.py  extensions
examples/plugins/  extension d'exemple (clavettes)
packaging/         PyInstaller, Inno Setup, script de construction, icône
tests/             tests automatiques (pytest)
docs/              documentation
assets/branding/   logo (SVG, PNG)
```

## Licence

[Mozilla Public License 2.0](LICENSE) : les améliorations de Konvergo restent libres ; les
extensions peuvent être libres ou propriétaires. Justification dans
[docs/02-architecture.md](docs/02-architecture.md#23-licence--mpl-20-recommandée-et-appliquée).
Contribuer : [CONTRIBUTING.md](CONTRIBUTING.md).
