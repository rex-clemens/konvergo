# 2. Architecture, choix techniques et MVP

## 2.1 Principe directeur : intégrer, pas réécrire

Konvergo est un **chef d'orchestre**. Il possède le modèle de données du projet (le fil
numérique) et l'expérience utilisateur. Le calcul lourd est confié à des moteurs éprouvés :
noyau géométrique, mailleur, solveurs.

```
┌───────────────────── Konvergo.exe (Qt / PySide6) ─────────────────────┐
│ Interface : projet · vue de la pièce · gamme · programme · formules     │
├────────────────────────────────────────────────────────────────────────┤
│ Noyau Konvergo (Python)                                                 │
│  Projet (JSON versionnable) · Bibliothèques (TOML) · Formules (TOML)    │
│  Extensions (API publique) · Chaîne de calcul (pipeline)                │
│  Modules : Conception │ Bureau d'études │ Métrologie │ Simulation │ Méthodes │
├────────────────────────────────────────────────────────────────────────┤
│ Moteurs réutilisés                                                      │
│  en mémoire : OpenCASCADE (OCP) · NumPy                                 │
│  en processus séparé : Gmsh · CalculiX · Elmer · OpenFOAM · Chrono      │
└────────────────────────────────────────────────────────────────────────┘
```

Les solveurs tournent dans des **processus séparés**, pour trois raisons :
- s'ils plantent, Konvergo reste ouvert ;
- leurs licences GPL n'imposent rien au code de Konvergo (communication par fichiers) ;
- on peut changer de version de solveur sans recompiler.

## 2.2 Choix techniques justifiés

| Choix | Pourquoi | Alternatives écartées |
|---|---|---|
| **Python 3.12** | L'écosystème scientifique (NumPy, OCP, Gmsh, PySide6) y est natif. Il est rapide à apprendre et à écrire. Le calcul lourd est fait en C++ par les bibliothèques. | C++ : 3 à 5 fois plus lent à développer seul. C#/.NET : pas de bon accès à OpenCASCADE ni aux solveurs. Rust : écosystème CAO immature. |
| **OpenCASCADE via OCP** | Seul noyau B-rep industriel open source (celui de FreeCAD). Roues pip Windows disponibles. Lit et écrit le STEP. | build123d : excellent, mais il entraîne scipy, sklearn et sympy ; on le garde pour les scripts. Noyau maison : impossible. |
| **PySide6 (Qt 6)** | Interface de bureau native, mature et rapide. Licence LGPL compatible avec la distribution. | Electron / web : lourd et éloigné de la 3D native. Tkinter : trop limité. |
| **JSON pour les projets, TOML pour les bibliothèques** | Du texte lisible, comparable ligne à ligne et versionnable avec Git. TOML est agréable à éditer à la main. | Base de données : opaque, difficile à versionner au début. |
| **PyInstaller + Inno Setup** | Produit un `.exe` autonome, sans Python à installer, puis un installateur Windows classique qui sait mettre à jour (AppId fixe). | Nuitka : compile plus lentement, gain inutile ici. MSIX : signature obligatoire, plus contraignant. |
| **pytest** | Tests simples ; chaque formule embarque aussi ses propres cas de test. | — |

## 2.3 Licence : MPL-2.0 (recommandée et appliquée)

| Critère | MPL-2.0 | GPL-3.0 | Apache-2.0 |
|---|---|---|---|
| Les améliorations de Konvergo reviennent au projet | Oui (fichier par fichier) | Oui (tout le programme) | Non |
| Une entreprise peut écrire une **extension propriétaire** | **Oui** | Difficile (œuvre dérivée) | Oui |
| Compatible avec la distribution de composants GPL / LGPL | Oui | Oui | Partiellement |
| Clause de brevets | Oui | Oui | Oui |
| Perception par les entreprises (cible B2B) | Bonne | Méfiance | Très bonne |

**Pourquoi MPL-2.0** : c'est un équilibre adapté à un projet qui commence avec des
étudiants et vise ensuite les entreprises. Un concurrent ne peut pas reprendre Konvergo, le
modifier et fermer ses modifications. En revanche, une entreprise peut intégrer Konvergo et
développer ses propres modules métier fermés, ce qui ouvre le modèle d'affaires : support,
formation, extensions sur mesure, versions certifiées. Les contributions se font sous
**DCO** (signature `Signed-off-by`), sans contrat de cession de droits.

Obligations à respecter dès la distribution de l'installateur (voir [licences-tiers.md](licences-tiers.md)) :
Qt et OpenCASCADE sont en LGPL. On les livre en DLL remplaçables, ce que fait PyInstaller,
et on joint les mentions de licence.

## 2.4 Le fil numérique (modèle de données)

