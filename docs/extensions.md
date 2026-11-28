# Écrire une extension Konvergo (API 0.1)

Une extension ajoute des formules, des post-processeurs ou des commandes **sans modifier
Konvergo**. Le cœur utilise la même API (voir `src/konvergo/builtin_plugin.py`).

## Structure minimale

```
%APPDATA%\Konvergo\plugins\mon-extension\
    plugin.py
    formules.toml      (facultatif)
```

```python
# plugin.py
from pathlib import Path

PLUGIN = {
    "id": "mon-extension",      # unique, en minuscules
    "name": "Mon extension",
    "version": "1.0.0",
    "requires_api": "0.1",      # version de l'API Konvergo visée
}

def register(ctx):
    ctx.add_formulas(Path(__file__).parent / "formules.toml")
    ctx.add_postprocessor(MonPost())
    ctx.add_command("ma-commande", ma_fonction, "Aide affichée")
```

Exemple complet et testé : [examples/plugins/exemple-clavettes](../examples/plugins/exemple-clavettes/).

## Ce que fournit `ctx` (PluginContext)

| Membre | Rôle |
|---|---|
| `ctx.api_version` | Version de l'API (`"0.1"`) |
| `ctx.formulas` | La bibliothèque de formules (lecture et évaluation) |
| `ctx.add_formulas(chemin)` | Charge un fichier ou un dossier de formules TOML |
| `ctx.add_postprocessor(post)` | Enregistre un post-processeur (voir ci-dessous) |
| `ctx.add_command(nom, fonction, aide)` | Commande lancée par `konvergo run nom arg1 arg2…` ; la fonction reçoit `(session, *args)` et retourne un code (0 = OK) |

## Post-processeur

Un objet avec `id`, `name`, `extension` et `render(plan, program_number, title) -> str`.
Le `plan` contient `operations` (phase, outil, `rpm`, `feed`, `moves`), `stock`,
`machine`, `material`, `diameters`. Point de départ : `IsoFanucLathe` dans
`src/konvergo/turning/post.py`. Le programme produit est **toujours** repassé dans le
simulateur : un post-processeur qui génère une collision est signalé à l'utilisateur.

## Règles de compatibilité

- Tant que Konvergo est en 0.x, une extension doit viser exactement la version mineure
  (`"0.1"`) : l'API peut encore évoluer.
- À partir de 1.0 : une extension `"1.2"` fonctionne avec toute version 1.y où y ≥ 2.
- Une extension qui lève une exception au chargement est **désactivée et signalée**
  (`konvergo plugins`, onglet Extensions). Konvergo démarre quand même.

## Distribuer une extension en paquet Python

Déclarer le point d'entrée dans le `pyproject.toml` de l'extension :

```toml
[project.entry-points."konvergo.plugins"]
mon-extension = "mon_paquet.plugin"
```

## Licence des extensions

Konvergo est sous MPL-2.0 : une extension est un travail séparé, **libre ou propriétaire**,
au choix de son auteur.
