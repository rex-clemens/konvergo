<p align="center">
  <img src="assets/branding/png/konvergo-logo-horizontal-color-1000px.png" alt="Konvergo" width="420">
</p>

<p align="center"><b>De l'idée à la fabrication, dans un seul projet.</b><br>
Application de bureau Windows, libre (MPL-2.0), hors ligne.</p>

---

Konvergo relie ce que les ingénieurs font aujourd'hui dans des logiciels séparés :
conception, bureau d'études, métrologie, simulation et bureau des méthodes. Chaque
résultat découle du projet et peut être vérifié.

> **État : version 0.1 (MVP).** Deux types de pièces :
> - **Pièce de tournage** : tronçons, tolérances ISO, gorges, perçage axial, filetage. Konvergo produit le
>   modèle 3D (STEP), la gamme, les temps et coûts, puis le programme ISO **contrôlé par un simulateur indépendant**.
> - **Pièce prismatique (modeleur 3D par fonctions)** : paramètres, blocs, extrusions et révolutions d'esquisse,
>   poches, perçages répétés, congés, chanfreins, import STEP. Konvergo produit la masse, le brut estimé et le STEP.
>
> Interface en **ateliers** : Conception, Méthodes, Maillage, Simulation, Mouvement, Studio ([guide](docs/guide-ateliers.md)).
> Dans les deux cas, tes **preuves** (calculs RDM, exigences) sont reliées aux cotes. Les autres modules arrivent
> par phases ([feuille de route](docs/06-feuille-de-route.md)). Guide : [docs/guide-conception.md](docs/guide-conception.md).

![Konvergo 0.1](docs/images/konvergo-modeleur.png)

![Konvergo 0.1, tournage](docs/images/konvergo-tournage.png)

## Essayer (développement)

```powershell
git clone https://github.com/ashbornarise/Konvergo.git
cd Konvergo
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[cad,gui,sim,dev]"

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
| Conception | **Modeleur 3D par fonctions** (paramètres, bloc, cylindre, extrusion, révolution, perçage, congé, chanfrein, import STEP, IGES, BREP, STL et .zip), **esquisseur graphique**, arêtes choisies à la souris ; **pièces de tournage** (tronçons, gorges, perçage, filetage) ; export STEP vérifié | Contraintes d'esquisse, assemblages |
| Bureau d'études | Tolérances ISO 286 (f, g, h, js / IT5-11), **onglet Preuves** : tes vérifications reliées à tes cotes | Mise en plan PDF/DXF, nomenclature |
| Méthodes | Tournage (dressage, perçage, ébauche, finition, gorges, filetage G76, tronçonnage) et **fraisage 2,5 axes** (surfaçage, ébauche par niveaux, finition, perçage G83) ; temps, coûts ; programmes ISO vérifiés par simulation | Arcs, G96/G41, reprises, fraisage multi-phases, contrat de phase |
| Métrologie | — | Plan de contrôle, mesures, scan vs CAO |
| Simulation | **Éléments finis** statiques et thermiques (T10, validés), maillage Gmsh avec **amélioration automatique** ; **CFD 2D** laminaire validée (Poiseuille, Ghia, Nusselt) donnant h pour la thermique ; **CFD 3D turbulente avec OpenFOAM** (cas généré automatiquement, calcul dans WSL) ; **salle de serveurs** (convection mixte validée de Vahl Davis, baies, allées chaudes/froides, confinement, indicateurs ASHRAE, RCI, RTI, bilan d'énergie, lignes de courant) ; **mouvement** (bielle-manivelle, quadrilatère), animation, courbes, vidéo GIF | Salle 3D (OpenFOAM « buoyant »), dynamique multicorps |
| Studio | Photos haute définition (jusqu'à 4K, fond transparent ou dégradé) | Rendu réaliste |
| Socle | Écran d'accueil et projets récents, recalcul automatique, projets JSON versionnables, **archives de projet .kvz**, 18 formules testées, bibliothèque personnelle (matériaux créés dans l'interface), extensions, installateur Windows | Paramètres, unités |

⚠️ **Sécurité** : un programme généré doit être simulé sur la commande et validé par une
personne qualifiée avant tout usinage.

## Packs

Le cœur de Konvergo reste léger ; les contenus optionnels (matériaux, normes, extensions, outils comme OpenFOAM) s'installent en **packs** vérifiés par SHA-256 : Outils > Packs, ou `konvergo packs available` puis `konvergo packs install <id>`. Créer un pack : `konvergo packs build <dossier>` (voir [docs/guide-ateliers.md](docs/guide-ateliers.md)).

## Documentation

1. [Cartographie de l'existant](docs/01-cartographie.md) : où Konvergo apporte quelque chose
2. [Architecture, choix techniques, MVP, licence](docs/02-architecture.md)
3. [Ordre des modules et livrables](docs/03-phases.md)
4. [Validation sur cas de référence](docs/04-validation.md)
5. [Plan de test avec les camarades](docs/05-tests-camarades.md)
6. [Feuille de route](docs/06-feuille-de-route.md)
7. [Plan d'acquisition des normes, conventions et spécifications](docs/plan-normes.md)
8. [Laboratoire salles de serveurs : références (règlement UE, guide JRC, OCP)](docs/labo-references.md)

Référence : [formules](docs/formules.md) · [extensions (API)](docs/extensions.md) ·
[personnalisation](docs/personnalisation.md) · [glossaire](docs/glossaire.md) ·
[licences tierces](docs/licences-tiers.md)

## Structure du dépôt

```
src/konvergo/
  formulas/        moteur de formules sûr (+ cas de test embarqués)
  turning/         pièce de révolution (gorges, perçage, filetage), gamme, post-processeur ISO, simulateur
  model/           modeleur 3D par fonctions (paramètres, fonctions, reconstruction)
  sim/             maillage (Gmsh), solveur éléments finis T10, études, processus de calcul
  motion.py        cinématique des mécanismes  ·  versions.py  historique des versions
  cad/             OpenCASCADE : solide, STEP (écriture + relecture), maillage d'affichage
  gui/             interface Windows (menus, arbre de construction, propriétés, vue 3D OpenGL)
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
