# Guide des ateliers

Konvergo est organisé en **ateliers**, comme FreeCAD ou SolidWorks. On en change avec la
barre « Ateliers » ou le menu Ateliers. Chaque atelier a sa barre d'outils, son contenu dans
la zone graphique et son onglet de sortie.

| Atelier | Pour quoi faire | Zone graphique |
|---|---|---|
| **Conception** | Construire la pièce (modeleur 3D ou tournage) | Pièce ombrée, arêtes |
| **Méthodes** | Gamme, temps, coûts, programme ISO (pièces de tournage) | Trajectoires d'usinage |
| **Maillage** | Mailler la pièce, voir la qualité et les numéros de surfaces | Peau du maillage |
| **Simulation** | Études statiques et thermiques, calcul, résultats | Champ coloré, déformée, légende |
| **Mouvement** | Mécanismes : bielle-manivelle, quadrilatère articulé | Animation, courbes |
| **Studio** | Photos haute définition du produit | Vue à photographier |

## Simulation (éléments finis)

**Solveur** : écrit dans Konvergo. Il utilise des tétraèdres quadratiques à 10 nœuds
(élasticité linéaire, thermique stationnaire). Gmsh fournit le maillage. Le calcul tourne
dans un **processus séparé** : la fenêtre reste utilisable, et un plantage du mailleur ne
ferme pas Konvergo.

**Créer une étude** : Insertion > Simulation > Étude statique (ou thermique). Ensuite,
dans Propriétés, renseigne les conditions aux limites :

| Type | Valeurs | Remarque |
|---|---|---|
| encastrement | — | bloque les 3 déplacements de la cible |
| force | fx, fy, fz (N) | effort **total**, réparti sur la cible |
| pression | p (MPa) | vers la matière |
| température | T (°C) | imposée |
| convection | h (W/(m²·K)), T_inf (°C) | air : 5 à 25 ; eau : 500 à 10 000 |
| flux | q (W/m²) | entrant |

**Cibles** :
- `xmin` … `zmax` : faces planes posées sur les extrémités de la pièce ;
- `trous` : alésages et perçages ;
- `cylindres` : toutes les surfaces cylindriques ;
- `surfaces:3,7` : numéros affichés par l'atelier Maillage.

**Amélioration automatique du maillage** : Konvergo maille, calcule, puis raffine
(taille × 0,7) jusqu'à ce que le déplacement maximal et la contrainte p99 varient de
moins de la tolérance, 3 % par défaut. Le tableau de convergence est affiché dans
Sortie > Résultats.

**Lire les résultats** :
- Choisis le champ (Von Mises, Déplacement, Température) et l'amplification de la déformée.
- Juge la **valeur p99** plutôt que le maximum : le maximum se situe souvent sur une
  singularité numérique (angle vif, bord d'encastrement), et Konvergo le signale.
- Le coefficient de sécurité vaut Re / σmax.

### Validation (tests automatiques)
| Cas | Référence | Écart |
|---|---|---|
| Poutre console 100×10×10, 100 N | Timoshenko : flèche 0,1920 mm | < 1 % |
| Contrainte de flexion à mi-longueur | M·c/I = 30 MPa | < 0,1 % |
| Réaction à l'encastrement | équilibre | 0 |
| Barreau 50 mm, 100 °C / convection | solution 1D exacte | exact |
| Volume maillé | volume CAO | exact |

### Mécanique des fluides (CFD) : où on en est
Le cas « refroidissement » est couvert par la **thermique avec convection** : on fixe le
coefficient h à partir des corrélations (formules de Nusselt). Un vrai calcul d'écoulement
(CFD) demande OpenFOAM, qui s'installe sous Windows via WSL ou blueCFD : c'est l'étape
suivante. Il serait trompeur de livrer un solveur de fluides maison non validé.

## Mouvement
- Insertion > Mouvement > Bielle-manivelle ou Quadrilatère articulé.
- Les paramètres se règlent dans Propriétés ; Lecture / pause avec la touche Espace.
- Sortie > Courbes : position, vitesse, accélération, obliquité ou angle de transmission.
- **Vidéo GIF** et **export CSV** des courbes, pour Excel par exemple.
- Validé contre les formules analytiques : position et vitesse du piston, accélération au
  point mort haut r·ω²·(1+λ), course avec désaxage, longueurs conservées.

## Studio photo
Oriente la vue à la souris, puis règle l'apparence (acier, aluminium, laiton…), le fond
(dégradés, blanc, **transparent**) et la résolution, jusqu'à la 4K, avant de prendre la
photo. La photo reprend le contenu de la vue : pièce, carte de contraintes ou mécanisme.
Le détourage est obtenu par double rendu (fond noir et fond blanc), ce qui garde des bords
nets sur tous les fonds.

## Historique des versions
- **Fichier > Enregistrer une version** (Ctrl+Alt+S) : une copie datée avec un message.
- **Fichier > Historique des versions** : différences avec l'état actuel, puis
  restauration. L'état courant est toujours gardé avant de restaurer.

## Sélection d'arêtes à la souris (congés, chanfreins)
Dans les propriétés d'un congé ou d'un chanfrein, clique sur « Choisir les arêtes dans la
vue 3D », puis sur les arêtes (elles passent en orange). Un nouveau clic retire une arête.
Les arêtes sont mémorisées par leur point milieu : si une cote change beaucoup, Konvergo le
signale et il faut les rechoisir. Ce problème de « nommage topologique » touche tous les
modeleurs.
