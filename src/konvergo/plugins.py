"""Système d'extensions de Konvergo.

Une extension est un module Python qui expose :

    PLUGIN = {"id": "mon-extension", "name": "…", "version": "1.0", "requires_api": "0.1"}

    def register(ctx):        # ctx : PluginContext
        ctx.add_formulas(Path(__file__).parent / "formules")
        ctx.add_postprocessor(MonPost())
        ctx.add_command("bonjour", ma_fonction, "Dit bonjour")

Deux façons d'installer une extension :
1. un dossier dans %APPDATA%\\Konvergo\\plugins\\<nom>\\ contenant plugin.py ;
2. un paquet Python qui déclare le point d'entrée « konvergo.plugins ».

Une extension qui échoue au chargement est désactivée et signalée, sans
empêcher Konvergo de démarrer. Les fonctions intégrées (post-processeur ISO,
formules de base) passent par la même API : elle est utilisée tous les jours.
"""

from __future__ import annotations

import importlib.util
import sys
import traceback
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path
from typing import Any, Callable

from konvergo import API_VERSION
from konvergo.formulas import FormulaLibrary
from konvergo.paths import user_dir

ENTRY_POINT_GROUP = "konvergo.plugins"


@dataclass
class PluginInfo:
    id: str
    name: str
    version: str
    source: str
    loaded: bool
    error: str = ""


@dataclass
class Command:
    name: str
    func: Callable[..., Any]
    help: str
    plugin: str


@dataclass
class Registry:
    postprocessors: dict[str, Any] = field(default_factory=dict)
    commands: dict[str, Command] = field(default_factory=dict)
    plugins: list[PluginInfo] = field(default_factory=list)


class PluginContext:
    """Ce qu'une extension a le droit de faire. C'est l'API publique."""

    api_version = API_VERSION

    def __init__(self, registry: Registry, formulas: FormulaLibrary, plugin_id: str):
        self._registry = registry
        self.formulas = formulas
        self.plugin_id = plugin_id

    def add_postprocessor(self, post: Any) -> None:
        for attr in ("id", "name", "extension", "render"):
            if not hasattr(post, attr):
                raise TypeError(f"Post-processeur invalide : attribut {attr!r} manquant.")
        if post.id in self._registry.postprocessors:
            raise ValueError(f"Post-processeur {post.id!r} déjà enregistré.")
        self._registry.postprocessors[post.id] = post

    def add_formulas(self, path: Path) -> int:
        path = Path(path)
        if path.is_dir():
            return self.formulas.load_dir(path)
        return self.formulas.load_file(path)

    def add_command(self, name: str, func: Callable[..., Any], help: str = "") -> None:
        if name in self._registry.commands:
            raise ValueError(f"Commande {name!r} déjà enregistrée.")
        self._registry.commands[name] = Command(name, func, help, self.plugin_id)


def api_compatible(required: str, current: str = API_VERSION) -> bool:
    try:
        r_major, r_minor = (int(p) for p in required.split(".")[:2])
        c_major, c_minor = (int(p) for p in current.split(".")[:2])
    except ValueError:
        return False
    if r_major != c_major:
        return False
    if c_major == 0:
        return r_minor == c_minor  # en 0.x, chaque version mineure peut casser l'API
    return c_minor >= r_minor


def _register_module(module: Any, source: str, registry: Registry, formulas: FormulaLibrary) -> None:
    meta = getattr(module, "PLUGIN", None)
    if not isinstance(meta, dict) or "id" not in meta:
        registry.plugins.append(PluginInfo("?", "?", "?", source, False, "PLUGIN = {'id': …} manquant"))
        return
    info = PluginInfo(meta["id"], meta.get("name", meta["id"]), str(meta.get("version", "?")), source, False)
    required = str(meta.get("requires_api", API_VERSION))
    if not api_compatible(required):
        info.error = f"API {required} demandée, Konvergo fournit {API_VERSION}"
    elif not callable(getattr(module, "register", None)):
        info.error = "fonction register(ctx) manquante"
    else:
        try:
            module.register(PluginContext(registry, formulas, info.id))
            info.loaded = True
        except Exception as exc:  # une extension ne doit jamais faire tomber l'application
            info.error = f"{type(exc).__name__}: {exc}"
            traceback.print_exc(file=sys.stderr)
    registry.plugins.append(info)


def _load_file_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(f"konvergo_ext_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Impossible de charger {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_plugins(formulas: FormulaLibrary, extra_dirs: list[Path] | None = None,
                 include_user: bool = True) -> Registry:
    registry = Registry()

    from konvergo import builtin_plugin
    _register_module(builtin_plugin, "intégré", registry, formulas)

    dirs: list[Path] = list(extra_dirs or [])
    if include_user:
        from konvergo.packs import content_dirs

        dirs.append(user_dir() / "plugins")
        dirs += content_dirs("plugins")  # extensions apportées par les packs
    for base in dirs:
        if not base.is_dir():
            continue
        for plugin_file in sorted(base.glob("*/plugin.py")):
            try:
                module = _load_file_module(plugin_file, plugin_file.parent.name)
            except Exception as exc:
                registry.plugins.append(
                    PluginInfo(plugin_file.parent.name, "?", "?", str(plugin_file), False, f"{type(exc).__name__}: {exc}")
                )
                continue
            _register_module(module, str(plugin_file), registry, formulas)

    if include_user:
        for ep in metadata.entry_points(group=ENTRY_POINT_GROUP):
            try:
                module = ep.load()
            except Exception as exc:
                registry.plugins.append(PluginInfo(ep.name, "?", "?", f"paquet {ep.value}", False, str(exc)))
                continue
            _register_module(module, f"paquet {ep.value}", registry, formulas)
    return registry
