# Personnalisation

Tout ce qui est personnel se trouve dans **`%APPDATA%\Konvergo\`** (la variable
d'environnement `KONVERGO_HOME` permet de déplacer ce dossier, par exemple sur une clé
USB). Une mise à jour de Konvergo n'y touche jamais.

```
%APPDATA%\Konvergo\
  formulas\      tes formules (*.toml)                → docs/formules.md
  library\       materials.toml, machines.toml, tools.toml
  plugins\       tes extensions                        → docs/extensions.md
```

## Bibliothèques (disponible)

Un fichier `library\materials.toml` **ajoute** des matériaux, ou **remplace** ceux qui
ont le même identifiant. Exemple :

```toml
[42CrMo4]
name = "Acier 42CrMo4 traité"
density = 7850
price_per_kg = 3.8
E = 210000
Re = 750
kc = 2400
turning.rough = { vc = 160, f = 0.25, ap = 1.5 }
turning.finish = { vc = 200, f = 0.10, allowance_x = 0.25, allowance_z = 0.10 }
turning.parting = { vc = 80, f = 0.04 }
```

Même principe pour `machines.toml` (vitesse maxi, puissance, taux horaire, tourelle…) et
`tools.toml`. Les champs attendus sont décrits en commentaire dans les fichiers
intégrés (`src/konvergo/data/library/`). Les remplacements sont signalés dans les
rapports.

## État des autres personnalisations

| Élément | État |
|---|---|
| Formules, matériaux, machines, outils | Disponible |
| Extensions (post-processeurs, commandes) | Disponible |
| Unités d'affichage, thème clair / sombre, dossier par défaut | Phase 1 |
| Raccourcis clavier personnalisables | Phase 1 |
| Modèles de documents (cartouche, contrat de phase) | Phases 1 et 3 |
| Normes (ISO / ANSI) | Phase 3 |
| Langue de l'interface (anglais) | Phase 3 |