```
Projet ─┬─ Pièce (définition paramétrique) ──→ Géométrie B-rep (STEP)
        ├─ Exigences : matière, tolérances ISO 286 ──→ cotes programmées
        ├─ Calculs BE (formules reliées aux cotes) ──→ conforme / non conforme
        ├─ Gamme (phases, outils, Vc, f, ap) ──→ temps, coûts
        ├─ Programme ISO ──→ vérifié par simulation indépendante
        └─ (à venir) Plan de contrôle ──→ mesures ──→ écarts / acceptation
```

Tout ce qui se trouve dans `out/` est **régénéré** depuis `konvergo.json` : on ne
modifie jamais un résultat à la main. C'est ce qui rend le projet traçable et versionnable.

## 2.5 Le MVP livré : « de l'arbre étagé au programme vérifié »

Un workflow réel de bout en bout, sur le cas de test « usinage d'une pièce de tournage » :

1. **Conception (minimale)** : arbre étagé défini par tronçons (Ø, longueur, chanfrein,
   tolérance), solide 3D OpenCASCADE, export STEP **relu et contrôlé** (volume exact).
2. **Bureau d'études (minimal)** : tolérances ISO 286 (f, g, h, js ; IT5 à IT11) et calculs
   RDM reliés aux cotes (si le Ø change, le calcul suit).
3. **Méthodes** : gamme (dressage, ébauche, finition, tronçonnage), conditions de coupe
   par matière, puissance nécessaire comparée à la machine, rugosité théorique, temps,
   coût unitaire et coût de la série.
4. **Programme ISO** (type Fanuc, X diamètre, G99/G97) **contrôlé par un simulateur
   indépendant** qui relit le texte du programme : pas de rapide dans la matière, pièce
   non entamée, contour atteint, face dressée, pièce séparée.
5. **Formules** : 18 formules sourcées et testées, extensibles par l'utilisateur.
6. **Extensions** : API publique et exemple fonctionnel ; le post-processeur intégré passe
   lui aussi par cette API.

### Simplifications assumées (à lever ensuite)

- Profils **monotones** uniquement (diamètres croissants vers le mandrin) : pas de gorge,
  pas d'arc, pas de reprise en seconde phase.
- G97 (vitesse de rotation constante) au lieu de G96 : sûr, mais Vc baisse sur les petits Ø.
- Pas de compensation de rayon d'outil (G41/G42) : erreur d'environ 0,3 × rε sur les chanfreins.
- Temps rapides sans accélérations (sous-estimation de 5 à 15 %).
- Vue 2D du profil (la vue 3D interactive arrive en phase 1).
- Unités déclarées, mais pas converties automatiquement.

## 2.6 Ce qui est réaliste seul… et ce qui ne l'est pas

**Réaliste (1 à 3 ans, à temps partiel)**
- Méthodes complètes en tournage 2 axes : gorges, arcs, reprises, G71/G70, plusieurs
  commandes (Fanuc, GSK, Siemens), contrats de phase PDF.
- Mise en plan automatique de pièces de révolution (cotes et tolérances) en PDF/DXF.
- Import STEP et analyse de pièces (reconnaissance de cylindres, volumes, masses).
- Plan de contrôle généré à partir des tolérances, saisie des mesures, Cp/Cpk.
- Comparaison scan / CAO (Open3D) avec une carte d'écarts.
- Simulation guidée de structure (Gmsh + CalculiX) avec raffinement automatique et
  comparaison analytique.
- Cinématique 2D de mécanismes plans.

**Pas réaliste seul (et inutile de le viser)**
- Un modeleur 3D paramétrique généraliste du niveau de SolidWorks : solveur d'esquisses,
  arbre de fonctions, nommage topologique robuste. FreeCAD y travaille depuis plus de
  20 ans : on importe ses STEP.
- Une FAO 5 axes générale, ou un solveur d'assemblages complet.
- Un logiciel de métrologie **certifié** (validation de type ISO 10360 par un organisme).
- Une interface CFD générique : on fera des **cas guidés**, pas un pré-processeur universel.

## 2.7 Risques principaux

| Risque | Gravité | Parade |
|---|---|---|
| Dispersion (5 modules × tout faire) | Très élevée | Un module à la fois, chaque phase livrée et testée par des utilisateurs. |
| Programme d'usinage dangereux | Élevée | Simulateur indépendant, avertissements, validation par un enseignant, simulation sur la commande avant toute mise en machine. |
| Intégration des solveurs sous Windows (OpenFOAM, Chrono) | Élevée | Fluides en dernier ; Elmer avant OpenFOAM ; cinématique maison avant Chrono. |
| Taille de l'installateur (aujourd'hui 321 Mo décompressés) | Moyenne | Exclure les modules Qt inutiles, compresser (LZMA) ; objectif < 120 Mo pour l'installateur. |
| Développeur unique | Élevée | Code testé, documenté, sous licence ouverte : un contributeur peut reprendre. |
| Nom et logo non vérifiés juridiquement | Moyenne | Recherche INPI / EUIPO avant tout usage commercial (rappelé dans le kit logo). |
| Responsabilité (B2B) | Moyenne | Licence « sans garantie », mentions dans chaque sortie, validation métier documentée. |
