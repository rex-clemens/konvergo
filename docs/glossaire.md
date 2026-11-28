# Glossaire : les concepts utilisés dans Konvergo

**B-rep (Boundary Representation)** : un solide est décrit par ses faces, arêtes et
sommets, avec leur géométrie exacte (plans, cylindres, NURBS). C'est la représentation
des logiciels de CAO, à opposer au maillage, qui n'est qu'une approximation par
facettes.

**Noyau géométrique** : la bibliothèque qui calcule les opérations sur les B-rep
(extrusion, révolution, booléens, congés). Parasolid pour SolidWorks et NX, ACIS pour
d'autres, **OpenCASCADE** pour FreeCAD et Konvergo.

**OCP** : les « liaisons » Python d'OpenCASCADE, c'est-à-dire le pont qui permet
d'appeler depuis Python une bibliothèque écrite en C++.

**STEP (ISO 10303)** : le format neutre d'échange CAO. Il conserve la géométrie exacte,
contrairement au STL qui ne contient que des triangles.

**Paramétrique** : le modèle est défini par des paramètres (Ø, longueurs) et se
reconstruit quand ils changent. Dans Konvergo, les calculs suivent aussi les paramètres
(`"part.sections[0].diameter"`).

**Fil numérique** : la chaîne continue de données, de la conception à la fabrication et
au contrôle, sans ressaisie.

**Gamme d'usinage** : la suite ordonnée des phases et opérations (dressage, ébauche,
finition, tronçonnage), avec outils et conditions de coupe.

**Contrat de phase** : le document atelier d'une phase : croquis, mise en position,
opérations, outils, conditions de coupe, cotes à obtenir.

**Vc, f, ap, N** : vitesse de coupe (m/min), avance par tour (mm/tr), profondeur de
passe (mm), vitesse de rotation (tr/min), liées par N = 1000·Vc/(π·D).

**G96 / G97** : vitesse de coupe constante (la broche accélère quand le Ø diminue) /
vitesse de rotation constante. **G99** : avance en mm/tr. **G71 / G70** : cycles
d'ébauche et de finition des commandes Fanuc. **G41 / G42** : compensation du rayon de
bec de l'outil.

**Post-processeur** : le traducteur entre une trajectoire « neutre » et le dialecte d'une
commande numérique précise (Fanuc, GSK, Siemens…).

**Cote moyenne** : le milieu de l'intervalle de tolérance. On la programme pour que la
dispersion de fabrication reste dans la tolérance des deux côtés.

**IT (ISO 286)** : l'intervalle de tolérance normalisé pour une qualité (IT7…) et une
plage de diamètres. La lettre (h, g, f…) positionne cet intervalle par rapport à la cote
nominale.

**Maillage** : le découpage d'une pièce en petits éléments (tétraèdres…) pour un calcul
par éléments finis. **Raffinement adaptatif** : resserrer le maillage là où l'erreur est
grande, jusqu'à ce que le résultat ne bouge plus (convergence).

**NAFEMS** : l'association internationale qui publie des cas tests de référence pour
valider les logiciels de simulation.

**ICP (Iterative Closest Point)** : l'algorithme qui recale un nuage de points mesuré sur
le modèle CAO, avant de calculer les écarts.

**Cp / Cpk** : les indicateurs de capabilité d'un procédé, qui disent si la dispersion
tient dans la tolérance (Cp) et si elle y est centrée (Cpk).

**MPL-2.0** : une licence libre à copyleft « par fichier ». Les fichiers modifiés de
Konvergo restent libres, mais on peut les combiner avec du code propriétaire (une
extension, par exemple).

**PyInstaller / Inno Setup** : l'un rassemble Python et l'application en un exécutable ;
l'autre crée l'installateur Windows.
