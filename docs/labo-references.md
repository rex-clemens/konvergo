# Laboratoire « refroidissement des salles de serveurs » : références

Ce que chaque document de référence apporte au labo, ce que Konvergo en applique déjà, et ce qui
reste à faire. Les documents eux-mêmes ne sont pas copiés dans le dépôt : liens ci-dessous.

## 1. Directive (UE) 2023/1791, article 12 et annexe VII
[Texte officiel](https://eur-lex.europa.eu/eli/dir/2023/1791/oj)

- Les centres de données d'au moins 500 kW de puissance informatique doivent publier chaque année
  leurs informations et leurs indicateurs de performance : consommation d'énergie, puissance,
  **consignes de température**, **chaleur fatale**, eau, énergies renouvelables.
- Pour le labo : c'est le **marché**. Chaque exploitant concerné doit mesurer, déclarer et améliorer ;
  un outil qui montre l'effet d'un aménagement sur ces indicateurs l'aide directement.

## 2. Règlement délégué (UE) 2024/1364 : indicateurs et méthodes
[Texte officiel](https://eur-lex.europa.eu/eli/reg_del/2024/1364/oj)

| Indicateur (annexe III) | Définition | Dans Konvergo |
|---|---|---|
| PUE | énergie totale du centre / énergie des équipements informatiques | À faire : modèle de la centrale de froid et climat annuel |
| WUE | eau entrante / énergie informatique (m³/MWh) | À faire |
| ERF | chaleur fatale réutilisée / énergie totale | Base posée : température de la chaleur fatale calculée |
| REF | énergie renouvelable / énergie totale | Hors labo (achat d'énergie) |

Grandeurs de l'annexe II qui touchent directement le labo :
- **TIN**, consigne moyenne de l'air d'admission des serveurs : c'est la température de soufflage
  de l'étude, et les températures d'aspiration calculées montrent si elle peut monter ;
- **TWH**, température moyenne de la chaleur fatale, mesurée à l'entrée de l'échangeur en limite de
  salle : **calculée** (« Température de la chaleur fatale TWH ») : température de reprise de l'air,
  ou sortie d'eau du circuit liquide s'il existe ;
- **CDD**, degrés-jours de refroidissement, base 21 °C, sources ouvertes (Eurostat, Copernicus) :
  à utiliser pour le futur calcul du PUE annuel ;
- mesures selon EN 50600-4-2 (PUE), 4-6 (ERF), 4-9 (WUE) : normes à consulter (voir le plan des normes).

## 3. Guide des bonnes pratiques du code de conduite européen (JRC, édition 2025)
[Fiche de la publication](https://publications.jrc.ec.europa.eu/repository/handle/JRC141521)

Le guide le dit lui-même : la simulation des écoulements (CFD) aide à concevoir une circulation d'air
optimale dès les premières étapes du projet (section 5.1). Konvergo lit maintenant chaque résultat de
salle au regard des pratiques suivantes (tableau « Bonnes pratiques » des résultats) :

| Pratique | Sujet | Ce que Konvergo vérifie |
|---|---|---|
| 5.1.1 | Allées chaudes et froides | Disposition modélisée |
| 5.1.2 | Confinement de l'air | Confinement présent ou non, avec l'indice RCI |
| 5.1.12 | Léger excès de soufflage | Taux de soufflage entre 100 et 115 % du besoin des serveurs, avec le RTI |
| 5.3.1 | Relever la température d'admission (plage A2 visée par le guide) | Marge entre l'aspiration maximale et 27 °C ; proposition de soufflage plus chaud (2 K de marge gardés) |
| 5.6.1 | Refroidissement liquide direct | Alerte au-delà de 30 kW par baie refroidis par air seul (seuil choisi pour le labo, pas un chiffre du guide) |
| 5.7 | Réutilisation de la chaleur fatale | Température disponible ; pompe à chaleur si elle est trop basse (5.7.2) |

Non encore modélisé : la surpression de 5 Pa au plus dans l'air froid confiné (5.1.12). Dans le
modèle 2D, les débits des ventilateurs sont imposés, donc la pression calculée ne représente pas cette
surpression : l'indicateur a été écarté plutôt que d'afficher un chiffre trompeur.

## 4. OCP, « Data Center Liquid Distribution Guidance & Reference Designs » (2024)
[Document](https://www.opencompute.org/documents/ocp-acf-reference-design-guidance-white-paper-r1-pdf/)

- Le circuit de l'installation (FWS) est séparé du circuit des équipements (TCS) par une **CDU**
  (unité de distribution du liquide, avec échangeur).
- Le transport de chaleur suit Q = débit × ΔT × masse volumique × capacité thermique ; à volume
  égal, l'eau transporte environ 3 300 fois plus de chaleur que l'air.
- Classes ASHRAE d'eau W17, W27, W32, W45 et au-delà (jusqu'à environ 60 °C) : plus l'eau est chaude,
  plus le refroidissement gratuit et la réutilisation de chaleur sont faciles.
- Dans Konvergo : paramètre « Part évacuée par liquide », débit d'eau calculé, température de la
  chaleur fatale. À faire : dimensionnement des tuyauteries et de la CDU.

## 5. OCP, « Issues and Opportunities in Liquid Cooled ITE » (tableur d'index)
Liste des sujets ouverts du projet OCP Cooling Environments : connexion au réseau d'eau, CDU,
détection de fuites, condensation, maintenance sans arrêt, compatibilité des fluides d'immersion,
réutilisation de chaleur. Pistes pour le labo : **condensation** (température d'eau au-dessus du point
de rosée) et **inertie thermique en cas de panne** (« thermal ride through »), deux calculs à la portée
de Konvergo.

## 6. Feuille de route du labo
1. PUE annuel estimé : centrale de froid (rendement selon la température d'eau), refroidissement gratuit
   selon le climat (degrés-jours), ventilateurs ; comparaison des aménagements en kWh et en euros.
2. Condensation : vérification de la température d'eau par rapport au point de rosée de la salle.
3. Inertie thermique en cas de panne de la climatisation : temps avant 32 °C ou 35 °C à l'aspiration.
4. Salle en 3D avec OpenFOAM, puis comparaison avec des mesures réelles.
