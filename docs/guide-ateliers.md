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

### Mécanique des fluides (CFD 2D)
Insertion > Simulation > **Étude fluide (CFD 2D)**. Konvergo coupe la pièce à la hauteur choisie
(0 = mi-hauteur), place la section dans un canal (fluide venant de la gauche), puis calcule
l'écoulement laminaire et la chaleur cédée par la pièce : vitesse, pression, température,
traînée, **coefficient d'échange h** et Nusselt. Ce h se reporte ensuite en « convection »
dans une étude thermique : c'est le chaînage CFD → thermique du cas « refroidissement ».

Solveur : Navier-Stokes incompressible, grille décalée, projection de Chorin, obstacle en
mailles bloquées. **Validé** (tests automatiques) :

| Cas | Référence | Écart |
|---|---|---|
| Écoulement de Poiseuille | profil parabolique, Δp = 12μU/H² | < 1 % ; 0,5 % |
| Cavité entraînée Re = 100 | Ghia, Ghia & Shin (1982), 11 points | ≤ 0,01 |
| Plaques chauffées, régime établi | Nu = 7,54 | 0,7 % |

Limites : 2D, laminaire (Reynolds < 2 000 : au-delà, Konvergo refuse le calcul), parois
« en escalier ». Au-delà de Re ≈ 50, l'écoulement derrière un obstacle devient instationnaire
(allée de Kármán) : les valeurs affichées sont celles de l'instant final, à prendre comme
**ordres de grandeur** (h, traînée). Pour la CFD 3D turbulente : OpenFOAM (étape suivante ;
WSL n'est pas installé sur ce PC : `wsl --install` en administrateur, puis redémarrage).

## Salle de serveurs (refroidissement des baies)

Simulation > **Étude salle de serveurs** (aucune pièce nécessaire). Konvergo calcule la coupe
transversale d'une salle : allée froide au centre (soufflage par le faux plancher), une rangée de baies de
chaque côté, allées chaudes et reprises au plafond. Résultats par mètre de rangée.

| Paramètre | Rôle |
|---|---|
| Puissance par baie, échauffement dans les serveurs | Donnent le débit d'air aspiré par les serveurs : Q = P / (ρ·cp·ΔT) |
| Température de soufflage, débit soufflé / débit serveurs | Réglage de la climatisation (taux > 1 : excédent qui contourne les baies ; < 1 : recirculation) |
| Confinement | aucun, allée froide (toit au-dessus de l'allée), allée chaude (cloisons jusqu'au plafond) |
| Géométrie, taille des mailles, durée | Dimensions de la salle ; 5 à 6 cm de maille pour un résultat net |

**Indicateurs** :
- températures d'aspiration des serveurs, comparées à la plage recommandée **ASHRAE A1 (18–27 °C)** ;
- **RCI** (Rack Cooling Index, Herrlin) haut et bas : 100 % = aucune aspiration hors plage, ≥ 96 % = bon ;
- **RTI** (Return Temperature Index) : 100 % idéal ; < 100 % air soufflé gaspillé (contournement),
  > 100 % recirculation d'air chaud ;
- **bilan d'énergie** : la puissance des baies doit se retrouver dans l'échauffement de l'air repris
  (contrôle de chaque calcul, alerte au-delà de 5 %).

Affichage : champ de température, de vitesse ou de pression, **lignes de courant** et contours des baies.
Pour comparer deux aménagements, duplique l'étude et change un seul paramètre ; en Python,
`konvergo.room.compare(etude, "confinement", ["aucun", "allée froide", "allée chaude"])` donne le tableau.

**Méthode** : Navier-Stokes 2D avec flottabilité de Boussinesq, débits des ventilateurs imposés dans les
baies, puissance électrique en source de chaleur, turbulence de Chen et Xu (1998, modèle conçu pour l'air
intérieur). **Validation** : cavité chauffée de de Vahl Davis (Nu = 1,120 pour 1,118 à Ra = 10³ ; 2,260
pour 2,243 à Ra = 10⁴), bilan d'énergie à mieux que 0,5 %.

**Limites** : coupe 2D (pas d'effets de bout de rangée ni de fuites réelles des confinements), turbulence
algébrique : fiable pour comparer des aménagements et voir les tendances, pas pour certifier une salle.
Étape suivante : le même cas en 3D avec OpenFOAM (solveur « buoyant »), à valider dès qu'OpenFOAM est
installé dans WSL.

## Imports et archives

- **Fichier > Importer un fichier CAO** (Ctrl+I) : STEP, IGES, BREP, STL (les surfaces IGES et les
  maillages STL étanches sont cousus en solides), ou un **.zip** de fichiers CAO (choix du fichier). Le
  fichier est copié dans le dossier `imports/` du projet.
- **Fichier > Exporter l'archive du projet (.kvz)** : un seul fichier avec le projet, ses imports et son
  historique (résultats en option), pour l'envoyer ou le sauvegarder. Même projet = même archive.
- **Fichier > Ouvrir une archive** : .kvz ou .zip contenant un projet (même dans un sous-dossier),
  extrait dans le dossier choisi.
- En ligne de commande : `konvergo archive pack <projet>`, `konvergo archive inspect <archive>`,
  `konvergo archive open <archive> -o <dossier>`.

Les archives sont contrôlées avant extraction : chemins absolus ou « .. » refusés, taille et nombre de
fichiers plafonnés, compression anormale refusée.

## Méthodes : fraisage 2,5 axes (pièces prismatiques)
Atelier Méthodes > **Gamme de fraisage** (F6). Konvergo propose :
1. **surfaçage** du dessus du brut (boîte englobante + 3 mm, + 2 mm en hauteur) ;
2. **ébauche par niveaux** : tranches de la pièce, zones accessibles par le dessus, passes
   concentriques décalées du rayon d'outil (les fonds de poches sont pris à la cote) ;
3. **finition des flancs** à la cote, fraise Ø6 ;
4. **perçage** des trous verticaux (cycle G83, un foret par diamètre).

Le programme ISO est relu par un **simulateur à carte de hauteurs** indépendant : aucun
rapide dans la matière, pièce non entamée, matière restante mesurée. Les trajectoires
s'affichent sur la pièce (bleu : travail, rouge : rapides). Testé avec trois défauts
injectés (passe trop profonde, rapide dans le brut, programme incomplet), tous détectés.

Limites : une seule phase, par le dessus ; pas de contre-dépouille ; plongée verticale
(fraise à coupe au centre) ; les angles rentrants gardent le rayon de la fraise de finition.

## Esquisseur graphique
Dans une extrusion ou une révolution, bouton **Esquisser…** :
- outils Rectangle (clic-glisser), Cercle (centre puis rayon), Polygone (clics puis
  double-clic) ;
- grille aimantée et aimantation sur les points existants ;
- sélection et déplacement à la souris ;
- case « contour retiré » pour faire un trou ;
- tableau de cotes où les **expressions des paramètres** sont acceptées (`w=L`).

L'esquisse reste un texte lisible et versionnable. Il n'y a pas encore de contraintes
géométriques automatiques (tangence, parallélisme) : les cotes et les paramètres en tiennent
lieu.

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


## CFD 3D avec OpenFOAM
Insertion > Simulation > **Étude fluide 3D (OpenFOAM)**. Konvergo écrit un cas OpenFOAM
complet dans le dossier des résultats (`cas-openfoam`) :
- la pièce en STL, en mètres ;
- le domaine de calcul (blockMesh) et le maillage qui épouse la pièce (snappyHexMesh) ;
- un écoulement turbulent stationnaire avec le modèle k-ω SST ;
- les coefficients de traînée et de portance, et une coupe de vitesse à mi-hauteur.

Si OpenFOAM est installé dans WSL, le calcul se lance et les résultats s'affichent (Cd, Cl,
efforts, nuage de vitesse). Sinon, le cas reste prêt à calculer avec `./Allrun` sur n'importe
quel poste Linux.

**Installation** : pack « openfoam » (Outils > Packs), puis suivre son `LISEZMOI.md`
(WSL, puis Ubuntu, puis OpenFOAM.org).

**À valider** : le cas suit la syntaxe d'OpenFOAM.org 11 à 13, mais n'a pas encore été
calculé en vrai. Première étape après installation : un cas de référence (sphère ou cylindre,
Cd comparé aux corrélations, puis un cas ERCOFTAC).

## Packs
Outils > **Packs…** liste les packs installés et ceux du catalogue. Les actions possibles :
installer ou mettre à jour (avec vérification de l'empreinte SHA-256), installer depuis un
fichier `.kvpack`, activer ou désactiver, désinstaller. Un pack peut apporter :
- des formules (`formulas/`) ;
- des matériaux, outils et machines (`library/`) ;
- des tables de données (`tables/`) ;
- des extensions (`plugins/`) ;
- des projets d'exemple (`examples/`) ;
- des outils (`tools/`).

Créer un pack : un dossier avec `pack.toml` (id, name, version, requires_api, description,
provides), puis `konvergo packs build <dossier>`. Les packs privés (par exemple des tables
normatives sous licence d'une entreprise) s'installent depuis un fichier, sans passer par le
catalogue public.
