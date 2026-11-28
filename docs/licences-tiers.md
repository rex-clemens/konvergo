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

Composants prévus, appelés en **processus séparé** (aucun lien dans le code de Konvergo) :
Gmsh (GPL-2+ avec exception), CalculiX (GPL-2), Elmer (GPL/LGPL), OpenFOAM (GPL-3).
S'ils sont livrés avec l'installateur : fournir leur licence et l'accès à leurs sources.

> **À faire avant la première distribution publique** : générer automatiquement un
> fichier `THIRD-PARTY-NOTICES.txt` dans l'installateur, avec le texte complet de
> chaque licence.
