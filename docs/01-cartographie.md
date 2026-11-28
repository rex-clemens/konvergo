# 1. Cartographie : ce qui existe, et où Konvergo peut compter

État vérifié en novembre 2026. Les versions bougent vite : à revoir tous les six mois.

## 1.1 Outils commerciaux

| Domaine | Références du marché | Ce qu'il faut retenir |
|---|---|---|
| CAO + mise en plan | SolidWorks, CATIA (Dassault), NX (Siemens), Creo (PTC), Inventor, TopSolid (Missler), Onshape (cloud) | Très matures. Leur cœur, le modeleur paramétrique robuste, représente des décennies de travail. On ne les concurrence pas de front. |
| Tout-en-un CAO/FAO/CAE | Fusion (Autodesk), 3DEXPERIENCE, TopSolid (CAO + FAO + PDM) | La « convergence » existe déjà… mais elle est payante, souvent sur abonnement et parfois en ligne. |
| Simulation | Ansys, Abaqus, COMSOL, SimScale (cloud), Simcenter | Puissants, chers. Pour la préparation de maillage, l'automatisation est un argument de vente majeur. |
| FAO / méthodes | Mastercam, Esprit, hyperMILL, SolidCAM, TopSolid'Cam | Programmes d'usinage excellents, mais la gamme, les temps et les coûts vivent souvent dans l'ERP ou dans Excel. |
| Métrologie | PolyWorks, Calypso (Zeiss), PC-DMIS (Hexagon), Metrolog | Logiciels certifiés et liés aux machines (MMT, scanners). C'est un marché de spécialistes. |

## 1.2 Open source (ce qu'on peut réutiliser)

| Brique | État en 2026 | Licence | Usage pour Konvergo |
|---|---|---|---|
| **FreeCAD 1.1** (mars 2026) | Part Design, TechDraw, Assembly, FEM (CalculiX, Elmer, Gmsh, Netgen), CAM avec une nouvelle bibliothèque d'outils | LGPL-2.1+ | C'est la référence open source. Konvergo **échange avec FreeCAD** (STEP) au lieu de le refaire. |
| **OpenCASCADE (OCCT)** via **OCP** 8.0 | Noyau B-rep industriel ; roues Python Windows disponibles (cp312 vérifié) | LGPL-2.1 + exception / Apache-2.0 | **Noyau géométrique de Konvergo** (déjà utilisé : révolution, STEP). |
| build123d 0.13, CadQuery | CAO par script, très bonnes API | Apache-2.0 | Pour des scripts de modélisation ; pas dans l'exécutable, car trop de dépendances. |
| **Gmsh** 4.15 | Mailleur de référence, API Python, roues pip | GPL-2+ avec exception | Maillage (phase simulation), appelé dans un processus séparé. |
| **CalculiX** 2.22 | Solveur éléments finis (structure, thermique) ; binaires Windows | GPL-2 | Solveur de structure, appelé en processus séparé. |
| **Elmer** (versions 26.x) | Multiphysique (thermique, fluides simples) ; installeur Windows | GPL / LGPL | Thermique et refroidissement simple. |
| OpenFOAM | CFD de référence. Windows : officiellement via WSL ; natif via blueCFD ou les binaires MinGW d'ESI | GPL-3 | Fluides, en **dernier** : c'est l'intégration la plus risquée sous Windows. |
| Project Chrono / PyChrono | Dynamique multicorps ; Windows via conda seulement, problèmes signalés en 2025 | BSD-3 | Mécanismes complexes, plus tard. On commence par une cinématique 2D maison. |
| code_aster, Salome-Meca | Très complets (EDF), surtout sous Linux | GPL | Hors périmètre au début. |
| CloudCompare, Open3D | Comparaison nuage de points / maillage | GPL / MIT | Métrologie : écart entre la pièce mesurée et le modèle nominal (Open3D, MIT). |
| CAMotics, LinuxCNC | Simulation de G-code, commande numérique | GPL | Validation croisée des programmes. |
| PySide6 (Qt 6.12) | Interface de bureau | LGPL-3 | **Interface de Konvergo.** |

## 1.3 Où Konvergo peut réellement apporter quelque chose

Il faut le dire franchement : **la CAO 3D généraliste et la simulation générique sont déjà bien
couvertes** (FreeCAD en libre, de nombreux outils payants). Refaire SolidWorks seul est impossible,
et ce n'est pas utile.

Le vrai manque se trouve **entre** les outils, du côté méthodes :

1. **Le fil numérique des méthodes.** Partir d'une pièce et de ses exigences (matière,
   tolérances) pour arriver à une gamme, aux conditions de coupe, aux temps, au coût et au
   programme, avec **une trace de chaque choix**. Ni FreeCAD ni les FAO grand public ne
   produisent une gamme chiffrée et justifiée. Dans les petits ateliers, c'est souvent Excel.
2. **Des tolérances qui pilotent la fabrication puis le contrôle.** Exemple : « Ø20 h7 » devient
   la cote programmée Ø19,9895, puis une ligne du plan de contrôle, puis un critère
   d'acceptation de la mesure. Ce lien est rarement automatique dans les outils accessibles.
3. **Des formules métier ouvertes et vérifiables.** Une bibliothèque RDM, usinage et
   tolérances lisible, modifiable, testée et sourcée. Elle remplace les feuilles Excel
   invérifiables qui circulent dans les bureaux d'études.
4. **Des simulations guidées pour des cas types** (arbre sous charge, refroidissement,
   bielle-manivelle) plutôt qu'un pré-processeur générique. Konvergo prépare le maillage, le
   raffine automatiquement et compare le résultat à la formule analytique.
5. **Hors ligne, en français, gratuit, installable en un clic** : pour les écoles et les
   petits ateliers, c'est un vrai argument face aux abonnements en ligne.

**Positionnement proposé** : *« Konvergo, l'atelier numérique des méthodes : de la pièce
au programme et au contrôle, avec la preuve de chaque étape. »* La conception reste
volontairement légère (pièces paramétriques et import STEP) : la valeur est en aval.

## Sources

- [FreeCAD 1.1 : notes de version](https://wiki.freecad.org/Release_notes_1.1), [annonce](https://blog.freecad.org/2026/03/25/freecad-version-1-1-released/)
- [OCP (cadquery-ocp) sur PyPI](https://pypi.org/project/cadquery-ocp), [build123d](https://pypi.org/p/build123d)
- [Licence Gmsh (GPL avec exception)](https://www.gmsh.info), [discussion sur la licence de l'API](https://onelab.info/pipermail/gmsh/2019/013344.html)
- [CalculiX 2.22](https://dhondt.de/), [CalculiX sous Windows](https://calculix.discourse.group/t/calculix-for-windows/2878)
- [Elmer FEM](https://github.com/ElmerCSC/elmerfem), [Wikipédia](https://en.wikipedia.org/wiki/Elmer_FEM_solver)
- [OpenFOAM sous Windows (openfoam.org)](https://openfoam.org/download/windows/), [blueCFD-Core](https://bluecfd.github.io/Core/News), [binaires MinGW d'ESI](https://develop.openfoam.com/Development/openfoam/-/wikis/precompiled/windows)
- [Installation de PyChrono](https://api.projectchrono.org/pychrono_installation.html), [problèmes Windows signalés](https://groups.google.com/g/projectchrono/c/kuc5Mr2bb3k)
