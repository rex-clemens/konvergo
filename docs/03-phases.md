# 3. Ordre des modules et livrables par phase

## Pourquoi cet ordre

L'ordre suit trois critères : **valeur pour un premier utilisateur**, **risque technique**
et **ta compétence** (usinage, CNC). On commence par l'aval (méthodes), parce que c'est
là que l'open source est le plus faible et que tu peux juger la qualité du résultat
toi-même. Les fluides viennent en dernier : c'est le plus risqué sous Windows et le plus
éloigné du cœur.

```
Phase 0 ✔  Socle + MVP tournage (fait)
Phase 1    MVP utilisable par les camarades (installateur, 3D, PDF)
Phase 2    Méthodes tournage complètes
Phase 3    Bureau d'études : import STEP, mise en plan, nomenclature
Phase 4    Métrologie : plan de contrôle, mesures, scan vs CAO
Phase 5    Simulation structure (pièce sous charge) + maillage automatique
Phase 6    Mécanismes (bielle-manivelle, puis multicorps)
Phase 7    Fluides (refroidissement)
Phase 8    Fraisage 2,5 axes, écosystème d'extensions, offre B2B
```

## Contenu de chaque phase

### Phase 0 : socle et MVP (fait)
Projet JSON, formules, bibliothèques, extensions, arbre étagé → STEP → gamme → programme
ISO vérifié → coûts. Interface Qt, exécutable Windows, 55 tests automatiques.

### Phase 1 : MVP « testable par un camarade » (4 à 6 semaines)
- Installateur Inno Setup fonctionnel, taille réduite (< 120 Mo).
- Vue 3D de la pièce (tessellation OpenCASCADE affichée dans Qt OpenGL).
- Export PDF de la gamme et d'un **contrat de phase** simple.
- Paramètres : unités d'affichage, thème clair/sombre, dossier de projets par défaut.
- Saisie de bibliothèques depuis l'interface (matériaux, outils, machines).
- Gabarit de retour testeur et première session de tests (voir [05-tests-camarades.md](05-tests-camarades.md)).

### Phase 2 : méthodes tournage complètes
- Profils quelconques : gorges, cônes, arcs (G02/G03), profils rentrants (outil adapté).
- Reprise en 2ᵉ phase (pièce retournée) avec choix automatique de la prise.
- G96 avec limitation de vitesse, compensation de rayon G41/G42.
- Cycles G71/G70 en option, post-processeurs GSK 980 et Siemens 828D (en extensions).
- Validation croisée avec CAMotics ; comparaison des temps estimés et chronométrés.

### Phase 3 : bureau d'études
- Import STEP (OpenCASCADE), propriétés de masse, reconnaissance des pièces de révolution.
- Mise en plan automatique (vues, cotes des tronçons, tolérances, cartouche) en PDF/DXF.
- Nomenclature d'un petit assemblage (plusieurs pièces dans un projet), export CSV.
- Modèles de documents personnalisables (cartouche de l'école ou de l'entreprise).

### Phase 4 : métrologie
- Plan de contrôle généré à partir des tolérances (caractéristique, instrument, fréquence).
- Saisie des mesures (manuelle ou import CSV d'une MMT), conformité, Cp/Cpk.
- Comparaison nuage de points / STL mesuré avec le modèle nominal : recalage ICP
  (Open3D) et carte d'écarts colorée.

### Phase 5 : simulation structure (cas « pièce sous charge »)
- Arbre ou support sous charge : maillage Gmsh, calcul CalculiX, contraintes de Von Mises.
- **Maillage automatique** : raffinement là où l'erreur estimée est forte, jusqu'à ce que
  la contrainte maximale varie de moins de 2 % d'un maillage au suivant.
- Comparaison systématique avec la formule RDM correspondante (déjà dans la bibliothèque).

### Phase 6 : mécanismes (cas « mécanisme en mouvement »)
- Cinématique 2D maison : bielle-manivelle, came, positions, vitesses, accélérations.
- Puis dynamique multicorps (PyChrono) si son installation Windows est stabilisée.

### Phase 7 : fluides (cas « refroidissement »)
- D'abord la thermique et les corrélations (Nusselt) dans la bibliothèque de formules.
- Puis la conduction et la convection simples avec Elmer (installeur Windows disponible).
- Enfin un cas CFD guidé (écoulement dans un canal de refroidissement) avec OpenFOAM via
  WSL ou blueCFD.

### Phase 8 : élargissement
- Fraisage 2,5 axes (poches, contournages), éventuellement avec OpenCAMLib.
- Catalogue d'extensions, documentation de l'API pour des tiers, offre B2B (support,
  extensions sur mesure, formation).
