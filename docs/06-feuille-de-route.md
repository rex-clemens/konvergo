# 6. Feuille de route en étapes courtes

Chaque étape dure de quelques jours à deux semaines et se termine par un **critère
vérifiable**. On ne passe à l'étape suivante que si le critère est atteint.

## Phase 0 : socle (fait)
| # | Étape | Critère de réussite | État |
|---|---|---|---|
| 0.1 | Dépôt, licence MPL-2.0, documentation | Fichiers présents, licence officielle | ✔ |
| 0.2 | Moteur de formules sûr et testé | `konvergo formulas check` : 18/18 ; expressions dangereuses refusées | ✔ |
| 0.3 | Tolérances ISO 286 | Valeurs de la table retrouvées au µm | ✔ |
| 0.4 | Arbre étagé → STEP | STEP relu, volume = analytique (écart < 1e-9) | ✔ |
| 0.5 | Gamme, temps, coûts | Temps = calcul à la main | ✔ |
| 0.6 | Programme ISO + simulateur indépendant | 40 pièces aléatoires OK ; 3 défauts injectés détectés | ✔ |
| 0.7 | Extensions | Exemple chargé ; extension cassée isolée | ✔ |
| 0.8 | Interface Qt | Tests de l'interface OK ; capture d'écran | ✔ |
| 0.9 | Exécutable Windows | `konvergo-cli.exe build` OK sans Python installé | ✔ |

## Phase 1 : MVP testable (prochaine)
| # | Étape | Critère de réussite |
|---|---|---|
| 1.1 | Premier commit, dépôt publié sur GitHub, intégration continue Windows | Badge vert : tests OK sur `windows-latest` ✔ |
| 1.2 | Installer Inno Setup, produire `Konvergo-Setup-0.1.0.exe` | Installation et désinstallation propres sur un 2ᵉ PC sans Python |
| 1.3 | Réduire la taille | Installateur < 120 Mo, démarrage < 5 s (69 Mo ✔) |
| 1.4 | Accueil + projet vide + vue 3D de conception + recalcul automatique + preuves éditables | Pièce créée de zéro dans l'interface, testée automatiquement ✔ |
| 1.5 | Export PDF gamme + contrat de phase | PDF lisible imprimé sur A4, validé par un enseignant |
| 1.6 | Paramètres (unités d'affichage, thème, dossier par défaut) | Choix conservés après redémarrage |
| 1.7 | Édition des bibliothèques dans l'interface | Matériau ajouté sans éditer de fichier |
| 1.8 | Session de test n° 1 (5 camarades) | Rapport rédigé : taux de réussite, SUS, 10 problèmes classés |
| 1.9 | Corrections et session n° 2 | Critères du doc 05 atteints → **version 0.2** |

| 1.4b | Interface type Windows (menus, arbre, propriétés, sortie), modeleur 3D par fonctions, tournage enrichi (gorges, perçage, filetage) | 83 tests automatiques, dont création de pièces de zéro dans l'interface ✔ |

| 1.4c | Ateliers (Maillage, Simulation, Mouvement, Studio), solveur EF T10, versions, sélection d'arêtes à la souris | 102 tests ; poutre console < 1 % de Timoshenko ; thermique exact ✔ |

| 1.4d | Packs (catalogue vérifié SHA-256, 3 packs), connecteur OpenFOAM (cas 3D généré), plan normes | Téléchargement réel d'un pack depuis GitHub ✔ ; cas OpenFOAM complet généré ✔ ; **calcul OpenFOAM réel : après installation** |

## Phase 2 : méthodes tournage
| # | Étape | Critère de réussite |
|---|---|---|
| 2.1 | Gorges, perçage axial, filetage G76 | 25 pièces aléatoires avec gorges et perçage simulées OK ✔ |
| 2.2 | Arcs G02/G03 (simulateur compris) | Rayon usiné conforme dans la simulation |
| 2.3 | G96 + G41/G42 | Écart de forme sur chanfrein < 0,01 mm (simulation avec rayon de bec) |
| 2.4 | Post-processeur GSK 980 (extension) | Programme accepté par la commande en simulation |
| 2.5 | Reprise en 2ᵉ phase | Pièce complète usinée en 2 phases, simulation OK |
| 2.6 | Validation réelle | 3 pièces usinées : cotes dans la tolérance, temps ±15 % |

## Phase 3 : bureau d'études
| # | Étape | Critère de réussite |
|---|---|---|
| 3.1 | Import STEP + propriétés de masse | Masse = valeur FreeCAD / SolidWorks à 0,1 % près |
| 3.2 | Reconnaissance des pièces de révolution | 10 STEP de test → tronçons corrects |
| 3.3 | Mise en plan automatique PDF/DXF | DXF ouvert dans LibreCAD, cotes correctes |
| 3.4 | Nomenclature multi-pièces | CSV conforme pour un assemblage de 5 pièces |

## Phase 4 : métrologie
| # | Étape | Critère de réussite |
|---|---|---|
| 4.1 | Plan de contrôle automatique | Une ligne par tolérance, instrument proposé |
| 4.2 | Saisie et import de mesures, Cp/Cpk | Égal au calcul tableur |
| 4.3 | Scan / CAO (Open3D) | Défaut synthétique de 0,1 mm retrouvé à ±5 µm |

## Phase 5 : structure
| # | Étape | Critère de réussite |
|---|---|---|
| 5.1 | Gmsh + solveur T10 en processus séparé, empaqueté | Poutre console : < 2 % de la formule (0,8 %) ✔ |
| 5.2 | Raffinement automatique | Convergence < 3 % atteinte sans intervention ✔ |
| 5.3 | Cas NAFEMS LE1 / LE10 | Critères du doc 04 |
| 5.4 | Arbre de l'exemple sous charge | Résultat EF vs RDM affiché côte à côte |

## Phases 6 à 8
Même principe : chaque étape est liée à un cas de référence du document
[04-validation.md](04-validation.md).

## Rythme conseillé
Travailler par **cycles de 2 semaines** : 1 objectif, 1 critère, 1 démonstration (même
à toi-même), une mise à jour de ce fichier. Si une étape dépasse 3 semaines, on la
découpe.
