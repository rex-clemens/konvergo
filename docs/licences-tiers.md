# Composants tiers et licences

Konvergo est distribué sous **MPL-2.0** (fichier `LICENSE`). L'exécutable Windows embarque
les composants ci-dessous, sous leur propre licence.

| Composant | Rôle | Licence | Obligation lors de la distribution |
|---|---|---|---|
| Python 3.12 | Interpréteur | PSF License | Mention de la licence |
| OpenCASCADE Technology | Noyau géométrique | LGPL-2.1 avec exception | DLL remplaçables (c'est le cas), mention, lien vers les sources |
| OCP / cadquery-ocp | Liaisons Python d'OpenCASCADE | Apache-2.0 | Mention de la licence |
| Qt 6 / PySide6 | Interface graphique | LGPL-3.0 | DLL remplaçables (c'est le cas), mention, lien vers les sources |
| NumPy | Calcul numérique | BSD-3-Clause | Mention de la licence |
| SciPy | Résolution des systèmes creux (éléments finis) | BSD-3-Clause | Mention de la licence |
| Gmsh 4.15 | Maillage volumique (appelé dans le processus de calcul `konvergo-cli sim-worker`) | GPL-2.0+ avec exception | `konvergo-cli.exe` lie Gmsh : cet exécutable est distribué sous les conditions de la GPL (le code de Konvergo, MPL-2.0, est compatible) ; sources de Konvergo publiques, lien vers les sources de Gmsh |
| pyqtgraph / PyOpenGL | Affichage 3D | MIT / BSD | Mention de la licence |
| Pillow | Images et vidéos GIF | MIT-CMU (HPND) | Mention de la licence |
| Shapely (GEOS) | Géométrie 2D du fraisage et de la CFD | BSD-3-Clause / LGPL-2.1 (GEOS) | Mention, DLL GEOS remplaçable |

Le solveur éléments finis est écrit dans Konvergo (MPL-2.0). Composants envisagés pour la suite, en
**processus séparé** : Elmer (GPL/LGPL), OpenFOAM (GPL-3) pour la mécanique des fluides.
S'ils sont livrés avec l'installateur : fournir leur licence et l'accès à leurs sources.

> **À faire avant la première distribution publique** : générer automatiquement un
> fichier `THIRD-PARTY-NOTICES.txt` dans l'installateur, avec le texte complet de
> chaque licence.
