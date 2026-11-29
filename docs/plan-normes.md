# Plan d'acquisition : normes, conventions, spécifications et données de référence

Les grands éditeurs (Dassault, Siemens, Ansys…) doivent leur crédibilité à trois choses :
ils **appliquent les normes** (cotation, tolérances, matériaux, formats d'échange), ils
**publient leurs propres spécifications** (formats, API) et ils **prouvent leurs résultats** sur
des cas de référence reconnus. Ce plan organise la même démarche pour Konvergo, à notre échelle.

## 1. Règles de base (à lire d'abord)

1. **Une norme ISO, EN ou NF est payante et protégée par le droit d'auteur.** On l'achète pour
   l'utiliser ; on n'en recopie ni le texte ni les tableaux dans Konvergo sans licence. Pour
   intégrer des contenus normatifs dans un logiciel distribué (tables, valeurs), il existe des
   **licences de reproduction** à demander à l'organisme national (AFNOR en France, pour l'ISO et le CEN).
2. **Ce qu'on peut faire librement** : appliquer une norme (implémenter une méthode, un format,
   une règle de calcul), citer sa référence, et encoder des **faits techniques publiés
   ailleurs** (par exemple, le pas ISO d'une vis M10 est 1,5 mm), en citant la source. En cas
   de doute sur un gros tableau, on demande l'avis d'AFNOR ou d'un juriste.
3. **Les valeurs sous licence restent dans des packs privés.** Une entreprise qui possède ses
   normes peut charger ses tables dans un pack privé : il n'est pas redistribué, et Konvergo
   le lit comme les autres.
4. **Chaque donnée porte sa provenance** : norme et édition (ex. ISO 286-2:2010), date, auteur
   de la saisie, relecteur. Sans source, une donnée n'entre pas dans Konvergo.

## 2. Comment se procurer les normes

| Voie | Pour qui | Coût (ordre de grandeur, à vérifier) |
|---|---|---|
| **Bibliothèque de l'université ou de l'école** (accès aux normes AFNOR / Cobaz, Techniques de l'Ingénieur) | Toi, maintenant | Souvent gratuit pour les étudiants : demande à la BU |
| Boutique AFNOR (boutique.afnor.org), ISO Store (iso.org) | Achat à l'unité | En général quelques dizaines à quelques centaines d'euros par norme |
| Abonnement Cobaz (AFNOR) | Entreprise, plus tard | Abonnement annuel, selon le périmètre |
| ISO Online Browsing Platform (iso.org/obp) | Tous | Gratuit : termes, définitions, sommaires (pas le texte complet) |
| Spécifications ouvertes (STEP EXPRESS, QIF, 3MF, DXF) | Tous | Gratuit (voir § 4) |
| Manuels de programmation des commandes (Fanuc, GSK, Siemens, Heidenhain) | Via l'école ou le fabricant | Fournis avec la machine |

**Action immédiate** : demander à ta BU l'accès aux normes en ligne (AFNOR / Cobaz) et à
Techniques de l'Ingénieur. C'est la voie la plus rapide et la moins chère.

## 3. Normes à acquérir, par module et par priorité

Priorité **A** : déjà utilisées par Konvergo ou indispensables à court terme. **B** : phase
suivante. **C** : B2B ou plus tard.

### Conception et bureau d'études
| Norme | Sujet | Priorité | Usage dans Konvergo |
|---|---|---|---|
| ISO 286-1 / -2 | Tolérances et ajustements (IT, écarts) | A | Tolérances des tronçons (déjà) : vérifier nos valeurs |
| ISO 2768-1 / -2 | Tolérances générales | A | Tolérance par défaut des cotes non tolérancées |
| ISO 1101, ISO 5459, ISO 8015 | Spécification géométrique (GPS), références, principe d'indépendance | A | Mise en plan, métrologie |
| ISO 128, ISO 129-1, ISO 5456 | Dessin technique : traits, cotation, projections | B | Mise en plan automatique |
| ISO 21920 (remplace ISO 4287 / 1302) | États de surface | B | Rugosité sur plans et en usinage |
| ISO 80000-1 / -4 | Grandeurs et unités | A | Conventions d'unités (déjà : mm, N, MPa) |

### Visserie, éléments standard
| Norme | Sujet | Priorité |
|---|---|---|
| ISO 68-1, ISO 261, ISO 262, ISO 724, ISO 965 | Filetages métriques (profil, pas, dimensions, tolérances) | A |
| ISO 898-1, ISO 898-2 | Classes de qualité des vis et écrous | A |
| ISO 4762, ISO 4014 / 4017, ISO 4032, ISO 7089, ISO 273 | Vis CHC, H, écrous, rondelles, trous de passage | B |
| VDI 2230 (ligne directrice allemande) | Calcul des assemblages vissés | B |

### Matériaux
| Norme | Sujet | Priorité |
|---|---|---|
| EN 10027-1 / -2 | Désignation des aciers | A |
| EN 10025-2, EN 10083-2 / -3, EN 10088-1 / -3 | Aciers de construction, de traitement thermique, inoxydables | A |
| EN 573-3, EN 755-2 | Aluminium : composition, profilés | B |
| EN 10204 | Certificats de contrôle (3.1) | A | (règle : les valeurs de calcul viennent du certificat)

### Méthodes, usinage
| Norme | Sujet | Priorité |
|---|---|---|
| ISO 6983-1 | Programmation des machines à CN (code G) | A |
| ISO 841 | Axes et sens des mouvements des machines | A |
| ISO 1832, ISO 513, ISO 3002-1 | Désignation des plaquettes, nuances de carbure, géométrie de coupe | B |
| ISO 3685, ISO 8688 | Essais de durée de vie des outils | C |

### Simulation et preuves
| Référence | Sujet | Priorité |
|---|---|---|
| ASME V&V 10 | Vérification et validation en mécanique des solides | A |
| ASME V&V 20 | Vérification et validation en CFD et transferts thermiques | A |
| Benchmarks NAFEMS (LE1, LE10, T1…) | Cas tests de référence en éléments finis | A |
| EN 1993-1-1 (Eurocode 3) | Calcul des structures en acier | C |

### Métrologie
| Norme | Sujet | Priorité |
|---|---|---|
| ISO 10360 (série) | Réception et vérification des machines à mesurer tridimensionnelles | B |
| ISO 14253-1 | Règles de décision (conformité selon l'incertitude) | B |
| QIF (ANSI/DMSC, ISO 23952) | Format d'échange des données de métrologie | B (gratuit) |

### Formats d'échange
| Spécification | Accès | Priorité |
|---|---|---|
| STEP ISO 10303 (AP242, AP214, AP203) | Norme payante ; schémas EXPRESS diffusés librement | A (déjà via OpenCASCADE) |
| 3MF, STL, DXF | Spécifications gratuites | B |
| OpenFOAM, CalculiX, Gmsh | Documentation libre | A |

### Qualité logicielle et réglementation (cible B2B)
| Référence | Sujet | Priorité |
|---|---|---|
| ISO 9001 | Système de management de la qualité | C |
| ISO/IEC 25010 | Qualité du produit logiciel | C |
| Règlement (UE) 2024/2847 « Cyber Resilience Act » | Exigences de cybersécurité des logiciels vendus dans l'UE, applicables progressivement jusqu'en 2027 | C, **à surveiller dès qu'on vend** |
| Règlement (UE) 2023/1230 (machines) | Responsabilités si un logiciel influe sur la sécurité d'une machine | C |

## 4. Données de référence pour la validation (souvent gratuites)

| Source | Contenu | Usage |
|---|---|---|
| Ghia, Ghia & Shin (1982), Journal of Computational Physics | Cavité entraînée | CFD (déjà utilisé) |
| Base ERCOFTAC (wiki QNET-CFD, en ligne) | Cas CFD expérimentaux et numériques | CFD 3D (OpenFOAM) |
| Tutoriels OpenFOAM et publications associées | Cas validés | Recette du connecteur OpenFOAM |
| NAFEMS (adhésion payante) | Benchmarks éléments finis officiels | Statique et thermique |
| Manuels de résistance des matériaux, abaques de Peterson (concentrations de contraintes) | Solutions analytiques | Tests du solveur |
| NIST (jeux de données de référence) | Algorithmes de métrologie (ajustement de formes) | Métrologie |

## 5. Les conventions et spécifications que **nous** écrivons

Les grands éditeurs publient leurs formats ; Konvergo doit faire de même pour être adopté
par d'autres. Ce sont des documents à rédiger et à versionner dans `docs/specs/` :

| Spécification Konvergo | Contenu | État |
|---|---|---|
| Format de projet `konvergo.json` | Schéma JSON, règles de migration entre versions | À écrire (le code existe) |
| Format de pack `.kvpack` | Manifeste, dossiers, signatures | Décrit dans `packs.py`, à formaliser |
| API des extensions | Contexte, compatibilité, cycle de vie | `docs/extensions.md` (à compléter) |
| Formules (TOML) | Champs, unités, cas de test obligatoires | `docs/formules.md` |
| Conventions d'unités et de repères | mm/N/MPa, X diamètre au tour, Z0 face finie, origine pièce G54 | À rassembler en un seul document |
| Conventions de validation | Une fonction de calcul = un cas de référence ; tolérances d'acceptation | `docs/04-validation.md` |
| Politique de versions | SemVer (MAJEUR.MINEUR.CORRECTIF), compatibilité des projets et de l'API | À écrire |

## 6. Organisation : la « normothèque » Konvergo

1. **Registre** (`docs/normes/registre.csv`) : référence, édition, date d'achat ou d'accès,
   qui la possède, modules concernés, ce qui est implémenté, licence de reproduction (oui/non).
2. **Fiches d'application** : pour chaque norme appliquée, une page qui dit ce que Konvergo
   implémente, avec quelles limites, et avec quels tests.
3. **Packs normatifs** :
   - packs **publics**, pour les faits librement diffusables (comme `visserie-iso`) ;
   - packs **privés**, pour les tables sous licence d'une entreprise.
4. **Veille** : vérification annuelle des éditions. Une norme révisée devient un ticket :
   mise à jour des données, des tests, puis une note de version.

## 7. Étapes et critères de réussite

| # | Étape | Critère vérifiable |
|---|---|---|
| N1 | Obtenir l'accès normes via la BU | Connexion à AFNOR / Cobaz fonctionnelle |
| N2 | Vérifier ISO 286-2 contre nos tables | Écarts : 0 ; fiche d'application écrite |
| N3 | Ajouter ISO 2768 (tolérances générales) au bureau d'études | Tests sur 10 cotes de référence |
| N4 | Vérifier le pack visserie (ISO 261 / 898-1 / 724) | Valeurs pointées une à une avec la norme |
| N5 | Rédiger `docs/specs/projet.md` + schéma JSON | Les projets d'exemple valident le schéma |
| N6 | Appliquer ASME V&V 10 / 20 à nos validations | Rapport de validation par module |
| N7 | Benchmarks NAFEMS LE1 / LE10 (statique) | Écarts < 2 % / 3 % |
| N8 | Cas ERCOFTAC avec OpenFOAM | Cd ou profils dans la tolérance publiée |
| N9 | Demander à AFNOR les conditions d'une licence de reproduction de tables | Réponse écrite, décision prise |
| N10 | Revue de conformité au Cyber Resilience Act avant la première vente | Liste des exigences et plan d'action |

**Budget de départ** : quasi nul en passant par la BU. Ensuite, quelques normes clés achetées
au fil des besoins. Enfin, un abonnement ou une licence quand une entreprise cliente le
justifie.

## 8. Spécial laboratoire « refroidissement des salles de serveurs »

Le premier projet mené dans Konvergo (réduire l'énergie de refroidissement des serveurs d'IA)
a ses propres références. Coûts : ordres de grandeur, à vérifier au moment de l'achat.

### 8.1 Normes et lignes directrices du métier
| Référence | Contenu | Accès | Usage dans le labo |
|---|---|---|---|
| ASHRAE TC 9.9, *Thermal Guidelines for Data Processing Environments* | Classes A1 à A4, plages de température et d'humidité à l'aspiration | Livre payant ; réduction avec l'adhésion étudiante ASHRAE | Plages A1 déjà codées ; ajouter A2-A4 |
| ASHRAE, *Liquid Cooling Guidelines for Datacom Equipment Centers* | Refroidissement liquide (classes W) | Payant | Baies IA à refroidissement liquide |
| ANSI/ASHRAE 90.4 | Performance énergétique des centres de données | Payant | Calcul énergétique de la climatisation |
| EN 50600 (série), notamment 2-3 | Installations de centres de données ; maîtrise de l'environnement | AFNOR / Cobaz (BU) | Exigences de conception |
| ISO/IEC 30134 (série) ; EN 50600-4-x | Indicateurs : PUE (30134-2), ERF, WUE, CUE… | AFNOR / Cobaz (BU) | Ajouter le PUE estimé aux résultats |
| Directive (UE) 2023/1791, art. 12, et règlement délégué (UE) 2024/1364 | Déclaration obligatoire de la performance des centres de données de 500 kW et plus | Gratuit (EUR-Lex) | Argument de vente : aider les clients à déclarer et à progresser |
| Code de conduite européen pour l'efficacité énergétique des centres de données (JRC) | Liste des bonnes pratiques, mise à jour chaque année | Gratuit | Liste des scénarios à simuler |
| Herrlin, articles sur le RCI et le RTI (ASHRAE Transactions) | Définition des indices | Payant à l'unité ou via la BU | Indices déjà codés |
| Open Compute Project (Advanced Cooling Solutions, spécifications de baies) | Spécifications ouvertes de baies et de refroidissement | Gratuit | Paramètres réalistes de baies IA |
| Fiches des constructeurs de baies IA (puissance, débit d'air, liquide) | Données d'entrée réelles | Gratuit (documents publics) | Bibliothèque « baies » du labo |

### 8.2 Données de validation (le plus important pour vendre)
1. **Publications avec mesures** : chercher sur Google Scholar, via la BU,
   « raised floor data center CFD experimental validation » ou « rack inlet temperature
   measurements ». Garder les articles dont les mesures sont tabulées, et refaire leur cas dans Konvergo.
2. **Mesures sur une vraie salle** : la salle serveurs de l'école ou d'une entreprise partenaire.
   Avec des sondes de température aux faces avant et arrière des baies et un anémomètre sur les dalles,
   on compare la simulation aux mesures. C'est la preuve la plus convaincante pour un client.
3. **Cas OpenFOAM 3D** du même local, une fois OpenFOAM installé : comparaison 2D / 3D.

### 8.3 Certifications : ce qui existe et ce qui compte
- **Il n'existe pas de certification obligatoire pour un logiciel de simulation.** La crédibilité
  vient du dossier de validation : cas de référence, écarts, limites, selon l'esprit d'ASME V&V 20
  (voir § 3).
- **Certifications d'installations** (pour les clients, pas pour Konvergo) : Uptime Institute
  (Tiers), certifications EN 50600 par des organismes tiers. Le labo peut aider un client à les
  préparer.
- **Revue indépendante** : faire relire le dossier de validation par un laboratoire universitaire
  (thermique ou énergétique). Un rapport cosigné vaut plus qu'un logo.
- **Pour vendre** : « conçu dans Konvergo » + dossier de validation public + mesures sur site =
  message vérifiable. Ne jamais annoncer d'économies sans calcul ni mesure à l'appui.

### 8.4 Étapes du labo
| # | Action | Critère |
|---|---|---|
| L1 | Demander l'accès Cobaz / AFNOR à la BU (EN 50600, ISO/IEC 30134) | Accès ouvert |
| L2 | Adhésion étudiante ASHRAE, achat des *Thermal Guidelines* | Classes A1-A4 vérifiées dans le code |
| L3 | Télécharger le code de conduite européen et le règlement 2024/1364 | Liste des scénarios du labo |
| L4 | Trouver 2 articles avec mesures, refaire leurs cas | Écarts documentés |
| L5 | Campagne de mesures dans une vraie salle | Rapport mesures / simulation |
| L6 | Ajouter le PUE estimé et une bibliothèque de baies IA | Tests et sources citées |
