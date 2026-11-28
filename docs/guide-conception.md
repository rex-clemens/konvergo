# Guide de conception

Konvergo propose deux types de pièces (Fichier > Nouveau).

## 1. Pièce de tournage

Pour les pièces de révolution : elles sont fabriquées sur un tour, avec gamme et programme ISO.

| Élément (Insertion > Tournage) | Paramètres | Usinage généré |
|---|---|---|
| **Tronçon** | Ø, longueur, chanfrein 45°, tolérance ISO (h7, g6…) | Ébauche puis finition à la cote moyenne |
| **Gorge** | position du flanc droit depuis Z0, largeur, Ø de fond | Outil à gorge, plongées successives |
| **Perçage axial** | Ø, profondeur, angle de pointe | Foret sur l'axe, débourrages |
| **Filetage** | tronçon, pas ISO, longueur | Outil à fileter, cycle G76 |

Règles :
- les tronçons vont de la face Z0 (à droite) vers le mandrin, avec des diamètres croissants ;
- une gorge tient dans la partie cylindrique d'un seul tronçon, et sa largeur est au moins celle de l'outil (2 mm) ;
- un seul perçage axial pour l'instant ;
- un filetage ne doit pas être coupé par une gorge. Une gorge **en bout** de filet sert de dégagement.

Chaque programme est relu par un **simulateur indépendant**. Il vérifie : aucun rapide dans la matière, pièce non entamée, contour et gorges atteints, perçage à la cote, face dressée, pièce séparée. Le filet (cycle G76) n'est pas simulé géométriquement : le simulateur le signale.

## 2. Pièce prismatique (modeleur 3D)

Pour les pièces quelconques : supports, platines, brides, carters… Le modèle est une
**table de paramètres** suivie d'une **suite de fonctions** rejouée dans l'ordre (arbre de construction).

### Paramètres
Un paramètre est une expression qui peut utiliser les paramètres précédents : `L = 120`, `e = L / 10`.
Tous les champs numériques des fonctions acceptent ces expressions (`L/2 - a`). Les preuves peuvent
viser `params.e`, `volume` (mm³) ou `mass` (kg).

### Fonctions (Insertion > Modeleur 3D)
| Fonction | Principaux paramètres |
|---|---|
| **Bloc** | origine, centré en X/Y, longueur, largeur, hauteur, ajout / enlèvement |
| **Cylindre** | base, axe, diamètre, hauteur |
| **Extrusion d'esquisse** | plan (XY, XZ, YZ), décalage, esquisse, distance, sens (normal, inverse, symétrique) ; en « enlèvement », c'est une poche ou une découpe |
| **Révolution d'esquisse** | plan, demi-profil, axe, angle |
| **Perçage** | positions `x,y,z ; …`, direction, Ø, profondeur ou traversant, pointe de foret, répétition circulaire |
| **Congé / Chanfrein** | rayon ou distance, arêtes : toutes, verticales, parallèles à X ou Y, face du dessus ou du dessous |
| **Corps importé (STEP)** | fichier, copié dans le dossier `imports/` du projet |

### Esquisses (texte, une ligne par contour)
```
rect cx=0 cy=0 w=80 h=50        rectangle centré
circle cx=0 cy=0 d=20           cercle (ou r=10)
poly 0,0 60,0 60,20 0,35        polygone fermé
- circle cx=0 cy=0 d=10         « - » en tête : contour retiré (trou dans l'esquisse)
```
Plans : XY (u = X, v = Y, normale Z) · XZ (u = X, v = Z, normale Y) · YZ (u = Y, v = Z, normale X).

### En cas d'erreur
Une fonction qui échoue (rayon de congé trop grand, valeur inconnue…) est marquée d'une croix rouge dans
l'arbre ; le message est dans Sortie > Messages. Les autres fonctions continuent de s'appliquer.
« Supprimer temporairement » (Ctrl+Maj+S) désactive une fonction sans l'effacer.

### Limites actuelles (honnêtement)
- Pas d'esquisseur graphique avec contraintes : les esquisses s'écrivent en texte avec des cotes ou des paramètres.
- Pas de sélection d'arêtes à la souris : la sélection se fait par règle (verticales, face du dessus…).
- Pas encore de gamme ni de programme de **fraisage** pour ces pièces : ce sera une phase ultérieure.
