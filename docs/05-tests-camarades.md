# 5. Plan de test avec les camarades

## Objectif
Vérifier qu'un étudiant en mécanique qui n'a jamais vu Konvergo peut **installer** le
logiciel, **comprendre** ce qu'il produit et **produire** un programme correct, et
recueillir ce qui bloque.

## Organisation
- **Testeurs** : 5 à 8 camarades (5 suffisent pour trouver la majorité des problèmes
  d'utilisabilité). Idéalement des profils mixtes : à l'aise ou non avec la CNC.
- **Deux sessions** : la session 1 à la fin de la phase 1, la session 2 après les
  corrections (2 à 3 semaines plus tard), avec les mêmes tâches pour mesurer le progrès.
- **Durée** : 45 minutes par testeur. Tu observes sans aider (note où la personne hésite).
- **Matériel** : l'installateur, une mise en plan papier d'un arbre (différent de
  l'exemple), ce document, le formulaire de retour.

## Règle de sécurité (non négociable)
Aucun programme Konvergo ne va sur une machine réelle sans : (1) simulation sur la
commande ou dans CAMotics, (2) validation par un enseignant ou un technicien,
(3) premier passage à vide ou en mode bloc à bloc.

## Tâches
| # | Tâche | Réussite si… |
|---|---|---|
| T1 | Installer Konvergo depuis l'installateur, sur son propre PC | Lancé en moins de 5 min, sans aide |
| T2 | Ouvrir l'exemple, calculer, trouver le temps de cycle et le coût unitaire | Bonnes valeurs citées |
| T3 | Saisir l'arbre de la mise en plan papier (3-4 tronçons, une tolérance h7) et enregistrer | Projet enregistré, simulation OK |
| T4 | Expliquer pourquoi le Ø programmé n'est pas le Ø nominal | Mentionne la cote moyenne |
| T5 | Vérifier la puissance de coupe avec l'onglet Formules | Valeur correcte |
| T6 | Ajouter un matériau personnel (fichier dans `%APPDATA%\Konvergo\library`) | Matériau visible dans la liste |
| T7 (option) | Avec un enseignant : passer le programme en simulation sur la commande du tour | Aucune alarme, trajectoire conforme |

## Mesures
- Taux de réussite par tâche, temps par tâche, nombre de demandes d'aide.
- Questionnaire **SUS** (System Usability Scale, 10 questions, score sur 100 ; au-dessus
  de 68 = correct).
- Trois questions ouvertes : *Qu'est-ce qui t'a le plus gêné ? Qu'est-ce qui t'a été le
  plus utile ? Qu'utiliserais-tu à la place aujourd'hui ?*

## Collecte des retours
- Un formulaire (papier ou en ligne) avec les mesures ci-dessus.
- Les bugs sont saisis dans les *issues* GitHub avec le modèle « Retour testeur »
  (`.github/ISSUE_TEMPLATE/retour-testeur.md`). Joindre `out/rapport.json` aide beaucoup.
- Konvergo ne collecte **aucune donnée** automatiquement (fonctionnement hors ligne).

## Critères de succès de la session 2
- T1 à T5 réussies par au moins 80 % des testeurs sans aide.
- Score SUS moyen ≥ 70.
- Aucun bug bloquant ouvert.
