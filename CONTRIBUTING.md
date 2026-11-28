# Contribuer à Konvergo

Merci ! Quelques règles simples.

## Avant de coder
- Ouvre une *issue* pour discuter d'un changement important.
- Toute nouvelle fonction de calcul arrive **avec son cas de référence** (test pytest ou
  `[[formula.test]]`), voir [docs/04-validation.md](docs/04-validation.md).

## Environnement
```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[cad,gui,sim,dev]"
.\.venv\Scripts\python -m pytest
```

## Conventions
- Code et identifiants en anglais ; interface, messages et documentation en français
  (traduction prévue).
- Unités internes : mm, mm/tr, m/min, N, MPa, min. Les déclarer dans chaque formule.
- Pas de résultat calculé « à la main » dans `out/` : tout est régénéré depuis le projet.
- Une erreur d'utilisateur produit un message clair, jamais une trace Python brute.

## Signature des contributions (DCO)
Chaque commit est signé avec `git commit -s`, ce qui ajoute
`Signed-off-by: Nom <email>`. Tu certifies ainsi avoir le droit de proposer ce code sous
la licence du projet ([Developer Certificate of Origin](https://developercertificate.org/)).

## Licence
En contribuant, tu acceptes que ta contribution soit distribuée sous MPL-2.0.
