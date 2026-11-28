# Bibliothèque de formules

Les formules intégrées sont dans `src/konvergo/data/formulas/` : `usinage.toml`,
`rdm.toml` et `tolerances.toml`. Les tiennes vont dans `%APPDATA%\Konvergo\formulas\*.toml`.

## Format

```toml
domain = "usinage"

[[formula]]
id = "usinage.vitesse_rotation"          # domaine.nom, unique
name = "Vitesse de rotation de broche"
description = "Texte d'aide (facultatif)."
expression = "1000 * Vc / (pi * D)"
result = { symbol = "N", unit = "tr/min" }
inputs = [
  { symbol = "Vc", unit = "m/min", description = "Vitesse de coupe" },
  { symbol = "D",  unit = "mm",    description = "Diamètre usiné" },
]
reference = "D'où vient la formule (manuel, norme)."

[[formula.test]]                         # au moins un cas de test : obligatoire en pratique
inputs = { Vc = 200, D = 40 }
expected = 1591.549431
tolerance = 0.001                        # écart relatif accepté (défaut 1e-3)
```

## Ce qu'on peut écrire dans `expression`

- Nombres, symboles déclarés dans `inputs`, constantes `pi` et `e`.
- Opérateurs `+ - * / ** %`, comparaisons et `a if condition else b`.
- Fonctions : `sqrt cbrt sin cos tan asin acos atan atan2 exp log log10 radians degrees
  ceil floor abs min max`.
- Tout le reste est refusé (pas d'attributs, pas d'import, pas de texte) : une formule
  partagée ne peut pas exécuter de code.

## Remplacer une formule intégrée

Ajouter `override = true` dans la formule utilisateur de même `id`. Sans ce drapeau, le
doublon est refusé. Les remplacements apparaissent dans chaque rapport de calcul.

## Commandes utiles

```
konvergo formulas list
konvergo formulas show rdm.contrainte_flexion_arbre
konvergo formulas eval rdm.contrainte_flexion_arbre M=50000 d=20
konvergo formulas check        # exécute tous les cas de test
```

## Unités

Chaque formule déclare ses unités et attend ses valeurs dans ces unités. La conversion
automatique (par exemple via la bibliothèque `pint`) est prévue en phase 1.
