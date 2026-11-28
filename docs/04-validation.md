# 4. Validation des résultats sur des cas de référence

Règle : **aucun résultat n'est livré sans un cas de référence qui le contrôle
automatiquement.** Chaque cas est un test (`tests/`) ou un cas embarqué (formules).

## 4.1 Déjà en place (automatique, `pytest`)

| Domaine | Référence | Critère |
|---|---|---|
| Formules (18) | Cas de test sourcés, dans chaque fichier TOML | Écart relatif < 0,1 % |
| Tolérances | Valeurs relevées dans les tables ISO 286-2 (h7, g6, f7, js6, h11…), bornes de plages | Égalité au µm |
| Formule IT | i = 0,45·∛D + 0,001·D redonne IT7 = 21 µm sur 18-30 | Égalité après arrondi |
| CAO | Volume analytique (somme de troncs de cône) | Écart relatif < 1e-9 |
| Export STEP | Fichier **relu** par OpenCASCADE, solide valide (BRepCheck) | Volume relu = volume calculé |
| Temps d'usinage | Calcul à la main : N = 1000·Vc/(π·D), t = L/(f·N) | Égalité |
| Programme ISO | Simulateur indépendant qui relit le texte G-code | 5 contrôles OK |
| Robustesse | 40 arbres aléatoires × 4 matières (test de propriété) | 100 % des programmes valides |
| Le contrôle détecte | 3 défauts injectés : pièce entamée, rapide dans la matière, programme tronqué | Chaque défaut détecté |
| Éléments finis (statique) | Poutre console (Timoshenko), contrainte M·c/I, équilibre des réactions | < 2 % ; 0 |
| Éléments finis (thermique) | Barreau 1D avec convection | Exact |
| Mécanismes | Bielle-manivelle (position, vitesse, accélération au PMH), quadrilatère (longueurs) | < 1e-4 |

## 4.2 À ajouter, module par module

### Usinage (phases 1-2)
- **Validation croisée** : ouvrir les programmes dans CAMotics et sur la commande en mode
  graphique ou simulation.
- **Réel** : chronométrer 3 pièces sur un tour de l'école ; écart temps estimé / réel
  < 15 % (après prise en compte des accélérations).
- **Cotes** : mesurer les diamètres usinés ; ils doivent être dans la tolérance, la cote
  moyenne étant visée.

### Structure (phase 5) : cas NAFEMS et analytiques
| Cas | Valeur de référence | Critère |
|---|---|---|
| Poutre console (flexion simple) | δ = FL³/3EI (formule de la bibliothèque) | < 2 % |
| Plaque trouée en traction (Kirsch) | Kt ≈ 3 pour une plaque infinie | < 3 % |
| Arbre épaulé avec congé | Abaques de Peterson (Kt) | < 5 % |
| NAFEMS LE1 (membrane elliptique) | σyy = 92,7 MPa au point D | < 2 % |
| NAFEMS LE10 (plaque épaisse) | σyy = -5,38 MPa au point D | < 3 % |
| Convergence de maillage | 3 maillages successifs, extrapolation de Richardson | Variation < 2 % |

### Mécanismes (phase 6)
- Bielle-manivelle : position, vitesse et accélération du piston comparées aux formules
  analytiques (< 0,1 %).
- Pendule simple : période (petits angles et intégrale elliptique exacte) ; dérive
  d'énergie < 0,1 % sur 100 périodes.

### Fluides et thermique (phase 7)
- Écoulement de Poiseuille dans un tube (profil parabolique, perte de charge analytique).
- Cavité entraînée à Re = 100 et 1000 : profils de Ghia, Ghia et Shin (1982).
- Marche descendante : longueur de recollement d'Armaly et al. (1983).
- Refroidissement : Nusselt en laminaire établi (3,66 / 4,36) et Dittus-Boelter en
  turbulent ; bilan d'énergie entrée / sortie < 1 %.

### Métrologie (phase 4)
- Nuages de points **synthétiques** avec un défaut connu (décalage de 0,1 mm, conicité,
  bruit gaussien) : le défaut doit être retrouvé à ±5 µm près.
- Algorithmes d'ajustement (cercle, cylindre, plan aux moindres carrés) contrôlés sur des
  jeux de données de référence, sur le principe de l'ISO 10360-6.
- Cp/Cpk comparés à un calcul tableur indépendant.

## 4.3 Discipline de validation

1. Un résultat nouveau arrive **avec** son cas de référence, jamais après.
2. Tous les tests passent avant chaque construction de l'exécutable (`packaging/build.ps1`
   s'arrête sinon).
3. Chaque version publie la liste des cas validés et de leurs écarts (notes de version).
4. Une formule modifiée par un utilisateur est **signalée** dans le rapport de calcul
   (« Données de base remplacées »).
